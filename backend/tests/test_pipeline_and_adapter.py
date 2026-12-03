import asyncio
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agente_cv.adapters.llm_adapter import LLMAdapter
from agente_cv.api.routes import (
    get_llm,
    get_pipeline,
    router,
    verify_access_and_rate_limit,
)
from agente_cv.ports.llm import InvalidLLMResponse, LLMPort
from agente_cv.services.orchestrator import OrchestratorService
from agente_cv.services.pipeline import AdaptationPipelineService
from agente_cv.services._llm_helpers import StructuredOutputError, invoke_structured
from agente_cv.core.auth import get_current_user

class _DemoSchema(BaseModel):
    titulo: str
    puntaje: int


class _FakeGeminiClient:
    def __init__(self, handler):
        self.calls = []
        self.models = SimpleNamespace(generate_content=self._generate_content)
        self._handler = handler

    def _generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=self._handler(kwargs))


class _FakeGroqClient:
    def __init__(self, handler):
        self.calls = []
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )
        self._handler = handler

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        content = self._handler(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class _StubLLMPort(LLMPort):
    def __init__(self, fn):
        self._fn = fn

    def generar(self, prompt, esquema, system_instruction=None):
        return self._fn(prompt, esquema, system_instruction)


class TestLLMAdapter(unittest.TestCase):
    def test_usa_gemini_como_principal_y_valida_esquema(self):
        intentos = []
        gemini = _FakeGeminiClient(
            lambda _: json.dumps({"titulo": "Backend", "puntaje": 90})
        )
        groq = _FakeGroqClient(
            lambda _: json.dumps({"titulo": "Fallback", "puntaje": 50})
        )
        adapter = LLMAdapter(
            gemini_api_key="fake",
            groq_api_key="fake",
            client_gemini=gemini,
            client_groq=groq,
            on_provider_attempt=intentos.append,
        )

        res = adapter.generar("Analiza", _DemoSchema, system_instruction="Sistema")
        self.assertEqual(res, {"titulo": "Backend", "puntaje": 90})
        self.assertEqual(len(gemini.calls), 1)
        self.assertEqual(len(groq.calls), 0)
        self.assertEqual(len(intentos), 1)
        self.assertEqual(intentos[0].provider, "gemini")
        self.assertEqual(intentos[0].outcome, "success")
        self.assertEqual(intentos[0].schema_name, "_DemoSchema")

    def test_respaldo_groq_cuando_gemini_falla_o_devuelve_esquema_invalido(self):
        intentos = []
        gemini = _FakeGeminiClient(lambda _: json.dumps({"titulo": "Incompleto"}))
        groq = _FakeGroqClient(
            lambda _: json.dumps({"titulo": "GroqOK", "puntaje": 88})
        )
        adapter = LLMAdapter(
            gemini_api_key="fake",
            groq_api_key="fake",
            client_gemini=gemini,
            client_groq=groq,
            on_provider_attempt=intentos.append,
        )

        res = adapter.generar("Analiza", _DemoSchema)
        self.assertEqual(res, {"titulo": "GroqOK", "puntaje": 88})
        self.assertEqual(len(gemini.calls), 1)
        self.assertEqual(len(groq.calls), 1)
        self.assertEqual(
            [(intento.provider, intento.outcome) for intento in intentos],
            [("gemini", "invalid_response"), ("groq", "success")],
        )
        self.assertEqual(intentos[0].call_id, intentos[1].call_id)
        self.assertEqual([intento.attempt for intento in intentos], [1, 2])

    def test_log_de_error_incluye_estado_http_sin_mensaje_crudo(self):
        class ErrorProveedor(Exception):
            code = 400
            status = "INVALID_ARGUMENT"

        def fallar(_):
            raise ErrorProveedor("texto sensible de la respuesta")

        intentos = []
        adapter = LLMAdapter(
            gemini_api_key="fake",
            groq_api_key="fake",
            client_gemini=_FakeGeminiClient(fallar),
            client_groq=_FakeGroqClient(
                lambda _: json.dumps({"titulo": "GroqOK", "puntaje": 88})
            ),
            on_provider_attempt=intentos.append,
        )

        with self.assertLogs("agente_cv.adapters.llm_adapter", level="WARNING") as logs:
            adapter.generar("Analiza", _DemoSchema)

        registro = "\n".join(logs.output)
        self.assertIn("HTTP 400", registro)
        self.assertIn("estado INVALID_ARGUMENT", registro)
        self.assertNotIn("texto sensible", registro)
        self.assertEqual(
            [(intento.provider, intento.outcome) for intento in intentos],
            [("gemini", "error"), ("groq", "success")],
        )

    def test_error_sin_claves_ni_clientes(self):
        adapter = LLMAdapter(gemini_api_key="", groq_api_key="")
        with self.assertRaises(ValueError):
            adapter.generar("Hola", _DemoSchema)

    def test_error_cuando_ambos_proveedores_fallan(self):
        gemini = _FakeGeminiClient(lambda _: "{json invalido")
        groq = _FakeGroqClient(lambda _: "{json invalido")
        adapter = LLMAdapter(
            gemini_api_key="fake",
            groq_api_key="fake",
            client_gemini=gemini,
            client_groq=groq,
        )
        with self.assertRaises(RuntimeError):
            adapter.generar("Hola", _DemoSchema)


class TestStructuredOutput(unittest.TestCase):
    def test_reintenta_respuesta_invalida_y_valida_la_siguiente(self):
        respuestas = iter(
            [
                {"titulo": "Incompleto"},
                {"titulo": "Backend", "puntaje": 90},
            ]
        )
        prompts = []

        def responder(prompt, esquema, _):
            prompts.append(prompt)
            return next(respuestas)

        resultado = invoke_structured(
            _StubLLMPort(responder),
            prompt="Analiza la oferta",
            esquema=_DemoSchema,
            system_instruction="Devuelve JSON.",
        )

        self.assertEqual(resultado, _DemoSchema(titulo="Backend", puntaje=90))
        self.assertEqual(len(prompts), 2)
        self.assertIn("La respuesta anterior no cumplió", prompts[1])

    def test_reintenta_error_de_respuesta_emitido_por_adaptador_llm(self):
        attempts = 0

        def responder(*_):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise InvalidLLMResponse("JSON inválido")
            return {"titulo": "Backend", "puntaje": 90}

        resultado = invoke_structured(
            _StubLLMPort(responder),
            prompt="Analiza la oferta",
            esquema=_DemoSchema,
            system_instruction="Devuelve JSON.",
        )

        self.assertEqual(resultado.puntaje, 90)
        self.assertEqual(attempts, 2)

    def test_falla_con_error_claro_tras_dos_respuestas_invalidas(self):
        llm = _StubLLMPort(lambda *_: {"titulo": "Incompleto"})

        with self.assertRaisesRegex(StructuredOutputError, "tras 2 intentos"):
            invoke_structured(
                llm,
                prompt="Analiza la oferta",
                esquema=_DemoSchema,
                system_instruction="Devuelve JSON.",
            )


class TestOrchestratorService(unittest.TestCase):
    def test_reintentos_paralelismo_y_timeout_con_llm_port(self):
        attempts = {"flaky": 0}

        def handler(prompt, esquema, _):
            if prompt == "lento":
                time.sleep(0.15)
                return {"titulo": "Tarde", "puntaje": 1}
            if prompt == "inestable":
                attempts["flaky"] += 1
                if attempts["flaky"] == 1:
                    raise RuntimeError("Fallo transitorio")
                return {"titulo": "Recuperado", "puntaje": 95}
            return {"titulo": "Ok", "puntaje": 80}

        orchestrator = OrchestratorService(
            _StubLLMPort(handler),
            max_reintentos=2,
            timeout_segundos=0.05,
        )
        resultados = asyncio.run(
            orchestrator.procesar_en_paralelo(
                [
                    {"prompt": "rapido", "esquema": _DemoSchema},
                    {"prompt": "inestable", "esquema": _DemoSchema},
                    {"prompt": "lento", "esquema": _DemoSchema},
                ]
            )
        )

        self.assertEqual(resultados[0], {"titulo": "Ok", "puntaje": 80})
        self.assertEqual(resultados[1], {"titulo": "Recuperado", "puntaje": 95})
        self.assertIn("error", resultados[2])


class TestAdaptationPipeline(unittest.TestCase):
    def test_pipeline_completo_con_progreso_y_verificacion(self):
        respuestas = iter(
            [
                # Analizador de oferta / CV (paralelo; ambos validan con su esquema)
            ]
        )
        del respuestas

        def handler(prompt, esquema, _):
            name = esquema.__name__
            if name == "OfertaAnalizada":
                return {
                    "puesto": "Desarrollador Python",
                    "empresa": "Acme",
                    "idioma_oferta": "es",
                    "requisitos": [
                        {"tipo": "obligatorio", "termino": "Python", "categoria": "lenguaje"}
                    ],
                    "palabras_clave_ats": ["Python", "APIs"],
                    "responsabilidades_clave": ["Mantener APIs"],
                }
            if name == "CVAnalizado":
                return {
                    "perfil_resumido": "Desarrollador con experiencia en Python.",
                    "secciones": [
                        {
                            "nombre": "experiencia",
                            "titulo_original": "Experiencia",
                            "contenido": "Apoyo en APIs con Python.",
                            "elementos": ["Apoyo en APIs con Python."],
                        }
                    ],
                    "habilidades_detectadas": ["Python"],
                    "experiencias_clave": ["Apoyo en APIs con Python."],
                    "idiomas_detectados": ["Español"],
                    "evidencias_verificables": ["Apoyo en APIs con Python."],
                }
            if name == "ReescrituraSeccionOutput":
                return {
                    "cambios": [
                        {
                            "seccion": "experiencia",
                            "texto_original": "Apoyo en APIs con Python.",
                            "texto_propuesto": "Desarrollo y soporte de APIs con Python.",
                            "fuente": "Sección Experiencia del CV",
                            "motivo": "Alinea términos ATS.",
                        }
                    ]
                }
            if name == "EvaluacionFidelidadLLM":
                return {
                    "nivel_fidelidad": 1,
                    "es_fiel": True,
                    "razon": "Reformulación fiel a la sección Experiencia.",
                    "afirmaciones_no_respaldadas": [],
                }
            raise AssertionError(f"Esquema inesperado: {name}")

        eventos = []

        async def on_progress(stage, message):
            eventos.append((stage, message))

        pipeline = AdaptationPipelineService(_StubLLMPort(handler))
        resultado = asyncio.run(
            pipeline.run(
                cv_texto="[NOMBRE]\nExperiencia\nApoyo en APIs con Python.",
                oferta_texto="Buscamos Desarrollador Python para mantener APIs.",
                on_progress=on_progress,
            )
        )

        self.assertEqual([e[0] for e in eventos], ["analizando", "reescribiendo", "verificando"])
        self.assertEqual(resultado.puesto_detectado, "Desarrollador Python")
        self.assertEqual(resultado.puntaje_inicial, 100)
        self.assertEqual(
            resultado.comparacion_inicial.requisitos_evaluados[0].termino,
            "Python",
        )
        self.assertEqual(resultado.total_propuestos, 1)
        self.assertEqual(resultado.total_bloqueados, 0)
        self.assertEqual(resultado.cambios[0].estado, "propuesto")

    def test_pipeline_no_envia_datos_personales_originales_al_llm(self):

        datos = [
            "Juan Perez",
            "juan@gmail.com",
            "12345678",
            "987654321",
        ]

        cv = (
            "Nombre: Juan Perez\n"
            "Correo: juan@gmail.com\n"
            "DNI: 12345678\n"
            "Telefono: 987654321\n"
            "Experiencia\n"
            "Apoyo en APIs con Python."
        )

        prompts = []

        def handler(prompt, esquema, _):
            prompts.append(prompt)

            for dato in datos:
                self.assertNotIn(dato, prompt)

            nombre = esquema.__name__

            if nombre == "OfertaAnalizada":
                return {"puesto": "Desarrollador Python", "empresa": "Acme"}

            if nombre == "CVAnalizado":
                return {
                    "secciones": [
                        {
                            "nombre": "experiencia",
                            "contenido": "Apoyo en APIs con Python.",
                            "elementos": ["Apoyo en APIs con Python."],
                        }
                    ],
                    "evidencias_verificables": [
                     "[PERSONA_1]",
                    "[EMAIL_1]",
                    "[DNI_1]",
                    "[TELEFONO_1]",
                    "Apoyo en APIs con Python.",
                ],
                }
            if nombre == "ReescrituraSeccionOutput":
                return {"cambios": []}

            if nombre == "EvaluacionFidelidadLLM":
                return {
                "nivel_fidelidad": 0,
                "es_fiel": True,
                "razon": "Sin cambios.",
                "afirmaciones_no_respaldadas": [],
    }

            raise AssertionError(f"Esquema inesperado: {nombre}")

        pipeline = AdaptationPipelineService(_StubLLMPort(handler))

        asyncio.run(
            pipeline.run(
                cv_texto=cv,
                oferta_texto="Buscamos desarrollador Python.",
            )
        )

        texto = "\n".join(prompts)

        self.assertIn("[PERSONA_1]", texto)
        self.assertIn("[EMAIL_1]", texto)
        self.assertIn("[DNI_1]", texto)
        self.assertIn("[TELEFONO_1]", texto)

    def test_pipeline_sync_devuelve_contrato_unificado(self):
        def handler(prompt, esquema, _):
            name = esquema.__name__
            if name == "OfertaAnalizada":
                return {"puesto": "Data Analyst", "empresa": "DataCo"}
            if name == "CVAnalizado":
                return {
                    "secciones": [{"nombre": "experiencia", "contenido": "Reportes en SQL."}],
                    "evidencias_verificables": ["Reportes en SQL."],
                }
            if name == "ReescrituraSeccionOutput":
                return {
                    "cambios": [
                        {
                            "seccion": "experiencia",
                            "texto_original": "Reportes en SQL.",
                            "texto_propuesto": "Elaboración de reportes con SQL.",
                            "fuente": "Experiencia",
                        }
                    ]
                }
            if name == "EvaluacionFidelidadLLM":
                return {"nivel_fidelidad": 0, "es_fiel": True, "razon": "Fiel literal."}
            raise AssertionError(f"Esquema inesperado: {name}")

        resultado = AdaptationPipelineService(_StubLLMPort(handler)).run_sync(
            cv_texto="[NOMBRE]\nExperiencia\nReportes en SQL.",
            oferta_texto="Analista SQL",
        )
        self.assertEqual(resultado.puesto_detectado, "Data Analyst")
        self.assertEqual(resultado.cambios[0].id, "cambio-1")
        self.assertEqual(resultado.cambios[0].estado, "propuesto")


class TestAdaptationSSEEndpoint(unittest.TestCase):
    def _crear_app_con_llm(self, llm):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_llm] = lambda: llm
        app.dependency_overrides[verify_access_and_rate_limit] = lambda: None
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id="usuario-prueba"
        )
        return app

    def test_endpoint_emite_progreso_y_resultado_del_pipeline(self):
        test_case = self

        class FakePipeline:
            async def run(self, *, cv_texto, oferta_texto, on_progress, **_):
                test_case.assertEqual(cv_texto, "[NOMBRE]\nExperiencia con Python.")
                test_case.assertEqual(oferta_texto, "Desarrollador Python")
                await on_progress("analizando", "Analizando documentos.")
                return SimpleNamespace(
                    model_dump=lambda: {
                        "puesto_detectado": "Desarrollador Python",
                        "cambios": [],
                    }
                )

        app = FastAPI()
        app.include_router(router)

        app.dependency_overrides[get_pipeline] = FakePipeline
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id="usuario-prueba"
        )

        client = TestClient(app)

        response = client.post(
            "/api/adaptar",
            json={
                "cv_texto": "[NOMBRE]\nExperiencia con Python.",
                "oferta_texto": "Desarrollador Python",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "text/event-stream; charset=utf-8")
        self.assertIn('"status": "analizando"', response.text)
        self.assertIn('"status": "completado"', response.text)
        self.assertIn('"puesto_detectado": "Desarrollador Python"', response.text)

    def test_api_sse_integra_pipeline_completo_con_llm_simulado(self):
        def responder(_, esquema, __):
            if esquema.__name__ == "OfertaAnalizada":
                return {"puesto": "Desarrollador Python", "empresa": "Acme"}
            if esquema.__name__ == "CVAnalizado":
                return {
                    "secciones": [
                        {
                            "nombre": "experiencia",
                            "titulo_original": "Experiencia",
                            "contenido": "Apoyo en APIs con Python.",
                            "elementos": ["Apoyo en APIs con Python."],
                        }
                    ],
                    "evidencias_verificables": ["Apoyo en APIs con Python."],
                }
            if esquema.__name__ == "ReescrituraSeccionOutput":
                return {
                    "cambios": [
                        {
                            "seccion": "experiencia",
                            "texto_original": "Apoyo en APIs con Python.",
                            "texto_propuesto": "Desarrollo y soporte de APIs con Python.",
                            "fuente": "Sección Experiencia del CV",
                            "motivo": "Aclara la experiencia descrita.",
                        }
                    ]
                }
            if esquema.__name__ == "EvaluacionFidelidadLLM":
                return {
                    "nivel_fidelidad": 1,
                    "es_fiel": True,
                    "razon": "La propuesta conserva la experiencia original.",
                    "afirmaciones_no_respaldadas": [],
                }
            raise AssertionError(f"Esquema inesperado: {esquema.__name__}")

        llm = _StubLLMPort(responder)
        with TestClient(self._crear_app_con_llm(llm)) as client:
            response = client.post(
                "/api/adaptar",
                json={
                    "cv_texto": "Experiencia\nApoyo en APIs con Python.",
                    "oferta_texto": "Desarrollador Python",
                },
            )

        eventos = [
            json.loads(line[len("data: ") :])
            for bloque in response.text.strip().split("\n\n")
            for line in bloque.splitlines()
            if line.startswith("data: ")
        ]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [evento["status"] for evento in eventos],
            ["iniciando", "analizando", "reescribiendo", "verificando", "completado"],
        )
        resultado = eventos[-1]["resultado"]
        self.assertEqual(resultado["puesto_detectado"], "Desarrollador Python")
        self.assertEqual(resultado["total_propuestos"], 1)
        self.assertEqual(resultado["cambios"][0]["estado"], "propuesto")
        self.assertEqual(
            resultado["cambios"][0]["texto_propuesto"],
            "Desarrollo y soporte de APIs con Python.",
        )

    def test_api_sse_emite_error_si_falla_el_llm(self):
        def fallar(prompt, esquema, _):
            raise RuntimeError(f"Fallo simulado en {esquema.__name__}")

        llm = _StubLLMPort(fallar)
        with TestClient(self._crear_app_con_llm(llm)) as client:
            response = client.post(
                "/api/adaptar",
                json={
                    "cv_texto": "Experiencia con Python.",
                    "oferta_texto": "Desarrollador Python",
                },
            )

        eventos = [
            json.loads(line[len("data: ") :])
            for bloque in response.text.strip().split("\n\n")
            for line in bloque.splitlines()
            if line.startswith("data: ")
        ]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(eventos[-1]["status"], "error")
        self.assertEqual(
            eventos[-1]["message"],
            "No se pudo completar la adaptación del CV.",
        )
        self.assertNotIn("completado", [evento["status"] for evento in eventos])


if __name__ == "__main__":
    unittest.main()
