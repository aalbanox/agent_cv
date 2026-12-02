import asyncio
from types import SimpleNamespace

import pytest

from evaluacion_llm import (
    CASOS,
    REPETICIONES_POR_CASO,
    evaluar_caso,
    resumir_llamadas_llm,
    resumir_ejecucion,
)
from agente_cv.adapters.llm_adapter import ProviderAttempt


def test_casos_de_evaluacion_son_sinteticos_y_tienen_dos_niveles_de_rigor():
    assert len(CASOS) == 2
    assert {caso.rigor for caso in CASOS} == {"moderado", "estricto"}
    assert REPETICIONES_POR_CASO == 3
    assert all("@" not in caso.cv_texto for caso in CASOS)


def test_resumen_mide_niveles_y_reintentos_sin_incluir_textos():
    resultado = SimpleNamespace(
        cambios=[
            SimpleNamespace(nivel_fidelidad=0),
            SimpleNamespace(nivel_fidelidad=2),
        ],
        total_propuestos=1,
        total_bloqueados=1,
        total_reintentos=2,
    )

    resumen = resumir_ejecucion(
        repeticion=1,
        duracion_segundos=1.23456,
        resultado=resultado,
    )

    assert resumen == {
        "repeticion": 1,
        "estado": "completado",
        "duracion_segundos": 1.235,
        "cambios_propuestos": 1,
        "cambios_bloqueados": 1,
        "reintentos": 2,
        "niveles_fidelidad": {"0": 1, "1": 0, "2": 1, "3": 0},
        "llamadas_llm": [],
    }


def test_resumen_agrupa_reintentos_y_identifica_el_proveedor_exitoso():
    intentos = [
        ProviderAttempt(
            call_id="llamada-1",
            attempt=1,
            provider="gemini",
            model="gemini-test",
            schema_name="_DemoSchema",
            outcome="error",
            error_type="ClientError",
        ),
        ProviderAttempt(
            call_id="llamada-1",
            attempt=2,
            provider="groq",
            model="groq-test",
            schema_name="_DemoSchema",
            outcome="success",
        ),
    ]

    llamadas = resumir_llamadas_llm(intentos)

    assert llamadas == [
        {
            "id": "llamada-1",
            "esquema": "_DemoSchema",
            "intentos": [
                {
                    "numero": 1,
                    "proveedor": "gemini",
                    "modelo": "gemini-test",
                    "estado": "error",
                    "tipo_error": "ClientError",
                },
                {
                    "numero": 2,
                    "proveedor": "groq",
                    "modelo": "groq-test",
                    "estado": "success",
                },
            ],
        }
    ]


def test_resumen_de_error_no_expone_el_mensaje_del_proveedor():
    resumen = resumir_ejecucion(
        repeticion=2,
        duracion_segundos=0.25,
        error=RuntimeError("mensaje interno"),
    )

    assert resumen == {
        "repeticion": 2,
        "estado": "error",
        "tipo_error": "RuntimeError",
        "duracion_segundos": 0.25,
        "llamadas_llm": [],
    }


def test_resumen_exige_resultado_o_error():
    with pytest.raises(ValueError, match="Se requiere un resultado o un error"):
        resumir_ejecucion(repeticion=1, duracion_segundos=0.1)


def test_evaluar_caso_respeta_el_limite_de_repeticiones():
    intentos_proveedor = []

    class PipelineFalso:
        def __init__(self):
            self.llamadas = 0

        async def run(self, **_):
            self.llamadas += 1
            intentos_proveedor.append(
                ProviderAttempt(
                    call_id=f"llamada-{self.llamadas}",
                    attempt=1,
                    provider="gemini",
                    model="gemini-test",
                    schema_name="_DemoSchema",
                    outcome="success",
                )
            )
            return SimpleNamespace(
                cambios=[],
                total_propuestos=0,
                total_bloqueados=0,
                total_reintentos=0,
            )

    pipeline = PipelineFalso()
    resumen = asyncio.run(
        evaluar_caso(
            CASOS[0],
            pipeline,
            repeticiones=2,
            intentos_proveedor=intentos_proveedor,
        )
    )

    assert pipeline.llamadas == 2
    assert len(resumen["ejecuciones"]) == 2
    assert [
        ejecucion["llamadas_llm"][0]["id"]
        for ejecucion in resumen["ejecuciones"]
    ] == ["llamada-1", "llamada-2"]
