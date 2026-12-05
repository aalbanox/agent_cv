"""Aísla la suite de la configuración local.

``main`` carga ``backend/.env``; ``load_dotenv`` no reemplaza variables ya
definidas, así que fijarlas aquí impide usar claves reales o la base local.
"""
import os
import tempfile
from pathlib import Path

_DIRECTORIO = Path(tempfile.mkdtemp(prefix="agentecv-tests-"))

os.environ["GEMINI_API_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""
os.environ["API_ACCESS_TOKEN"] = ""
os.environ["DATABASE_URL"] = "sqlite:///" + str(_DIRECTORIO / "aislada.db")


import pytest


@pytest.fixture(autouse=True)
def limites_por_minuto_limpios():
    """Los limitadores viven en memoria: cada prueba empieza sin solicitudes previas."""
    from agente_cv.api import auth, routes

    for limitador in (routes.rate_limiter, routes.read_rate_limiter, *auth.LIMITADORES):
        limitador._hits.clear()
    yield
