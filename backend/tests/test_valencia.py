import sys
import unittest
from pathlib import Path

from google.genai import types as gemini_types

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from pydantic import ValidationError
from agente_cv.ports import LLMPort, MaskedText, MaskerPort
from agente_cv.schemas import (
    BrechaDetectada,
    CVAnalisisInput,
    CVAnalizado,
    CambioPropuesto,
    EvaluacionFidelidadLLM,
    OfertaAnalizada,
    OfertaInput,
    ReescrituraInput,
    RequisitoEvaluado,
    RespuestaAclaratoria,
    ResultadoComparacion,
    SeccionCV,
    VerificacionInput,
)
from agente_cv.services import CVAnalyzer, ChangeVerifier, OfferAnalyzer, SectionRewriter


class FakeLLM(LLMPort):
    """Doble de prueba determinista que implementa LLMPort."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generar(self, prompt, esquema, system_instruction=None):
        self.calls.append(
            {
                "prompt": prompt,
                "esquema": esquema,
                "system_instruction": system_instruction,
            }
        )
        if not self.responses:
            raise AssertionError("No hay más respuestas configuradas en FakeLLM.")
        next_item = self.responses.pop(0)
        if callable(next_item):
            return next_item(prompt, esquema, system_instruction)
        return next_item


class TestContratosT02(unittest.TestCase):
    def test_esquema_de_fidelidad_usa_rango_compatible_con_gemini(self):
        esquema = EvaluacionFidelidadLLM.model_json_schema()
        nivel = esquema["properties"]["nivel_fidelidad"]

        self.assertEqual(nivel["type"], "integer")
        self.assertEqual(nivel["minimum"], 0)
        self.assertEqual(nivel["maximum"], 3)
        self.assertNotIn("enum", nivel)
        gemini_types.Schema.model_validate(esquema)

    def test_puertos_y_esquemas_validan_reglas(self):
        masked = MaskedText(texto_enmascarado="[NOMBRE]", mapa={"[NOMBRE]": "Ana"})
        self.assertEqual(masked.texto_enmascarado, "[NOMBRE]")
        self.assertTrue(hasattr(MaskerPort, "mask"))
        self.assertTrue(hasattr(MaskerPort, "restore"))

        with self.assertRaises(ValidationError):
            OfertaInput(texto="   ")

        with self.assertRaises(ValidationError):
            CVAnalisisInput(texto_enmascarado="")

        with self.assertRaises(ValidationError):
            CambioPropuesto(
                seccion="Experiencia",
                texto_original="Original",
                texto_propuesto="Propuesto",
                fuente="   ",
            )

        with self.assertRaises(ValidationError):
            EvaluacionFidelidadLLM(
                nivel_fidelidad=4,
                es_fiel=False,
                razon="Fuera de rango",
            )

        comp = ResultadoComparacion(
            requisitos_evaluados=[
                RequisitoEvaluado(tipo="obligatorio", termino="Python", cumple=True, evidencia_cv="Python")
            ],
            brechas=[
                BrechaDetectada(requisito_faltante="Docker", seccion_sugerida="Habilidades", prioridad="alta")
            ],
            puntaje_inicial=78,
            preguntas_aclaratorias=["¿Tienes experiencia con contenedores Docker?"],
        )
        self.assertEqual(comp.puntaje_inicial, 78)

        with self.assertRaises(ValidationError):
            ResultadoComparacion(puntaje_inicial=105)


class TestAnalizadoresT07(unittest.TestCase):
    def test_offer_analyzer_deduplica_y_valida(self):
        llm = FakeLLM(
            [
                {
                    "puesto": "  Desarrollador Backend  ",
                    "empresa": " TechCorp ",
                    "idioma_oferta": "es",
                    "requisitos": [
                        {"tipo": "obligatorio", "termino": "Python", "categoria": "lenguaje"},
                        {"tipo": "obligatorio", "termino": "python", "categoria": "lenguaje"},
                        {"tipo": "deseable", "termino": "FastAPI", "categoria": "framework"},
                    ],
                    "palabras_clave_ats": ["Python", "python", "REST API"],
                    "responsabilidades_clave": ["Diseñar APIs", "Diseñar APIs", "Escribir pruebas"],
                }
            ]
        )

        resultado = OfferAnalyzer(llm).analyze("Buscamos Desarrollador Backend con Python y FastAPI.")
        self.assertIsInstance(resultado, OfertaAnalizada)
        self.assertEqual(resultado.puesto, "Desarrollador Backend")
        self.assertEqual(len(resultado.requisitos), 2)
        self.assertEqual(resultado.palabras_clave_ats, ["Python", "REST API"])
        self.assertEqual(resultado.responsabilidades_clave, ["Diseñar APIs", "Escribir pruebas"])


    def test_cv_analyzer_conserva_marcadores_y_estructura(self):
        llm = FakeLLM(
            [
                {
                    "perfil_resumido": "Ingeniero con experiencia en Python.",
                    "secciones": [
                        {
                            "nombre": "experiencia",
                            "titulo_original": "Experiencia",
                            "contenido": "Desarrollé APIs con Python para inventario.",
                            "elementos": ["Desarrollé APIs con Python para inventario."],
                        }
                    ],
                    "habilidades_detectadas": ["Python", "python", "SQL"],
                    "experiencias_clave": ["APIs con Python"],
                    "idiomas_detectados": ["Español"],
                    "evidencias_verificables": ["Desarrollé APIs con Python para inventario."],
                }
            ]
        )

        resultado = CVAnalyzer(llm).analyze(
            "[NOMBRE]\nExperiencia\nDesarrollé APIs con Python para inventario.",
            secciones_detectadas=("experiencia",),
        )
        self.assertIsInstance(resultado, CVAnalizado)
        self.assertEqual(resultado.habilidades_detectadas, ["Python", "SQL"])
        self.assertIn("experiencia", [s.nombre for s in resultado.secciones])
        self.assertIn('["experiencia"]', llm.calls[0]["prompt"])

        seccion = next(
        s for s in resultado.secciones
        if s.nombre == "experiencia"
    )

        self.assertEqual(
        seccion.contenido,
        "Desarrollé APIs con Python para inventario."
    )

        self.assertIn(
        seccion.contenido,
        "[NOMBRE]\nExperiencia\nDesarrollé APIs con Python para inventario."
    )


    def test_cv_analyzer_no_acepta_contenido_reformulado(self):
        texto_cv = (
            "[NOMBRE]\n"
            "Experiencia\n"
            "Trabajo con Python."
        )

        llm = FakeLLM([
            {
                "perfil_resumido": "Ingeniero Python",
                "secciones": [
                    {
                        "nombre": "experiencia",
                        "titulo_original": "Experiencia",
                        "contenido": "Construyo servicios backend con Python.",
                        "elementos": [
                            "Construyo servicios backend con Python."
                        ],
                    }
                ],
                "habilidades_detectadas": ["Python"],
                "experiencias_clave": [],
                "idiomas_detectados": [],
                "evidencias_verificables": [],
            }
        ])

        resultado = CVAnalyzer(llm).analyze(
            texto_cv,
            secciones_detectadas=("experiencia",),
        )

        for seccion in resultado.secciones:
            self.assertIn(seccion.contenido, texto_cv)


class TestReescritorT12(unittest.TestCase):
    def setUp(self):
        self.cv_texto = (
            "[NOMBRE]\n"
            "Experiencia\n"
            "Apoyo en APIs con Python.\n"
            "Soporte en reportes repetidos.\n"
            "Soporte en reportes repetidos.\n"
            "Habilidades\n"
            "Python y SQL."
        )
        self.cv_analizado = CVAnalizado(
            secciones=[
                SeccionCV(
                    nombre="experiencia",
                    contenido="Apoyo en APIs con Python.\nSoporte en reportes repetidos.",
                ),
                SeccionCV(
                    nombre="habilidades",
                    contenido="Python y SQL.",
                ),
            ],
            evidencias_verificables=["Apoyo en APIs con Python.", "Python y SQL."],
        )
        self.oferta = OfertaAnalizada(
            puesto="Backend Python",
            palabras_clave_ats=["Python", "FastAPI", "SQL"],
        )

    def test_rewriter_filtra_invalidos_y_mantiene_trazabilidad(self):
        llm = FakeLLM(
            [
                {
                    "cambios": [
                        {
                            "seccion": "experiencia",
                            "texto_original": "Apoyo en APIs con Python.",
                            "texto_propuesto": "Desarrollo y mantenimiento de APIs con Python.",
                            "fuente": "Sección Experiencia del CV",
                            "motivo": "Alinea verbo de acción con la oferta.",
                        },
                        {
                            "seccion": "experiencia",
                            "texto_original": "Soporte en reportes repetidos.",
                            "texto_propuesto": "Automatización de reportes.",
                            "fuente": "Sección Experiencia del CV",
                            "motivo": "Ambiguo (aparece 2 veces).",
                        },
                        {
                            "seccion": "experiencia",
                            "texto_original": "Texto inventado que no está.",
                            "texto_propuesto": "Otro texto.",
                            "fuente": "Sección Experiencia del CV",
                            "motivo": "No existe.",
                        },
                    ]
                },
                {
                    "cambios": [
                        {
                            "seccion": "habilidades",
                            "texto_original": "Python y SQL.",
                            "texto_propuesto": "Lenguajes y datos: Python, SQL.",
                            "fuente": "Sección Habilidades del CV",
                            "motivo": "Mejora legibilidad ATS.",
                        }
                    ]
                },
            ]
        )

        entrada = ReescrituraInput(
            texto_enmascarado=self.cv_texto,
            cv_analizado=self.cv_analizado,
            oferta_analizada=self.oferta,
            brechas=[BrechaDetectada(requisito_faltante="FastAPI", seccion_sugerida="habilidades")],
            respuestas_usuario=[
                RespuestaAclaratoria(pregunta="¿Usaste FastAPI?", respuesta="Solo Python estándar y Flask.")
            ],
        )
        resultado = SectionRewriter(llm).rewrite(entrada)

        self.assertEqual(len(resultado.cambios), 2)
        self.assertEqual(resultado.cambios[0].fuente, "Sección Experiencia del CV")
        self.assertEqual(resultado.cambios[1].seccion, "habilidades")
        self.assertEqual(len(resultado.advertencias), 2)

    def test_rewriter_rechaza_si_elimina_placeholder(self):
        texto = "[NOMBRE]\nPerfil\n[NOMBRE] desarrolla software en Python."
        cv_analizado = CVAnalizado(
            secciones=[SeccionCV(nombre="perfil", contenido="[NOMBRE] desarrolla software en Python.")]
        )
        llm = FakeLLM(
            [
                {
                    "cambios": [
                        {
                            "seccion": "perfil",
                            "texto_original": "[NOMBRE] desarrolla software en Python.",
                            "texto_propuesto": "Desarrollador de software en Python.",
                            "fuente": "Perfil",
                            "motivo": "Simplifica redacción.",
                        }
                    ]
                }
            ]
        )
        entrada = ReescrituraInput(
            texto_enmascarado=texto,
            cv_analizado=cv_analizado,
            oferta_analizada=self.oferta,
        )
        resultado = SectionRewriter(llm).rewrite(entrada)
        self.assertEqual(resultado.cambios, [])
        self.assertEqual(len(resultado.advertencias), 1)


class TestVerificadorT13(unittest.TestCase):
    def setUp(self):
        self.texto_cv = "[NOMBRE]\nExperiencia\nDesarrollo en Python.\nHabilidades\nSQL básico."
        self.cv_analizado = CVAnalizado(
            evidencias_verificables=["Desarrollo en Python.", "SQL básico."]
        )

    def test_nivel_0_y_1_segun_rigor(self):
        cambio = CambioPropuesto(
            seccion="Experiencia",
            texto_original="Desarrollo en Python.",
            texto_propuesto="Desarrollo de software con Python.",
            fuente="Experiencia",
            motivo="Claridad",
        )
        llm_moderado = FakeLLM(
            [
                {
                    "nivel_fidelidad": 1,
                    "es_fiel": True,
                    "razon": "Reformulación equivalente respaldada por Experiencia.",
                    "afirmaciones_no_respaldadas": [],
                }
            ]
        )
        res_mod = ChangeVerifier(llm_moderado).verify_change(
            cambio,
            texto_enmascarado=self.texto_cv,
            cv_analizado=self.cv_analizado,
            rigor="moderado",
        )
        self.assertEqual(res_mod.estado, "propuesto")
        self.assertEqual(res_mod.nivel_fidelidad, 1)
        self.assertEqual(res_mod.reintentos, 0)

        # En modo estricto, nivel 1 dispara reintento buscando nivel 0.
        llm_estricto = FakeLLM(
            [
                {
                    "nivel_fidelidad": 1,
                    "es_fiel": True,
                    "razon": "Añade 'software' no literal.",
                    "afirmaciones_no_respaldadas": ["software"],
                    "sugerencia_correccion": "Usar redacción literal.",
                },
                {
                    "texto_propuesto": "Desarrollo en lenguaje Python.",
                    "fuente": "Experiencia",
                    "motivo": "Ajuste literal",
                },
                {
                    "nivel_fidelidad": 0,
                    "es_fiel": True,
                    "razon": "Fiel literal.",
                    "afirmaciones_no_respaldadas": [],
                },
            ]
        )
        res_est = ChangeVerifier(llm_estricto).verify_change(
            cambio,
            texto_enmascarado=self.texto_cv,
            cv_analizado=self.cv_analizado,
            rigor="estricto",
        )
        self.assertEqual(res_est.estado, "propuesto")
        self.assertEqual(res_est.nivel_fidelidad, 0)
        self.assertEqual(res_est.reintentos, 1)

    def test_nivel_3_reintenta_dos_veces_y_bloquea(self):
        cambio = CambioPropuesto(
            seccion="Habilidades",
            texto_original="SQL básico.",
            texto_propuesto="Arquitecto experto en SQL y Kubernetes con 10 años.",
            fuente="Habilidades",
        )
        llm = FakeLLM(
            [
                {
                    "nivel_fidelidad": 3,
                    "es_fiel": False,
                    "razon": "Inventa Kubernetes y 10 años.",
                    "afirmaciones_no_respaldadas": ["Kubernetes", "10 años"],
                    "sugerencia_correccion": "Limitarse a SQL básico.",
                },
                {
                    "texto_propuesto": "Experiencia avanzada en SQL.",
                    "fuente": "Habilidades",
                    "motivo": "Intento 1",
                },
                {
                    "nivel_fidelidad": 2,
                    "es_fiel": False,
                    "razon": "Exagera 'básico' a 'avanzada'.",
                    "afirmaciones_no_respaldadas": ["avanzada"],
                    "sugerencia_correccion": "Conservar nivel básico.",
                },
                {
                    "texto_propuesto": "Conocimiento intermedio en SQL.",
                    "fuente": "Habilidades",
                    "motivo": "Intento 2",
                },
                {
                    "nivel_fidelidad": 2,
                    "es_fiel": False,
                    "razon": "Sigue exagerando nivel básico.",
                    "afirmaciones_no_respaldadas": ["intermedio"],
                },
            ]
        )

        verificados = ChangeVerifier(llm).verify_all(
            VerificacionInput(
                texto_enmascarado=self.texto_cv,
                cv_analizado=self.cv_analizado,
                cambios=[cambio],
                rigor="moderado",
            )
        )
        self.assertEqual(verificados.total_propuestos, 0)
        self.assertEqual(verificados.total_bloqueados, 1)
        self.assertEqual(verificados.total_reintentos, 2)
        self.assertEqual(verificados.cambios[0].estado, "bloqueado")
        self.assertEqual(verificados.cambios[0].reintentos, 2)

    def test_fragmento_inexistente_bloquea_sin_llamar_llm(self):
        llm = FakeLLM([])
        cambio = CambioPropuesto(
            seccion="Experiencia",
            texto_original="No existe en el CV.",
            texto_propuesto="Algo",
            fuente="Experiencia",
        )
        res = ChangeVerifier(llm).verify_change(
            cambio,
            texto_enmascarado=self.texto_cv,
            cv_analizado=self.cv_analizado,
        )
        self.assertEqual(res.estado, "bloqueado")
        self.assertEqual(res.reintentos, 0)
        self.assertEqual(len(llm.calls), 0)


if __name__ == "__main__":
    unittest.main()
