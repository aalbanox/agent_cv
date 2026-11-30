from types import SimpleNamespace

from evaluacion_llm import (
    CASOS,
    REPETICIONES_POR_CASO,
    resumir_ejecucion,
)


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
    }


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
    }
