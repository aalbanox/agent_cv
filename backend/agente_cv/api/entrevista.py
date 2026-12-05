"""Simulador de entrevista de una adaptación (CU10, RF31)."""
from datetime import datetime

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.adaptations import _mapa_cv, _restaurar_valores
from agente_cv.api.carta import cargar_fuentes
from agente_cv.api.errors import ErrorApi
from agente_cv.api.master_cv_routes import get_cipher, get_masker, get_repo
from agente_cv.api.routes import get_ahora, get_llm, verify_rate_limit, verify_read_rate_limit
from agente_cv.db import models as m
from agente_cv.ports.llm import LLMPort
from agente_cv.ports.masker import MaskerPort
from agente_cv.services.aportes import AporteConDatosPersonales, preparar_aporte
from agente_cv.services.entrevista import comentar_respuestas, generar_preguntas
from agente_cv.services.generacion import ejecutar_generacion

router = APIRouter(prefix="/api/v1/adaptaciones", tags=["Simulador de entrevista"])


class RespuestaEntrevista(BaseModel):
    pregunta_id: str
    texto: str = Field(..., min_length=1, max_length=2000)


class SolicitudEntrevista(BaseModel):
    entrevista_id: str | None = None
    respuestas: list[RespuestaEntrevista] = Field(default_factory=list, max_length=5)


def _orden(entrevista: m.Entrevista) -> int:
    """``Entrevista`` no tiene fecha: el número de orden va dentro de las preguntas."""
    return entrevista.preguntas[0].get("orden", 0) if entrevista.preguntas else 0


def _ultima(repo: SQLRepository, adaptacion_id: str) -> m.Entrevista | None:
    return max(repo.list(m.Entrevista, adaptacion_id=adaptacion_id), key=_orden, default=None)


def _respuesta(entrevista: m.Entrevista, masker: MaskerPort, mapa: dict[str, str]) -> dict:
    retro = entrevista.retroalimentacion or {}
    return _restaurar_valores(
        {
            "entrevista_id": entrevista.id,
            "adaptacion_id": entrevista.adaptacion_id,
            "preguntas": [
                {clave: p.get(clave) for clave in ("id", "texto", "brecha", "cita")}
                for p in entrevista.preguntas
            ],
            "respuestas": entrevista.respuestas or [],
            "retroalimentacion": retro.get("comentarios", []),
            "comentarios_descartados": retro.get("descartados", 0),
        },
        masker,
        mapa,
    )


@router.post("/{adaptacion_id}/entrevista")
async def practicar_entrevista(
    adaptacion_id: str,
    solicitud: SolicitudEntrevista | None = None,
    _: None = Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    masker: MaskerPort = Depends(get_masker),
    cipher: Fernet = Depends(get_cipher),
    llm: LLMPort = Depends(get_llm),
    ahora: datetime = Depends(get_ahora),
) -> dict:
    """Sin respuestas crea preguntas nuevas; con respuestas devuelve comentarios."""
    solicitud = solicitud or SolicitudEntrevista()
    adaptacion, fuentes = cargar_fuentes(repo, adaptacion_id, masker)
    mapa_cv = _mapa_cv(repo.get(m.CV, adaptacion.cv_id), cipher)
    mapa = {**mapa_cv, **fuentes.mapa_oferta}

    if not solicitud.respuestas:
        anterior = _ultima(repo, adaptacion_id)
        orden = _orden(anterior) + 1 if anterior else 1
        creada: list[m.Entrevista] = []

        def guardar(resultado) -> None:
            preguntas, _descartadas = resultado
            if preguntas:
                creada.append(
                    repo.add(
                        m.Entrevista(
                            adaptacion_id=adaptacion_id,
                            preguntas=[{**p, "orden": orden} for p in preguntas],
                            respuestas=[],
                            retroalimentacion={},
                        )
                    )
                )

        (_preguntas, descartadas), trace_id = await ejecutar_generacion(
            repo,
            tipo="entrevista",
            adaptacion_id=adaptacion_id,
            ahora=ahora,
            trabajo=lambda c: generar_preguntas(llm, c, fuentes),
            guardar=guardar,
        )
        if not creada:
            raise ErrorApi(
                422,
                "SIN_CONTENIDO_RESPALDADO",
                "Ninguna pregunta quedó respaldada por tu CV o por las brechas.",
                trace_id=trace_id,
            )
        return {
            **_respuesta(creada[0], masker, mapa),
            "preguntas_descartadas": descartadas,
            "trace_id": trace_id,
        }

    entrevista = (
        repo.get(m.Entrevista, solicitud.entrevista_id)
        if solicitud.entrevista_id
        else _ultima(repo, adaptacion_id)
    )
    if entrevista is None or entrevista.adaptacion_id != adaptacion_id:
        raise HTTPException(404, "Entrevista no encontrada.")
    ids = {p["id"] for p in entrevista.preguntas}
    respuestas: list[dict] = []
    for item in solicitud.respuestas:
        if item.pregunta_id not in ids:
            raise HTTPException(404, "Pregunta no encontrada.")
        if any(r["pregunta_id"] == item.pregunta_id for r in respuestas):
            raise HTTPException(422, "Envía una sola respuesta por pregunta.")
        try:
            texto = preparar_aporte(item.texto, mapa_cv, masker)
        except AporteConDatosPersonales:
            raise HTTPException(
                422, "Quita los datos de contacto o identificación de la respuesta."
            ) from None
        if not texto:
            raise HTTPException(422, "La respuesta no puede estar vacía.")
        respuestas.append({"pregunta_id": item.pregunta_id, "texto": texto})
    preguntas = list(entrevista.preguntas)
    entrevista_id = entrevista.id

    def guardar_comentarios(resultado) -> None:
        comentarios, descartados = resultado
        actual = repo.get(m.Entrevista, entrevista_id)
        if actual is None:
            raise LookupError("Recurso no encontrado.")
        actual.respuestas = respuestas
        actual.retroalimentacion = {"comentarios": comentarios, "descartados": descartados}

    _resultado, trace_id = await ejecutar_generacion(
        repo,
        tipo="entrevista",
        adaptacion_id=adaptacion_id,
        ahora=ahora,
        trabajo=lambda c: comentar_respuestas(llm, c, fuentes, preguntas, respuestas),
        guardar=guardar_comentarios,
    )
    return {
        **_respuesta(repo.get(m.Entrevista, entrevista_id), masker, mapa),
        "trace_id": trace_id,
    }


@router.get("/{adaptacion_id}/entrevista")
def consultar_entrevista(
    adaptacion_id: str,
    _: None = Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    masker: MaskerPort = Depends(get_masker),
    cipher: Fernet = Depends(get_cipher),
) -> dict:
    adaptacion, fuentes = cargar_fuentes(repo, adaptacion_id, masker)
    entrevista = _ultima(repo, adaptacion_id)
    if entrevista is None:
        raise ErrorApi(404, "SIN_ENTREVISTA", "Todavía no hay una entrevista para esta adaptación.")
    mapa = {**_mapa_cv(repo.get(m.CV, adaptacion.cv_id), cipher), **fuentes.mapa_oferta}
    return _respuesta(entrevista, masker, mapa)
