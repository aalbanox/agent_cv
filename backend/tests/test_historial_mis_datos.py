"""Contratos que usa el recorrido de historial y Mis datos."""

from agente_cv.db.models import EjemploBiblioteca

from test_auth_t05 import client, obtener_token  # noqa: F401
from test_historial_carta_entrevista import api_setup, decidir, entorno  # noqa: F401


def test_eliminar_cv_actualiza_historial_y_quita_sus_versiones(entorno):
    cliente, _, current, owner, other, _, _, adaptacion, cambio = entorno
    decidir(cliente, adaptacion, cambio, "rechazado")
    decidir(cliente, adaptacion, cambio, "aprobado")

    historial = cliente.get("/api/v1/adaptaciones").json()["adaptaciones"]
    cv_id = historial[0]["cv"]["id"]
    ruta_cv = f"/api/v1/cvs/{cv_id}"
    versiones_url = f"/api/v1/adaptaciones/{adaptacion}/versiones"
    versiones = cliente.get(versiones_url).json()["versiones"]
    par = {"a": versiones[0]["id"], "b": versiones[1]["id"]}

    current[0] = other
    assert cliente.delete(ruta_cv).status_code == 404

    current[0] = owner
    assert cliente.get(ruta_cv).json()["nombre_archivo"] == "cv.docx"
    assert cliente.get("/api/v1/adaptaciones/comparar", params=par).status_code == 200
    assert cliente.delete(ruta_cv).status_code == 204
    assert cliente.get("/api/v1/cvs").json() == []
    assert cliente.get("/api/v1/adaptaciones").json()["adaptaciones"] == []
    assert cliente.get(versiones_url).status_code == 404
    assert cliente.get("/api/v1/adaptaciones/comparar", params=par).status_code == 404


def test_eliminar_cuenta_conserva_ejemplo_anonimizado(client):
    headers = obtener_token(client, "biblioteca@example.test")
    assert client.get("/api/v1/auth/me", headers=headers).json()["email"] == "biblioteca@example.test"
    factory = client.app.state.t05_session_factory
    with factory.begin() as session:
        ejemplo = EjemploBiblioteca(carrera="Ingeniería", texto_anonimizado="Documentación técnica.")
        session.add(ejemplo)
        session.flush()
        ejemplo_id = ejemplo.id

    assert client.delete("/api/v1/auth/cuenta", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    with factory() as session:
        assert session.get(EjemploBiblioteca, ejemplo_id) is not None
