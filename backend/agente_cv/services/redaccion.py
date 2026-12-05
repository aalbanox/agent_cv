"""Convierte respuestas de la persona en líneas de CV verificadas (RF19, RN07)."""
import json
import re
from dataclasses import dataclass
from functools import partial

from pydantic import BaseModel, Field

from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.analysis import CVAnalizado
from agente_cv.schemas.rewriting import RespuestaAclaratoria
from agente_cv.services._llm_helpers import (
    invoke_structured,
    load_system_prompt,
    missing_placeholders,
)
from agente_cv.services.orchestrator import Coordinacion
from agente_cv.services.verifier import ChangeVerifier, _menciona

INSTRUCCION = load_system_prompt("redaccion.txt")
INSTRUCCION_VERIFICADOR = load_system_prompt("verificador_texto.txt")


_TIEMPO = re.compile(r"\b(?:\d+|un|una|dos|tres|cuatro|cinco|seis)\s+(?:ano|anos|año|años|mes|meses|year|years|month|months)\b", re.IGNORECASE)


def _sin_punto(texto: str) -> str:
    """«.NET» y «NET» son el mismo nombre."""
    return re.sub(r"(?<!\w)\.(?=\w)", "", texto)


class Redaccion(BaseModel):
    id: int
    texto: str = Field("", max_length=600)


class Redacciones(BaseModel):
    redacciones: list[Redaccion] = Field(default_factory=list)


@dataclass(frozen=True)
class Respuesta:
    """Todo el texto llega enmascarado."""

    pregunta: str
    asunto: str
    texto: str


@dataclass(frozen=True)
class Propuesta:
    respuesta: Respuesta
    texto: str
    nivel: int
    aprobable: bool
    razon: str


async def redactar(
    llm: LLMPort,
    coordinacion: Coordinacion,
    respuestas: list[Respuesta],
    *,
    cv: CVAnalizado,
    palabras_clave: list[str],
    idioma: str,
    rigor: str,
) -> list[Propuesta]:
    """Una llamada redacta todo; el verificador revisa cada línea por separado."""
    pedido = {
        "idioma": idioma,
        "respuestas": [
            {"id": i, "asunto": r.asunto, "respuesta": r.texto} for i, r in enumerate(respuestas)
        ],
    }
    salida = await coordinacion.ejecutar(
        "redactor",
        partial(
            invoke_structured,
            llm,
            prompt="Redacta estas respuestas:\n" + json.dumps(pedido, ensure_ascii=False),
            esquema=Redacciones,
            system_instruction=INSTRUCCION,
        ),
    )
    textos = {item.id: " ".join(item.texto.split()) for item in salida.redacciones}
    verificador = ChangeVerifier(llm)
    propuestas: list[Propuesta] = []
    for indice, respuesta in enumerate(respuestas):
        texto = textos.get(indice, "")
        if not texto:
            continue
        respaldo = f"{respuesta.asunto}: {respuesta.texto}"
        anadidas = [
            clave for clave in palabras_clave
            if _menciona(_sin_punto(texto), _sin_punto(clave))
            and not _menciona(_sin_punto(respaldo), _sin_punto(clave))
        ]
        if missing_placeholders(respuesta.texto, texto):
            propuestas.append(Propuesta(respuesta, texto, 3, False, "Se perdió un dato protegido."))
            continue
        if anadidas:
            razon = f"Añade algo que no escribiste: {', '.join(anadidas)}."
            propuestas.append(Propuesta(respuesta, texto, 3, False, razon))
            continue
        if _TIEMPO.search(respuesta.texto) and not _TIEMPO.search(texto):
            razon = "La redacción perdió el tiempo que indicaste. Vuelve a adaptar."
            propuestas.append(Propuesta(respuesta, texto, 3, False, razon))
            continue
        evaluacion = await coordinacion.ejecutar(
            "verificador",
            partial(
                verificador.evaluar_texto,
                fuente=respaldo,
                texto=texto,
                seccion="Información adicional",
                cv_analizado=cv,
                respuestas_usuario=(
                    RespuestaAclaratoria(pregunta=respuesta.pregunta, respuesta=respuesta.texto),
                ),
                rigor=rigor,
                system_instruction=INSTRUCCION_VERIFICADOR,
            ),
        )
        maximo = 0 if rigor == "estricto" else 1
        propuestas.append(Propuesta(
            respuesta, texto, evaluacion.nivel_fidelidad,
            evaluacion.nivel_fidelidad <= maximo, evaluacion.razon,
        ))
    return propuestas
