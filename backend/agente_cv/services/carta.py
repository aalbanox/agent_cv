"""Carta de presentación con citas literales y verificación por párrafo (RF32, RN19)."""
import json
from dataclasses import dataclass
from functools import partial

from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.generacion import CartaGenerada
from agente_cv.services._llm_helpers import invoke_structured, load_system_prompt
from agente_cv.services.fuentes import Fuentes, cita_literal, marcadores_conocidos
from agente_cv.services.orchestrator import Coordinacion
from agente_cv.services.verifier import ChangeVerifier

INSTRUCCION = load_system_prompt("carta.txt")
INSTRUCCION_VERIFICADOR = load_system_prompt("verificador_texto.txt")


@dataclass(frozen=True)
class Carta:
    texto: str
    preguntas: list[str]
    descartados: int


async def generar_carta(llm: LLMPort, coordinacion: Coordinacion, fuentes: Fuentes) -> Carta:
    pedido = {
        "idioma": fuentes.idioma,
        "puesto": fuentes.puesto,
        "empresa": fuentes.empresa,
        "requisitos_oferta": fuentes.requisitos,
        "cv": fuentes.cv_texto,
    }
    borrador = await coordinacion.ejecutar(
        "carta",
        partial(
            invoke_structured,
            llm,
            prompt="Redacta la carta con estos datos:\n" + json.dumps(pedido, ensure_ascii=False),
            esquema=CartaGenerada,
            system_instruction=INSTRUCCION,
        ),
    )
    verificador = ChangeVerifier(llm)
    aceptados: list[str] = []
    preguntas: list[str] = []
    descartados = 0
    for parrafo in borrador.parrafos:
        citas = [c for c in parrafo.citas if cita_literal(c, fuentes.cv_texto)]
        if not citas or not marcadores_conocidos(parrafo.texto, fuentes):
            descartados += 1
            continue
        evaluacion = await coordinacion.ejecutar(
            "verificador",
            partial(
                verificador.evaluar_texto,
                fuente="\n".join(citas),
                texto=parrafo.texto,
                seccion=f"carta para {fuentes.puesto} en {fuentes.empresa}"[:255],
                cv_analizado=fuentes.cv,
                rigor=fuentes.rigor,
                system_instruction=INSTRUCCION_VERIFICADOR,
            ),
        )
        if evaluacion.nivel_fidelidad <= fuentes.nivel_maximo:
            aceptados.append(parrafo.texto.strip())
            continue
        descartados += 1
        for dato in evaluacion.afirmaciones_no_respaldadas:
            pregunta = (
                f"La carta no incluyó «{dato}» porque el CV no lo respalda. "
                "Si es cierto, añádelo a tu CV con un dato concreto."
            )
            if pregunta not in preguntas:
                preguntas.append(pregunta)
    return Carta(
        texto=_armar(aceptados, fuentes) if aceptados else "",
        preguntas=preguntas,
        descartados=descartados,
    )


def _armar(parrafos: list[str], fuentes: Fuentes) -> str:
    """Saludo y despedida fijos: no afirman nada sobre la persona."""
    if fuentes.idioma == "en":
        saludo = f"Dear {fuentes.empresa} hiring team," if fuentes.empresa else "Dear hiring team,"
        despedida = "Sincerely,"
    else:
        saludo = (
            f"Estimado equipo de {fuentes.empresa}:"
            if fuentes.empresa
            else "Estimado equipo de selección:"
        )
        despedida = "Atentamente,"
    return "\n\n".join([saludo, *parrafos, despedida])
