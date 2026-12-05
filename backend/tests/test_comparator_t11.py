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
        # Sin mención de SQL no se afirma incumplimiento (D2).
        self.assertIsNone(resultado.requisitos_evaluados[1].cumple)
        self.assertTrue(resultado.requisitos_evaluados[2].cumple)
        self.assertEqual(len(resultado.brechas), 1)
        self.assertEqual(resultado.brechas[0].requisito_faltante, "SQL")
        self.assertIsNone(resultado.puntaje_inicial)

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

        self.assertIsNone(resultado.puntaje_inicial)
        self.assertEqual(resultado.requisitos_evaluados, [])
        self.assertEqual(resultado.brechas, [])
        self.assertTrue(resultado.preguntas_aclaratorias)

    def test_peso_disponible_se_redistribuye_si_no_hay_criterios_especializados(self):
        cv = CVAnalizado(habilidades_detectadas=["Python"])
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Python",
                    categoria="lenguaje",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(resultado.puntaje_inicial, 100)

    def test_nivel_adyacente_inferior_recibe_puntaje_parcial(self):
        cv = CVAnalizado(
            evidencias_verificables=[
                "Desarrollador semi-senior con responsabilidades técnicas."
            ]
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Senior",
                    categoria="nivel de experiencia",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        requisito = resultado.requisitos_evaluados[0]
        self.assertEqual(requisito.puntaje, 50)
        self.assertFalse(requisito.cumple)
        self.assertEqual(resultado.puntaje_inicial, 50)

    def test_nivel_superior_cumple_el_requisito(self):
        cv = CVAnalizado(
            evidencias_verificables=["Senior software developer."]
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Junior",
                    categoria="nivel de experiencia",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(resultado.requisitos_evaluados[0].puntaje, 100)
        self.assertEqual(resultado.puntaje_inicial, 100)

    def test_dos_niveles_inferiores_no_cumplen(self):
        cv = CVAnalizado(evidencias_verificables=["Junior developer."])
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Senior",
                    categoria="nivel_experiencia",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(resultado.requisitos_evaluados[0].puntaje, 0)
        self.assertEqual(resultado.puntaje_inicial, 0)

    def test_formacion_un_nivel_inferior_recibe_puntaje_parcial(self):
        cv = CVAnalizado(
            evidencias_verificables=["Licenciatura en sistemas."]
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Maestría",
                    categoria="formación académica",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(resultado.requisitos_evaluados[0].puntaje, 50)
        self.assertEqual(resultado.puntaje_inicial, 50)

    def test_falta_de_evidencia_deja_puntaje_final_nulo_y_pide_aclaracion(self):
        cv = CVAnalizado(habilidades_detectadas=["Python"])
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Maestría",
                    categoria="formación",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        requisito = resultado.requisitos_evaluados[0]
        self.assertIsNone(requisito.cumple)
        self.assertIsNone(requisito.puntaje)
        self.assertIsNone(resultado.puntaje_inicial)
        self.assertTrue(resultado.preguntas_aclaratorias)
        self.assertEqual(resultado.brechas, [])

    def test_no_infiere_formacion_desde_secciones_no_verificadas(self):
        cv = CVAnalizado(
            secciones=[
                SeccionCV(
                    nombre="Educación",
                    contenido="Maestría en informática",
                )
            ]
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Maestría",
                    categoria="formacion",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertIsNone(resultado.requisitos_evaluados[0].puntaje)
        self.assertIsNone(resultado.puntaje_inicial)

    def test_nivel_de_formacion_no_reconocido_pide_aclaracion(self):
        cv = CVAnalizado(
            evidencias_verificables=["Especialización en ciberseguridad."]
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Especialización",
                    categoria="formacion",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertIsNone(resultado.requisitos_evaluados[0].puntaje)
        self.assertIsNone(resultado.puntaje_inicial)
        self.assertTrue(resultado.preguntas_aclaratorias)

    def test_categoria_nivel_sin_umbral_explicito_no_asigna_puntaje(self):
        cv = CVAnalizado(
            evidencias_verificables=["Cinco años en ingeniería de software."]
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="Experiencia profesional",
                    categoria="nivel_experiencia",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(
            resultado.requisitos_evaluados[0].dimension,
            "nivel_experiencia",
        )
        self.assertIsNone(resultado.requisitos_evaluados[0].puntaje)
        self.assertIsNone(resultado.puntaje_inicial)
        self.assertTrue(resultado.preguntas_aclaratorias)

    def test_un_anio_menos_recibe_puntaje_parcial(self):
        cv = CVAnalizado(
            evidencias_verificables=["4 años de experiencia en backend."]
        )
        oferta = OfertaAnalizada(
            requisitos=[
                RequisitoExtraido(
                    tipo="obligatorio",
                    termino="5 años de experiencia",
                    categoria="experiencia",
                )
            ]
        )

        resultado = self.comparator.compare(
            ComparacionInput(cv=cv, oferta=oferta)
        )

        self.assertEqual(resultado.requisitos_evaluados[0].puntaje, 50)
        self.assertEqual(resultado.puntaje_inicial, 50)


if __name__ == "__main__":
    unittest.main()