"""Requisitos largos de una oferta frente a menciones sueltas del CV."""
from agente_cv.schemas.analysis import CVAnalizado, OfertaAnalizada, RequisitoExtraido
from agente_cv.schemas.comparison import ComparacionInput
from agente_cv.services.comparator import RuleComparator
from agente_cv.services.explicacion import explicar

LENGUAJES = "Conocimientos técnicos y dominio de JavaScript (ES6+), PHP, Python, Java y C#."
TITULO = "Profesional titulado o bachiller en Ingeniería Informática."


def comparar(requisito, cv, claves=(), categoria="general"):
    oferta = OfertaAnalizada(
        requisitos=[RequisitoExtraido(tipo="obligatorio", termino=requisito, categoria=categoria)],
        palabras_clave_ats=list(claves),
    )
    return RuleComparator().compare(ComparacionInput(cv=cv, oferta=oferta))


def test_un_requisito_largo_informa_que_menciona_el_cv_sin_darlo_por_cumplido():
    resultado = comparar(
        LENGUAJES,
        CVAnalizado(habilidades_detectadas=["Python", "Java"]),
        ["JavaScript", "PHP", "Python", "Java", "C#", "Docker"],
    )
    requisito = resultado.requisitos_evaluados[0]
    assert requisito.terminos_hallados == ["Python", "Java"]
    assert requisito.terminos_sin_mencion == ["JavaScript", "PHP", "C#"]
    assert requisito.cumple is None and requisito.puntaje is None
    assert "JavaScript, PHP, C#" in resultado.preguntas_aclaratorias[0]
    assert len(resultado.brechas) == 1
    detalle = explicar([requisito.model_dump()])
    assert detalle["requisitos"][0]["estado"] == "con_menciones"


def test_todas_las_palabras_clave_no_bastan_para_dar_el_requisito_por_cumplido():
    resultado = comparar(
        "Conocimiento en Docker y administración de servidores.",
        CVAnalizado(habilidades_detectadas=["Docker"]),
        ["Docker"],
    )
    assert resultado.requisitos_evaluados[0].cumple is None
    assert resultado.preguntas_aclaratorias == []


def test_sin_menciones_se_pregunta_por_el_requisito():
    resultado = comparar("Liderazgo de equipos.", CVAnalizado())
    assert explicar([resultado.requisitos_evaluados[0].model_dump()])["resumen"]["indeterminado"] == 1
    assert "Liderazgo de equipos" in resultado.preguntas_aclaratorias[0]


def test_ser_estudiante_no_acredita_titulo_ni_bachiller():
    for evidencia in ("Estudiante de 8.º ciclo de Ingeniería Informática", "8vo ciclo de Ingeniería Informática"):
        resultado = comparar(TITULO, CVAnalizado(evidencias_verificables=[evidencia]), categoria="formacion")
        assert resultado.requisitos_evaluados[0].cumple is None, evidencia


def test_ser_estudiante_cuenta_si_la_oferta_lo_admite():
    resultado = comparar(
        "Estudiante de Ingeniería Informática desde 7.º ciclo.",
        CVAnalizado(evidencias_verificables=["Estudiante de 8.º ciclo de Ingeniería Informática"]),
        categoria="formacion",
    )
    assert resultado.requisitos_evaluados[0].cumple is True


def test_un_bachiller_sigue_acreditando_formacion():
    resultado = comparar(
        TITULO, CVAnalizado(evidencias_verificables=["Bachiller en Ingeniería Informática"]), categoria="formacion"
    )
    assert resultado.requisitos_evaluados[0].cumple is True
