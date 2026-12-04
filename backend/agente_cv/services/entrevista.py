"""Simulador de entrevista ligado a brechas y citas del CV (RF31, RN19)."""
import json
from functools import partial
from uuid import uuid4

from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.generacion import EntrevistaGenerada, RetroalimentacionGenerada
from agente_cv.schemas.rewriting import RespuestaAclaratoria
from agente_cv.services._llm_helpers import invoke_structured, load_system_prompt
from agente_cv.services.fuentes import MARCADOR, Fuentes, cita_literal, marcadores_conocidos
from agente_cv.services.orchestrator import Coordinacion
from agente_cv.services.verifier import ChangeVerifier

INSTRUCCION = load_system_prompt("entrevista.txt")
INSTRUCCION_COMENTARIOS = load_system_prompt("retroalimentacion.txt")
INSTRUCCION_VERIFICADOR = load_system_prompt("verificador_texto.txt")


async def generar_preguntas(
    llm: LLMPort, coordinacion: Coordinacion, fuentes: Fuentes
) -> tuple[list[dict], int]:
    pedido = {
        "idioma": fuentes.idioma,
        "puesto": fuentes.puesto,
        "brechas": fuentes.brechas,
        "cv": fuentes.cv_texto,
    }
    borrador = await coordinacion.ejecutar(
        "simulador",
        partial(
            invoke_structured,
            llm,
            prompt="Prepara las preguntas con estos datos:\n" + json.dumps(pedido, ensure_ascii=False),
            esquema=EntrevistaGenerada,
            system_instruction=INSTRUCCION,
        ),
    )
    verificador = ChangeVerifier(llm)
    preguntas: list[dict] = []
    descartadas = 0
    for item in borrador.preguntas:
        brecha = item.brecha if item.brecha in fuentes.brechas else None
        cita = item.cita if item.cita and cita_literal(item.cita, fuentes.cv_texto) else None
        if not (brecha or cita) or not marcadores_conocidos(item.texto, fuentes):
            descartadas += 1
            continue
        evaluacion = await coordinacion.ejecutar(
            "verificador",
            partial(
                verificador.evaluar_texto,
                fuente=cita or f"Requisito de la oferta sin evidencia en el CV: {brecha}",
                texto=item.texto,
                seccion="pregunta de entrevista",
                cv_analizado=fuentes.cv,
                rigor=fuentes.rigor,
                system_instruction=INSTRUCCION_VERIFICADOR,
            ),
        )
        if evaluacion.nivel_fidelidad > fuentes.nivel_maximo:
            descartadas += 1
            continue
        preguntas.append(
            {"id": str(uuid4()), "texto": item.texto.strip(), "brecha": brecha, "cita": cita}
        )
    return preguntas, descartadas


async def comentar_respuestas(
    llm: LLMPort,
    coordinacion: Coordinacion,
    fuentes: Fuentes,
    preguntas: list[dict],
    respuestas: list[dict],
) -> tuple[list[dict], int]:
    """``respuestas`` ya viene enmascarado: [{"pregunta_id", "texto"}]."""
    por_id = {p["id"]: p for p in preguntas}
    pares = [
        {
            "pregunta_id": r["pregunta_id"],
            "pregunta": por_id[r["pregunta_id"]]["texto"],
            "respuesta": r["texto"],
        }
        for r in respuestas
    ]
    pedido = {"idioma": fuentes.idioma, "cv": fuentes.cv_texto, "respuestas": pares}
    borrador = await coordinacion.ejecutar(
        "simulador",
        partial(
            invoke_structured,
            llm,
            prompt="Comenta estas respuestas:\n" + json.dumps(pedido, ensure_ascii=False),
            esquema=RetroalimentacionGenerada,
            system_instruction=INSTRUCCION_COMENTARIOS,
        ),
    )
    verificador = ChangeVerifier(llm)
    pendientes = {par["pregunta_id"]: par for par in pares}
    comentarios: list[dict] = []
    descartados = 0
    for item in borrador.comentarios:
        par = pendientes.pop(item.pregunta_id, None)
        texto = f"{item.fortaleza}\n{item.mejora}"
        if par is None or not marcadores_conocidos_en(texto, par["respuesta"], fuentes):
            descartados += 1
            continue
        evaluacion = await coordinacion.ejecutar(
            "verificador",
            partial(
                verificador.evaluar_texto,
                fuente=par["respuesta"],
                texto=texto,
                seccion="comentario de entrevista",
                cv_analizado=fuentes.cv,
                respuestas_usuario=(
                    RespuestaAclaratoria(pregunta=par["pregunta"], respuesta=par["respuesta"]),
                ),
                rigor=fuentes.rigor,
                system_instruction=INSTRUCCION_VERIFICADOR,
            ),
        )
        if evaluacion.nivel_fidelidad > fuentes.nivel_maximo:
            descartados += 1
            continue
        comentarios.append(item.model_dump())
    return comentarios, descartados


def marcadores_conocidos_en(texto: str, respuesta: str, fuentes: Fuentes) -> bool:
    """Un comentario puede repetir marcadores que la respuesta ya traía."""
    for marca in set(MARCADOR.findall(respuesta)):
        texto = texto.replace(marca, "")
    return marcadores_conocidos(texto, fuentes)
