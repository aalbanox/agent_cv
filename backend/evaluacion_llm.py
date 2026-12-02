"""Evaluación manual y opt-in del pipeline con casos sintéticos y LLM real."""

import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any

from dotenv import load_dotenv

from agente_cv.adapters.llm_adapter import LLMAdapter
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


def resumir_ejecucion(
    *,
    repeticion: int,
    duracion_segundos: float,
    resultado: ResultadoPipelineAdaptacion | None = None,
    error: Exception | None = None,
) -> dict[str, Any]:
    if error is not None:
        return {
            "repeticion": repeticion,
            "estado": "error",
            "tipo_error": type(error).__name__,
            "duracion_segundos": round(duracion_segundos, 3),
        }

    if resultado is None:
        raise ValueError("Se requiere un resultado o un error para resumir la ejecución.")

    cambios = resultado.cambios
    niveles = Counter(cambio.nivel_fidelidad for cambio in cambios)
    return {
        "repeticion": repeticion,
        "estado": "completado",
        "duracion_segundos": round(duracion_segundos, 3),
        "cambios_propuestos": resultado.total_propuestos,
        "cambios_bloqueados": resultado.total_bloqueados,
        "reintentos": resultado.total_reintentos,
        "niveles_fidelidad": {str(nivel): niveles.get(nivel, 0) for nivel in range(4)},
    }


async def evaluar_caso(
    caso: CasoEvaluacion,
    pipeline: AdaptationPipelineService,
    *,
    repeticiones: int,
) -> dict[str, Any]:
    ejecuciones = []
    for repeticion in range(1, repeticiones + 1):
        inicio = time.perf_counter()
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
                )
            )
        else:
            ejecuciones.append(
                resumir_ejecucion(
                    repeticion=repeticion,
                    duracion_segundos=time.perf_counter() - inicio,
                    resultado=resultado,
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

    pipeline = AdaptationPipelineService(LLMAdapter())
    resultados = [
        await evaluar_caso(caso, pipeline, repeticiones=repeticiones)
        for caso in CASOS
    ]
    return {
        "version": 1,
        "generado_en_utc": datetime.now(timezone.utc).isoformat(),
        "repeticiones_por_caso": repeticiones,
        "datos": "Casos sintéticos. El informe no guarda textos de CV ni respuestas del LLM.",
        "puntaje_ats": None,
        "puntaje_pendiente": "T11: el comparador aún no está implementado.",
        "casos": resultados,
    }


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
