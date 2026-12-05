"""Carta de presentación editable de una adaptación (CU09, RF32)."""
import hashlib
import json
import logging
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.adaptations import _mapa_cv, _restaurar_valores
from agente_cv.api.errors import ErrorApi
from agente_cv.api.master_cv_routes import get_cipher, get_masker, get_repo
from agente_cv.api.routes import get_ahora, get_llm, verify_rate_limit, verify_read_rate_limit
from agente_cv.db import models as m
from agente_cv.ports.llm import LLMPort
from agente_cv.ports.masker import MaskerPort
from agente_cv.services.carta import Carta, generar_carta
from agente_cv.services.fuentes import Fuentes, reunir
from agente_cv.services.generacion import ejecutar_generacion

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/adaptaciones", tags=["Carta de presentación"])


class EdicionCarta(BaseModel):
    texto: str = Field(..., min_length=1, max_length=8000)


def cargar_fuentes(
    repo: SQLRepository, adaptacion_id: str, masker: MaskerPort
) -> tuple[m.Adaptacion, Fuentes]:
    adaptacion = repo.get(m.Adaptacion, adaptacion_id)
    if adaptacion is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    try:
        return adaptacion, reunir(repo, adaptacion, masker)
    except LookupError:
        raise HTTPException(404, "Adaptación no encontrada.") from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


def _guardada(repo: SQLRepository, adaptacion_id: str) -> m.CartaPresentacion | None:
    cartas = repo.list(m.CartaPresentacion, adaptacion_id=adaptacion_id)
    return cartas[0] if cartas else None


def _existente(repo: SQLRepository, adaptacion_id: str) -> m.CartaPresentacion:
    carta = _guardada(repo, adaptacion_id)
    if carta is None:
        raise ErrorApi(404, "SIN_CARTA", "Todavía no hay una carta para esta adaptación.")
    return carta


def _huella(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _cifrar(cipher: Fernet, datos: dict) -> str:
    """La carta puede contener datos personales: se guarda cifrada."""
    return cipher.encrypt(json.dumps(datos, ensure_ascii=False).encode("utf-8")).decode("ascii")


def _descifrar(cipher: Fernet, carta: m.CartaPresentacion) -> dict:
    try:
        return json.loads(cipher.decrypt(carta.texto.encode("ascii")))
    except (InvalidToken, UnicodeError, ValueError):
        logger.error("No se pudo descifrar una carta guardada.")
        raise HTTPException(503, "No se pudo recuperar la carta.") from None


def _respuesta(adaptacion_id: str, datos: dict, idioma: str, fuentes: Fuentes) -> dict:
    return {
        "adaptacion_id": adaptacion_id,
        "estado": "borrador",
        "texto": datos["texto"],
        "idioma": idioma,
        "editada": datos["editada"],
        "desactualizada": datos["huella"] != _huella(fuentes.cv_texto),
        "preguntas": datos["preguntas"],
        "parrafos_descartados": datos["descartados"],
    }


@router.post("/{adaptacion_id}/carta")
async def crear_carta(
    adaptacion_id: str,
    _: None = Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    masker: MaskerPort = Depends(get_masker),
    cipher: Fernet = Depends(get_cipher),
    llm: LLMPort = Depends(get_llm),
    ahora: datetime = Depends(get_ahora),
) -> dict:
    """Genera o regenera el borrador; sustituye el anterior solo si hay contenido."""
    adaptacion, fuentes = cargar_fuentes(repo, adaptacion_id, masker)
    if not fuentes.decidida:
        raise HTTPException(409, "Decide todos los cambios antes de pedir la carta.")
    cv = repo.get(m.CV, adaptacion.cv_id)
    if cv is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    mapa = {**_mapa_cv(cv, cipher), **fuentes.mapa_oferta}
    datos: dict = {}

    def guardar(carta: Carta) -> None:
        datos.update(
            _restaurar_valores({"texto": carta.texto, "preguntas": carta.preguntas}, masker, mapa)
        )
        datos.update(editada=False, descartados=carta.descartados, huella=_huella(fuentes.cv_texto))
        if not carta.texto:
            return
        existente = _guardada(repo, adaptacion_id)
        if existente is None:
            repo.add(
                m.CartaPresentacion(
                    adaptacion_id=adaptacion_id, texto=_cifrar(cipher, datos), idioma=fuentes.idioma
                )
            )
        else:
            existente.texto, existente.idioma = _cifrar(cipher, datos), fuentes.idioma

    carta, trace_id = await ejecutar_generacion(
        repo,
        tipo="carta",
        adaptacion_id=adaptacion_id,
        ahora=ahora,
        trabajo=lambda coordinacion: generar_carta(llm, coordinacion, fuentes),
        guardar=guardar,
    )
    if not carta.texto:
        raise ErrorApi(
            422,
            "SIN_CONTENIDO_RESPALDADO",
            "Ningún párrafo quedó respaldado por tu CV. No se guardó la carta.",
            trace_id=trace_id,
            extra={"preguntas": datos["preguntas"]},
        )
    return {**_respuesta(adaptacion_id, datos, fuentes.idioma, fuentes), "trace_id": trace_id}


@router.get("/{adaptacion_id}/carta")
def consultar_carta(
    adaptacion_id: str,
    _: None = Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    masker: MaskerPort = Depends(get_masker),
    cipher: Fernet = Depends(get_cipher),
) -> dict:
    _adaptacion, fuentes = cargar_fuentes(repo, adaptacion_id, masker)
    carta = _existente(repo, adaptacion_id)
    return _respuesta(adaptacion_id, _descifrar(cipher, carta), carta.idioma, fuentes)


@router.put("/{adaptacion_id}/carta")
def editar_carta(
    adaptacion_id: str,
    edicion: EdicionCarta,
    _: None = Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    masker: MaskerPort = Depends(get_masker),
    cipher: Fernet = Depends(get_cipher),
) -> dict:
    """La edición manual queda marcada: el verificador no revisó ese texto."""
    _adaptacion, fuentes = cargar_fuentes(repo, adaptacion_id, masker)
    carta = _existente(repo, adaptacion_id)
    texto = edicion.texto.strip()
    if not texto:
        raise HTTPException(422, "La carta no puede quedar vacía.")
    datos = {**_descifrar(cipher, carta), "texto": texto, "editada": True}
    carta.texto = _cifrar(cipher, datos)
    try:
        repo.session.commit()
    except SQLAlchemyError as exc:
        repo.session.rollback()
        logger.error("No se pudo guardar la carta: %s", type(exc).__name__)
        raise HTTPException(503, "No se pudo guardar la carta.") from None
    return _respuesta(adaptacion_id, datos, carta.idioma, fuentes)
