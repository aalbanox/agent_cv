from datetime import datetime, timedelta, timezone

from agente_cv.api.routes import get_ahora
from agente_cv.db.models import Ejecucion

from test_auth_t05 import client, obtener_token  # noqa: F401


def test_uso_diario_requiere_sesion(client):
    assert client.get("/api/v1/uso-diario").status_code == 401


def test_uso_diario_refleja_reservas_cupo_y_renovacion(client, monkeypatch):
    ahora = datetime(2026, 12, 4, 4, 59, 59, tzinfo=timezone.utc)
    monkeypatch.setenv("LIMITE_DIARIO_UTC_OFFSET", "-5")
    monkeypatch.setitem(client.app.dependency_overrides, get_ahora, lambda: ahora)
    headers = obtener_token(client, "uso@example.test")
    otros_headers = obtener_token(client, "otro-uso@example.test")
    usuario_id = client.get("/api/v1/auth/me", headers=headers).json()["id"]
    otro_id = client.get("/api/v1/auth/me", headers=otros_headers).json()["id"]

    factory = client.app.state.t05_session_factory
    with factory.begin() as session:
        session.add_all([
            Ejecucion(usuario_id=usuario_id, fecha=ahora, tipo="adaptacion", estado="completada"),
            Ejecucion(usuario_id=usuario_id, fecha=ahora, tipo="adaptacion", estado="en_curso"),
            Ejecucion(usuario_id=usuario_id, fecha=ahora, tipo="adaptacion", estado="fallida", llamadas=1),
            Ejecucion(usuario_id=usuario_id, fecha=ahora, tipo="adaptacion", estado="fallida"),
            Ejecucion(usuario_id=usuario_id, fecha=ahora, tipo="carta", estado="completada"),
            Ejecucion(usuario_id=usuario_id, fecha=ahora - timedelta(days=1), tipo="adaptacion"),
            Ejecucion(usuario_id=otro_id, fecha=ahora, tipo="adaptacion", estado="completada"),
        ])

    respuesta = client.get("/api/v1/uso-diario", headers=headers)
    assert respuesta.status_code == 200
    assert respuesta.headers["cache-control"] == "private, no-store"
    uso = respuesta.json()
    assert uso["usadas"] == 3
    assert uso["limite"] == 10
    assert datetime.fromisoformat(uso["ahora"]) == ahora
    assert datetime.fromisoformat(uso["renueva"]) == ahora + timedelta(seconds=1)
    assert client.get("/api/v1/uso-diario", headers=otros_headers).json()["usadas"] == 1

    ahora += timedelta(seconds=1)
    renovado = client.get("/api/v1/uso-diario", headers=headers).json()
    assert renovado["usadas"] == 0
    assert datetime.fromisoformat(renovado["renueva"]) == ahora + timedelta(days=1)
