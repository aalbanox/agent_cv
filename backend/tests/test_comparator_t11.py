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


    def test_reconoce_sql_en_requisito_ampliado(self):
        cv = CVAnalizado(habilidades_detectadas=["SQL básico"])
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="bases de datos SQL",
                    categoria="base de datos",
                )
            ]
        )
        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )
        self.assertTrue(resultado.requisitos_evaluados[0].cumple)

    def test_reconoce_git_en_requisito_ampliado(self):
        cv = CVAnalizado(habilidades_detectadas=["Git"])
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="control de versiones con Git",
                    categoria="herramienta",
                )
            ]
        )
        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )
        self.assertTrue(resultado.requisitos_evaluados[0].cumple)

    def test_reconoce_formacion_en_ingenieria_informatica(self):
        cv = CVAnalizado(
            secciones=[
                SeccionCV(
                    nombre="Formación Académica",
                    contenido="Ingeniería Informática",
                )
            ]
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="formación en Ingeniería Informática o carreras afines",
                    categoria="formacion",
                )
            ]
        )
        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )
        self.assertTrue(resultado.requisitos_evaluados[0].cumple)

    def test_no_inventa_experiencia_en_apis_rest(self):
        cv = CVAnalizado(
            habilidades_detectadas=["Python", "SQL", "Git"]
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="desarrollo de APIs REST",
                    categoria="habilidad",
                )
            ]
        )
        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )
        self.assertFalse(resultado.requisitos_evaluados[0].cumple)
        self.assertEqual(len(resultado.brechas), 1)


    def test_puntaje_completo_sin_requisito_formacion(self):
        cv = CVAnalizado(
            habilidades_detectadas=["Python", "Git"]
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
                    termino="Git",
                    categoria="herramienta",
                ),
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(resultado.puntaje_inicial, 100)

    def test_puntaje_parcial_sin_requisito_formacion(self):
        cv = CVAnalizado(
            habilidades_detectadas=["Python"]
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
                    termino="Git",
                    categoria="herramienta",
                ),
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(resultado.puntaje_inicial, 71)

    def test_puntaje_completo_con_formacion(self):
        cv = CVAnalizado(
            habilidades_detectadas=["Python"],
            secciones=[
                SeccionCV(
                    nombre="Formación Académica",
                    contenido="Ingeniería Informática",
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
                    termino="Ingeniería Informática",
                    categoria="formacion",
                ),
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(resultado.puntaje_inicial, 100)


if __name__ == "__main__":
    unittest.main()