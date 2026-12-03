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
