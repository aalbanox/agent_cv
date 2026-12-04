"""Evaluación manual y opt-in del pipeline con casos sintéticos y LLM real."""

import argparse
import asyncio
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any

from dotenv import load_dotenv

from agente_cv.adapters.llm_adapter import LLMAdapter, ProviderAttempt
from agente_cv.schemas.rewriting import ModoRigor
from agente_cv.services.pipeline import (
    AdaptationPipelineService,
    ResultadoPipelineAdaptacion,
)

REPETICIONES_POR_CASO = 3


@dataclass(frozen=True)
class CasoEvaluacion:
    id: str
    cv_texto: str
    oferta_texto: str
    rigor: ModoRigor


CASOS = (
    CasoEvaluacion(
        id="qa-manual",
        cv_texto=(
            "Experiencia\n"
            "Ejecuté pruebas manuales en una aplicación web.\n"
            "Registré defectos y reproduje errores reportados.\n"
            "Habilidades\n"
            "SQL básico y documentación de incidencias."
        ),
        oferta_texto=(
            "Se busca asistente de QA para ejecutar pruebas manuales, "
            "documentar defectos y colaborar con desarrollo. Selenium es deseable."
        ),
        rigor="moderado",
    ),
    CasoEvaluacion(
        id="api-python-estricto",
        cv_texto=(
            "Experiencia\n"
            "Apoyé el desarrollo de endpoints REST con FastAPI.\n"
            "Añadí pruebas automatizadas con pytest y revisé pull requests.\n"
            "Habilidades\n"
            "Python y Git."
        ),
        oferta_texto=(
            "Se busca desarrollador backend con Python, FastAPI, PostgreSQL y Docker. "
            "Se valora experiencia en pruebas automatizadas."
        ),
        rigor="estricto",
    ),
)


def resumir_llamadas_llm(
    intentos: Sequence[ProviderAttempt],
) -> list[dict[str, Any]]:
    llamadas: dict[str, dict[str, Any]] = {}
    for intento in intentos:
        llamada = llamadas.setdefault(
            intento.call_id,
            {
                "id": intento.call_id,
                "esquema": intento.schema_name,
                "intentos": [],
            },
        )
        resumen_intento = {
            "numero": intento.attempt,
            "proveedor": intento.provider,
            "modelo": intento.model,
            "estado": intento.outcome,
        }
        if intento.error_type is not None:
            resumen_intento["tipo_error"] = intento.error_type
        llamada["intentos"].append(resumen_intento)
    return list(llamadas.values())


def resumir_ejecucion(
    *,
    repeticion: int,
    duracion_segundos: float,
    resultado: ResultadoPipelineAdaptacion | None = None,
    error: Exception | None = None,
    intentos_proveedor: Sequence[ProviderAttempt] = (),
) -> dict[str, Any]:
    llamadas_llm = resumir_llamadas_llm(intentos_proveedor)
    if error is not None:
        return {
            "repeticion": repeticion,
            "estado": "error",
            "tipo_error": type(error).__name__,
            "duracion_segundos": round(duracion_segundos, 3),
            "llamadas_llm": llamadas_llm,
        }

    if resultado is None:
        raise ValueError("Se requiere un resultado o un error para resumir la ejecución.")

    cambios = resultado.cambios
    niveles = Counter(cambio.nivel_fidelidad for cambio in cambios)
    comparacion = resultado.comparacion_inicial
    return {
        "repeticion": repeticion,
        "estado": "completado",
        "duracion_segundos": round(duracion_segundos, 3),
        "cambios_propuestos": resultado.total_propuestos,
        "cambios_bloqueados": resultado.total_bloqueados,
        "reintentos": resultado.total_reintentos,
        "niveles_fidelidad": {str(nivel): niveles.get(nivel, 0) for nivel in range(4)},
        "comparacion_t11": (
            {
                "puntaje_preliminar": resultado.puntaje_inicial,
                "requisitos_evaluados": len(comparacion.requisitos_evaluados),
                "requisitos_cumplidos": sum(
                    requisito.cumple is True
                    for requisito in comparacion.requisitos_evaluados
                ),
                "requisitos_indeterminados": sum(
                    requisito.cumple is None
                    for requisito in comparacion.requisitos_evaluados
                ),
                "brechas": len(comparacion.brechas),
            }
            if comparacion is not None
            else None
        ),
        "llamadas_llm": llamadas_llm,
    }


def resumir_puntajes_por_caso(
    casos: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    resumen = []
    for caso in casos:
        puntajes = [
            ejecucion["comparacion_t11"]["puntaje_preliminar"]
            for ejecucion in caso["ejecuciones"]
            if ejecucion["estado"] == "completado"
            and ejecucion.get("comparacion_t11") is not None
            and ejecucion["comparacion_t11"].get("puntaje_preliminar") is not None
        ]
        resumen.append(
            {
                "caso": caso["caso"],
                "repeticiones_con_puntaje": len(puntajes),
                "puntaje_promedio": (
                    round(sum(puntajes) / len(puntajes), 2)
                    if puntajes
                    else None
                ),
                "puntaje_minimo": min(puntajes) if puntajes else None,
                "puntaje_maximo": max(puntajes) if puntajes else None,
            }
        )
    return resumen


def construir_informe(
    casos: list[dict[str, Any]],
    repeticiones: int,
) -> dict[str, Any]:
    return {
        "version": 3,
        "generado_en_utc": datetime.now(timezone.utc).isoformat(),
        "repeticiones_por_caso": repeticiones,
        "datos": (
            "Casos sintéticos. No se guardan CV ni respuestas crudas; "
            "se registra proveedor, modelo, esquema y resultado por llamada."
        ),
        "puntaje_ats": None,
        "puntaje_pendiente": (
            "T11: falta validar la interpretación completa de RN09; los puntajes "
            "por caso son preliminares, no ATS definitivos."
        ),
        "comparador_t11": {
            "estado": "preliminar_no_validado",
            "validacion_pendiente": "interpretación completa de RN09",
            "por_caso": resumir_puntajes_por_caso(casos),
        },
        "casos": casos,
    }


async def evaluar_caso(
    caso: CasoEvaluacion,
    pipeline: AdaptationPipelineService,
    *,
    repeticiones: int,
    intentos_proveedor: list[ProviderAttempt],
) -> dict[str, Any]:
    ejecuciones = []
    for repeticion in range(1, repeticiones + 1):
        inicio = time.perf_counter()
        inicio_intentos = len(intentos_proveedor)
        try:
            resultado = await pipeline.run(
                cv_texto=caso.cv_texto,
                oferta_texto=caso.oferta_texto,
                rigor=caso.rigor,
            )
        except (RuntimeError, ValueError) as exc:
            ejecuciones.append(
                resumir_ejecucion(
                    repeticion=repeticion,
                    duracion_segundos=time.perf_counter() - inicio,
                    error=exc,
                    intentos_proveedor=intentos_proveedor[inicio_intentos:],
                )
            )
        else:
            ejecuciones.append(
                resumir_ejecucion(
                    repeticion=repeticion,
                    duracion_segundos=time.perf_counter() - inicio,
                    resultado=resultado,
                    intentos_proveedor=intentos_proveedor[inicio_intentos:],
                )
            )

    return {
        "caso": caso.id,
        "rigor": caso.rigor,
        "ejecuciones": ejecuciones,
    }


async def ejecutar_evaluacion(
    repeticiones: int = REPETICIONES_POR_CASO,
) -> dict[str, Any]:
    if not 1 <= repeticiones <= REPETICIONES_POR_CASO:
        raise ValueError(
            f"Las repeticiones deben estar entre 1 y {REPETICIONES_POR_CASO}."
        )

    intentos_proveedor: list[ProviderAttempt] = []
    pipeline = AdaptationPipelineService(
        LLMAdapter(on_provider_attempt=intentos_proveedor.append)
    )
    resultados = [
        await evaluar_caso(
            caso,
            pipeline,
            repeticiones=repeticiones,
            intentos_proveedor=intentos_proveedor,
        )
        for caso in CASOS
    ]
    return construir_informe(resultados, repeticiones)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Ejecuta 3 veces cada caso sintético contra el LLM configurado. "
            "Puede consumir cuota del proveedor."
        )
    )
    parser.add_argument(
        "--confirmar-llamadas-externas",
        action="store_true",
        help="Confirma que autorizas llamadas reales al proveedor LLM y posible consumo de cuota.",
    )
    parser.add_argument(
        "--repeticiones",
        type=int,
        choices=range(1, REPETICIONES_POR_CASO + 1),
        default=REPETICIONES_POR_CASO,
        help=f"Repeticiones por caso (1-{REPETICIONES_POR_CASO}; por defecto: {REPETICIONES_POR_CASO}).",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        help="Ruta opcional para guardar el informe JSON sin textos de CV ni respuestas del LLM.",
    )
    args = parser.parse_args(argv)

    if not args.confirmar_llamadas_externas:
        parser.error("Agrega --confirmar-llamadas-externas para autorizar llamadas al LLM.")

    load_dotenv(Path(__file__).resolve().parent / ".env")
    if not any(os.getenv(name) for name in ("GEMINI_API_KEY", "GROQ_API_KEY")):
        parser.error("Configura GEMINI_API_KEY o GROQ_API_KEY en backend/.env.")

    informe = asyncio.run(ejecutar_evaluacion(args.repeticiones))
    contenido = json.dumps(informe, ensure_ascii=False, indent=2)

    if args.salida:
        if args.salida.exists():
            raise FileExistsError(f"El archivo de salida ya existe: {args.salida}")
        args.salida.write_text(contenido + "\n", encoding="utf-8")
    else:
        print(contenido)

    fallidas = sum(
        ejecucion["estado"] == "error"
        for caso in informe["casos"]
        for ejecucion in caso["ejecuciones"]
    )
    return 1 if fallidas else 0


if __name__ == "__main__":
    raise SystemExit(main())
