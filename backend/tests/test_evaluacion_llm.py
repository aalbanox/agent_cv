import asyncio
from types import SimpleNamespace

import pytest

from evaluacion_llm import (
    CASOS,
    REPETICIONES_POR_CASO,
    construir_informe,
    evaluar_caso,
    resumir_llamadas_llm,
    resumir_ejecucion,
    resumir_puntajes_por_caso,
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
        comparacion_inicial=SimpleNamespace(
            requisitos_evaluados=[
                SimpleNamespace(cumple=True),
                SimpleNamespace(cumple=False),
                SimpleNamespace(cumple=None),
            ],
            brechas=[SimpleNamespace(requisito_faltante="Docker")],
        ),
        puntaje_inicial=60,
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
        "comparacion_t11": {
            "puntaje_preliminar": 60,
            "requisitos_evaluados": 3,
            "requisitos_cumplidos": 1,
            "requisitos_indeterminados": 1,
            "brechas": 1,
        },
        "llamadas_llm": [],
    }


def test_resumen_puntajes_por_caso_ignora_errores_y_conserva_cero():
    resumen = resumir_puntajes_por_caso(
        [
            {
                "caso": "caso-con-puntajes",
                "ejecuciones": [
                    {
                        "estado": "completado",
                        "comparacion_t11": {"puntaje_preliminar": 0},
                    },
                    {
                        "estado": "completado",
                        "comparacion_t11": {"puntaje_preliminar": 80},
                    },
                    {
                        "estado": "error",
                        "comparacion_t11": {"puntaje_preliminar": 100},
                    },
                    {"estado": "completado", "comparacion_t11": None},
                ],
            },
            {
                "caso": "caso-sin-puntajes",
                "ejecuciones": [
                    {"estado": "error", "comparacion_t11": None},
                ],
            },
        ]
    )

    assert resumen == [
        {
            "caso": "caso-con-puntajes",
            "repeticiones_con_puntaje": 2,
            "puntaje_promedio": 40.0,
            "puntaje_minimo": 0,
            "puntaje_maximo": 80,
        },
        {
            "caso": "caso-sin-puntajes",
            "repeticiones_con_puntaje": 0,
            "puntaje_promedio": None,
            "puntaje_minimo": None,
            "puntaje_maximo": None,
        },
    ]


def test_informe_version_3_expone_puntajes_preliminares_sin_ats_definitivo():
    casos = [
        {
            "caso": "caso-sintetico",
            "ejecuciones": [
                {
                    "estado": "completado",
                    "comparacion_t11": {
                        "puntaje_preliminar": 60,
                        "requisitos_evaluados": 2,
                        "requisitos_cumplidos": 1,
                        "brechas": 1,
                    },
                },
                {"estado": "error", "tipo_error": "RuntimeError"},
            ],
        }
    ]

    informe = construir_informe(casos, repeticiones=2)

    assert informe["version"] == 3
    assert informe["puntaje_ats"] is None
    assert informe["casos"] == casos
    assert informe["comparador_t11"] == {
        "estado": "preliminar_no_validado",
        "validacion_pendiente": "interpretación completa de RN09",
        "por_caso": [
            {
                "caso": "caso-sintetico",
                "repeticiones_con_puntaje": 1,
                "puntaje_promedio": 60.0,
                "puntaje_minimo": 60,
                "puntaje_maximo": 60,
            }
        ],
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
                comparacion_inicial=SimpleNamespace(
                    requisitos_evaluados=[],
                    brechas=[],
                ),
                puntaje_inicial=0,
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
