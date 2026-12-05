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
MAX_LINEAS_POR_RESPUESTA = 3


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


def _ubicar(
    respuesta: str, destino: int | None, lugares: list[str], linea: str | None = None
) -> str:
    """Lo que la persona nombra manda sobre la sugerencia del modelo.

    ``linea`` se indica cuando la respuesta se dividió: entonces cada parte puede
    ir a un lugar distinto del que nombra la respuesta completa.
    """
    sugerida = lugares[destino] if destino is not None and 0 <= destino < len(lugares) else None
    if linea is not None:
        if sugerida == "Habilidades":
            return sugerida
        return _nombrada(linea, lugares) or sugerida or _nombrada(respuesta, lugares) or SECCION_DECLARADA
    return _nombrada(respuesta, lugares) or sugerida or SECCION_DECLARADA


def _por_respuesta(redacciones: list[Redaccion]) -> dict[int, list[Redaccion]]:
    """Líneas no vacías ni repetidas de cada respuesta."""
    partes: dict[int, dict[str, Redaccion]] = {}
    for item in redacciones:
        if texto := " ".join(item.texto.split()):
            partes.setdefault(item.id, {}).setdefault(texto, item.model_copy(update={"texto": texto}))
    return {indice: list(lineas.values())[:MAX_LINEAS_POR_RESPUESTA] for indice, lineas in partes.items()}


def _perdido(original: str, redactado: str) -> str | None:
    """Dato de la respuesta que ninguna de sus líneas conserva."""
    if missing_placeholders(original, redactado):
        return "Se perdió un dato protegido."
    if _TIEMPO.search(original) and not _TIEMPO.search(redactado):
        return "La redacción perdió el tiempo que indicaste. Vuelve a adaptar."
    return None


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
    """Una llamada redacta todo, quizá en varias líneas; cada línea se verifica aparte."""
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
    partes = _por_respuesta(salida.redacciones)
    verificador = ChangeVerifier(llm)
    propuestas: list[Propuesta] = []
    for indice, respuesta in enumerate(respuestas):
        lineas = partes.get(indice, [])
        if not lineas:
            continue
        respaldo = f"{respuesta.asunto}: {respuesta.texto}"
        perdido = _perdido(respuesta.texto, " ".join(item.texto for item in lineas))
        for item in lineas:
            texto = item.texto
            ubicacion = _ubicar(
                respuesta.texto, item.destino, lugares, texto if len(lineas) > 1 else None
            )
            anadidas = [
                clave for clave in palabras_clave
                if _menciona(_sin_punto(texto), _sin_punto(clave))
                and not _menciona(_sin_punto(respaldo), _sin_punto(clave))
            ]
            razon = perdido or (f"Añade algo que no escribiste: {', '.join(anadidas)}." if anadidas else None)
            if razon:
                propuestas.append(Propuesta(respuesta, texto, 3, False, razon, ubicacion))
                continue
            evaluacion = await coordinacion.ejecutar(
                "verificador",
                partial(
                    verificador.evaluar_texto,
                    fuente=respaldo,
                    texto=texto,
                    seccion=ubicacion,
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
                evaluacion.nivel_fidelidad <= maximo, evaluacion.razon, ubicacion,
            ))
    return propuestas
