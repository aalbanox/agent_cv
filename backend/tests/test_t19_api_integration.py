import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agente_cv.api.routes import (
    reservar_cuota_legada,
    InMemoryRateLimiter,
    get_pipeline,
    verify_access_and_rate_limit,
)
from agente_cv.core.auth import get_current_user
from main import app


class _FakePipeline:
    async def run(self, **_):
        return SimpleNamespace(model_dump=lambda: {"puesto_detectado": "Prueba"})


class TestT19ProductionAPI(unittest.TestCase):
    def setUp(self):
        self.original_overrides = app.dependency_overrides.copy()

    def tearDown(self):
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.original_overrides)

    def test_preflight_cors_permite_origen_local_y_headers_del_api(self):
        origin = "http://127.0.0.1:5173"

        with TestClient(app) as client:
            response = client.options(
                "/api/adaptar",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": (
                        "authorization,content-type,x-api-access-token"
                    ),
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], origin)
        self.assertIn("POST", response.headers["access-control-allow-methods"])
        allowed_headers = {
            header.strip().lower()
            for header in response.headers["access-control-allow-headers"].split(",")
        }
        self.assertTrue(
            {"authorization", "content-type", "x-api-access-token"}.issubset(
                allowed_headers
            )
        )

    def test_token_de_acceso_y_rate_limit_en_ruta_protegida(self):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id="usuario-prueba"
        )
        app.dependency_overrides[reservar_cuota_legada] = lambda: _CuotaFalsa
        app.dependency_overrides[get_pipeline] = _FakePipeline
        payload = {"cv_texto": "Experiencia", "oferta_texto": "Desarrollador"}

        with (
            patch.dict(os.environ, {"API_ACCESS_TOKEN": "token-de-prueba"}),
            patch(
                "agente_cv.api.routes.rate_limiter",
                InMemoryRateLimiter(max_requests=2, window_seconds=60),
            ),
            TestClient(app) as client,
        ):
            missing = client.post("/api/adaptar", json=payload)
            invalid = client.post(
                "/api/adaptar",
                json=payload,
                headers={"X-API-Access-Token": "incorrecto"},
            )
            accepted = client.post(
                "/api/adaptar",
                json=payload,
                headers={"X-API-Access-Token": "token-de-prueba"},
            )
            accepted_again = client.post(
                "/api/adaptar",
                json=payload,
                headers={"X-API-Access-Token": "token-de-prueba"},
            )
            limited = client.post(
                "/api/adaptar",
                json=payload,
                headers={"X-API-Access-Token": "token-de-prueba"},
            )

        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 403)
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted_again.status_code, 200)
        self.assertEqual(limited.status_code, 429)
        self.assertIn('"status": "completado"', accepted.text)

    def test_endpoint_rechaza_texto_vacio_antes_de_iniciar_el_pipeline(self):
        app.dependency_overrides[verify_access_and_rate_limit] = lambda: None
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id="usuario-prueba"
        )

        with TestClient(app) as client:
            response = client.post(
                "/api/adaptar",
                json={"cv_texto": "   ", "oferta_texto": "Desarrollador"},
            )

        self.assertEqual(response.status_code, 422)
        self.assertTrue(
            any(error["loc"][-1] == "cv_texto" for error in response.json()["detail"])
        )


class _CuotaFalsa:
    def cerrar(self, *_):
        pass
