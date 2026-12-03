import unittest

from agente_cv.schemas.analysis import (
    CVAnalizado,
    OfertaAnalizada,
    RequisitoExtraido,
    SeccionCV,
)
from agente_cv.schemas.comparison import ComparacionInput
from agente_cv.services.comparator import RuleComparator


class TestRuleComparator(unittest.TestCase):

    def setUp(self):
        self.comparator = RuleComparator()

    def test_compara_requisitos_obligatorios_y_deseables(self):
        cv = CVAnalizado(
            habilidades_detectadas=["Python", "Git"],
            secciones=[
                SeccionCV(
                    nombre="Proyectos",
                    contenido="Desarrollo de aplicaciones con Python",
                    elementos=["Uso de Git"],
                )
            ],
        )

        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Python",
                    categoria="lenguaje",
                ),
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="SQL",
                    categoria="base de datos",
                ),
                RequisitoExtraido(
                    tipo="deseable",
                    termino="Git",
                    categoria="herramienta",
                ),
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(len(resultado.requisitos_evaluados), 3)
        self.assertTrue(resultado.requisitos_evaluados[0].cumple)
        self.assertFalse(resultado.requisitos_evaluados[1].cumple)
        self.assertTrue(resultado.requisitos_evaluados[2].cumple)
        self.assertEqual(len(resultado.brechas), 1)
        self.assertEqual(resultado.brechas[0].requisito_faltante, "SQL")

    def test_comparacion_no_distingue_mayusculas_ni_tildes(self):
        cv = CVAnalizado(
            habilidades_detectadas=["Programación básica"],
        )

        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="PROGRAMACION BASICA",
                    categoria="habilidad",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertTrue(resultado.requisitos_evaluados[0].cumple)

    def test_no_coincide_un_requisito_dentro_de_otra_palabra(self):
        cv = CVAnalizado(
            habilidades_detectadas=["JavaScript"],
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Java",
                    categoria="lenguaje",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertFalse(resultado.requisitos_evaluados[0].cumple)
        self.assertEqual(resultado.brechas[0].requisito_faltante, "Java")

    def test_puntaje_es_determinista(self):
        cv = CVAnalizado(
            habilidades_detectadas=["Python", "Git"],
        )

        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Python",
                    categoria="lenguaje",
                ),
                RequisitoExtraido(
                    tipo="deseable",
                    termino="Docker",
                    categoria="herramienta",
                ),
            ]
        )

        entrada = ComparacionInput(cv=cv, oferta=oferta)

        resultado1 = self.comparator.compare(entrada)
        resultado2 = self.comparator.compare(entrada)

        self.assertEqual(
            resultado1.puntaje_inicial,
            resultado2.puntaje_inicial,
        )

    def test_oferta_sin_requisitos(self):
        cv = CVAnalizado()
        oferta = OfertaAnalizada()

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(resultado.puntaje_inicial, 0)
        self.assertEqual(resultado.requisitos_evaluados, [])
        self.assertEqual(resultado.brechas, [])


if __name__ == "__main__":
    unittest.main()