"""Una habilidad listada en el CV no puede atribuirse a otra experiencia (RN19)."""
import pytest

from agente_cv.schemas import CambioPropuesto, CVAnalizado, RespuestaAclaratoria
from agente_cv.services import ChangeVerifier
from agente_cv.services.verifier import habilidades_trasladadas

CV = "Proyecto\nDesarrollé una API de inventario en Python.\nHabilidades\nPython, Git, C"
ANALIZADO = CVAnalizado(habilidades_detectadas=["Python", "Git", "C", "Diseño"])


def cambio(propuesto, seccion="Proyectos"):
    return CambioPropuesto(
        seccion=seccion,
        texto_original="Desarrollé una API de inventario en Python.",
        texto_propuesto=propuesto,
        fuente="Habilidades",
    )


class FalsoLLM:
    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.llamadas = 0

    def generar(self, prompt, esquema, system_instruction=None):
        self.llamadas += 1
        return self.respuestas.pop(0)


FIEL = {"nivel_fidelidad": 1, "es_fiel": True, "razon": "Respaldado.", "afirmaciones_no_respaldadas": []}


@pytest.mark.parametrize(
    "propuesto, seccion, respuestas, esperado",
    [
        ("Desarrollé en Python una API de inventario versionada con GIT.", "Proyectos", [], ["Git"]),
        ("Desarrollé una API de inventario en Python con diseno propio.", "Proyectos", [], ["Diseño"]),
        ("Desarrollé una API de inventario en Python con GitHub y C++.", "Proyectos", [], []),
        ("Desarrollador con Python y Git.", "Resumen profesional", [], []),
        (
            "Desarrollé una API de inventario en Python versionada con Git.",
            "Proyectos",
            [RespuestaAclaratoria(pregunta="¿Dónde usaste Git?", respuesta="Usé Git en esa API.")],
            [],
        ),
    ],
)
def test_detecta_solo_habilidades_trasladadas(propuesto, seccion, respuestas, esperado):
    assert habilidades_trasladadas(cambio(propuesto, seccion), ANALIZADO, respuestas) == esperado


def test_corrige_sin_gastar_una_evaluacion_en_la_atribucion():
    llm = FalsoLLM(
        {"texto_propuesto": "En Python, desarrollé una API de inventario.", "fuente": "Proyectos"},
        FIEL,
    )
    resultado = ChangeVerifier(llm).verify_change(
        cambio("Desarrollé una API de inventario en Python con Git."),
        texto_enmascarado=CV,
        cv_analizado=ANALIZADO,
    )
    assert resultado.estado == "propuesto"
    assert "Git" not in resultado.texto_propuesto
    assert resultado.reintentos == 1
    assert llm.llamadas == 2


def test_bloquea_si_la_correccion_insiste():
    insiste = {"texto_propuesto": "API de inventario en Python con Git.", "fuente": "Habilidades"}
    resultado = ChangeVerifier(FalsoLLM(insiste, insiste)).verify_change(
        cambio("Desarrollé una API de inventario en Python con Git."),
        texto_enmascarado=CV,
        cv_analizado=ANALIZADO,
    )
    assert resultado.estado == "bloqueado"
    assert resultado.afirmaciones_no_respaldadas == ["Git"]
