"""Convierte respuestas de la persona en líneas de CV verificadas (RF19, RN07)."""
import json
import re
from dataclasses import dataclass
from functools import partial

from pydantic import BaseModel, Field

from agente_cv.export_text import SECCION_DECLARADA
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
    destino: int | None = None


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
    ubicacion: str = SECCION_DECLARADA


def _nombrada(respuesta: str, lugares: list[str]) -> str | None:
    """Cargo o proyecto que la respuesta nombra, si es uno solo."""
    def propios(lugar: str) -> list[str]:
        nombres = re.findall(r"\b[A-ZÁÉÍÓÚÑ]{4,}\b", lugar)
        inicial = re.match(r"(\w{4,})\s+—", lugar)
        return [*nombres, *([inicial[1]] if inicial else [])]

    hallados = [lugar for lugar in lugares if any(_menciona(respuesta, n) for n in propios(lugar))]
    return hallados[0] if len(hallados) == 1 else None


def _ubicar(respuesta: str, destino: int | None, lugares: list[str]) -> str:
    """Lo que la persona nombra manda sobre la sugerencia del modelo."""
    if nombrada := _nombrada(respuesta, lugares):
        return nombrada
    if destino is not None and 0 <= destino < len(lugares):
        return lugares[destino]
    return SECCION_DECLARADA


async def redactar(
    llm: LLMPort,
    coordinacion: Coordinacion,
    respuestas: list[Respuesta],
    *,
    cv: CVAnalizado,
    palabras_clave: list[str],
    idioma: str,
    rigor: str,
    lugares: list[str] | None = None,
) -> list[Propuesta]:
    """Una llamada redacta todo; el verificador revisa cada línea por separado."""
    lugares = lugares or []
    pedido = {
        "idioma": idioma,
        "ubicaciones": [{"destino": i, "nombre": nombre} for i, nombre in enumerate(lugares)],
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
    destinos = {item.id: item.destino for item in salida.redacciones}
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
            _ubicar(respuesta.texto, destinos.get(indice), lugares),
        ))
    return propuestas
