"""Historial (RF24, RF26), carta (RF32), entrevista (RF31, RN19) y rotación de clave."""
import json

import pytest
from cryptography.fernet import Fernet

from agente_cv.adapters.masker import RegexMasker
from agente_cv.api import master_cv_routes, routes
from agente_cv.db import models as m
from agente_cv.ports.llm import LLMPort, ProveedoresNoDisponibles
from agente_cv.services import ejecuciones
from main import app
from rotar_clave import RotacionImposible, rotar

from test_adaptations_t14 import api_setup, final_sse_event, start_adaptation  # noqa: F401

CITA = "Desarrollé servicios Python"


class LLMDoble(LLMPort):
    """Genera contenido bueno y malo; el verificador rechaza lo que diga «Kubernetes»."""

    def __init__(self):
        self.prompts: list[str] = []
        self.todo_inventado = False

    def generar(self, prompt, esquema, system_instruction=None):
        self.prompts.append(prompt)
        datos = json.loads(prompt[prompt.index("{"):])
        if esquema.__name__ == "CartaGenerada":
            if self.todo_inventado:
                return {"parrafos": [{"texto": "Administro Kubernetes.", "citas": [CITA]}]}
            return {
                "parrafos": [
                    {"texto": "He desarrollado servicios en Python.", "citas": [CITA]},
                    {"texto": "Además administro Kubernetes.", "citas": [CITA]},
                    {"texto": "Lideré un equipo.", "citas": ["Lideré un equipo de diez"]},
                    {"texto": "Escríbanme a [EMAIL_99].", "citas": [CITA]},
                ]
            }
        if esquema.__name__ == "EntrevistaGenerada":
            return {
                "preguntas": [
                    {"texto": "¿Tienes experiencia en la nube?", "brecha": "Experiencia cloud"},
                    {"texto": "¿Qué servicios construiste?", "cita": CITA},
                    {"texto": "¿Cómo usaste Kubernetes?", "brecha": "Experiencia cloud"},
                    {"texto": "¿Pregunta sin apoyo?", "brecha": "Brecha inexistente"},
                ]
            }
        if esquema.__name__ == "RetroalimentacionGenerada":
            primero, *resto = datos["respuestas"]
            comentarios = [
                {"pregunta_id": primero["pregunta_id"], "fortaleza": "Es concreta.", "mejora": "Da un ejemplo."}
            ]
            comentarios += [
                {"pregunta_id": r["pregunta_id"], "fortaleza": "Sabes Kubernetes.", "mejora": "Dilo."}
                for r in resto
            ]
            return {"comentarios": comentarios}
        inventado = "Kubernetes" in datos["texto_propuesto"]
        return {
            "nivel_fidelidad": 3 if inventado else 1,
            "es_fiel": not inventado,
            "razon": "evaluado",
            "afirmaciones_no_respaldadas": ["Kubernetes"] if inventado else [],
        }


@pytest.fixture
def entorno(api_setup):
    client, factory, current, owner, other, key = api_setup
    llm = LLMDoble()
    app.dependency_overrides[routes.get_llm] = lambda: llm
    done = final_sse_event(start_adaptation(client))
    adaptacion = done["adaptacion_id"]
    cambio = done["resultado"]["cambios"][0]["id"]
    return client, factory, current, owner, other, key, llm, adaptacion, cambio


def decidir(client, adaptacion, cambio, estado="aprobado"):
    respuesta = client.patch(
        f"/api/v1/adaptaciones/{adaptacion}/cambios/{cambio}", json={"estado": estado}
    )
    assert respuesta.status_code == 200


def test_historial_versiones_y_comparacion(entorno):
    client, _, current, owner, other, _, _, adaptacion, cambio = entorno
    decidir(client, adaptacion, cambio, "rechazado")
    decidir(client, adaptacion, cambio, "aprobado")

    listado = client.get("/api/v1/adaptaciones").json()["adaptaciones"]
    assert [a["adaptacion_id"] for a in listado] == [adaptacion]
    assert listado[0]["total_versiones"] == 2
    oferta = listado[0]["oferta"]["id"]
    assert client.get("/api/v1/adaptaciones", params={"oferta_id": oferta}).status_code == 200

    versiones = client.get(f"/api/v1/adaptaciones/{adaptacion}/versiones").json()["versiones"]
    assert [v["numero"] for v in versiones] == [1, 2]
    par = {"a": versiones[0]["id"], "b": versiones[1]["id"]}
    comparacion = client.get("/api/v1/adaptaciones/comparar", params=par)
    assert comparacion.status_code == 200
    cuerpo = comparacion.json()
    assert cuerpo["misma_oferta"] is True
    assert cuerpo["diferencias"][0]["despues"] == ["Desarrollé servicios Python escalables"]
    assert "persona@example.test" in cuerpo["b"]["contenido"]
    assert cuerpo["requisitos"][0]["termino"] == "Python"
    assert '"puntaje": 0' not in comparacion.text and cuerpo["puntaje"]["visible"] is False

    current[0] = other
    assert client.get("/api/v1/adaptaciones").json()["adaptaciones"] == []
    assert client.get("/api/v1/adaptaciones", params={"oferta_id": oferta}).status_code == 404
    assert client.get(f"/api/v1/adaptaciones/{adaptacion}/versiones").status_code == 404
    assert client.get("/api/v1/adaptaciones/comparar", params=par).status_code == 404


def test_carta_exige_decisiones_y_descarta_lo_no_respaldado(entorno):
    client, factory, current, owner, other, key, llm, adaptacion, cambio = entorno
    url = f"/api/v1/adaptaciones/{adaptacion}/carta"
    assert client.post(url).status_code == 409
    assert client.get(url).json()["error"]["codigo"] == "SIN_CARTA"
    decidir(client, adaptacion, cambio)

    carta = client.post(url).json()
    assert "He desarrollado servicios en Python." in carta["texto"]
    assert "Kubernetes" not in carta["texto"] and "Lideré" not in carta["texto"]
    assert carta["parrafos_descartados"] == 3
    assert any("Kubernetes" in p for p in carta["preguntas"])
    assert (carta["estado"], carta["editada"], carta["desactualizada"]) == ("borrador", False, False)
    assert not any("persona@example.test" in p for p in llm.prompts)

    with factory() as session:
        guardada = session.query(m.CartaPresentacion).one()
        assert "Python" not in guardada.texto
        assert "Python" in Fernet(key).decrypt(guardada.texto.encode()).decode()
        ejecucion = session.query(m.Ejecucion).filter_by(tipo="carta").one()
        assert ejecucion.estado == "completada" and ejecucion.adaptacion_id == adaptacion

    editada = client.put(url, json={"texto": "Mi texto propio"}).json()
    assert editada["editada"] is True and client.get(url).json()["texto"] == "Mi texto propio"
    assert client.put(url, json={"texto": "   "}).status_code == 422
    decidir(client, adaptacion, cambio, "rechazado")
    assert client.get(url).json()["desactualizada"] is True

    current[0] = other
    assert client.get(url).status_code == 404
    assert client.put(url, json={"texto": "x"}).status_code == 404
    assert client.post(url).status_code == 404


def test_carta_sin_respaldo_no_se_guarda_ni_reemplaza_la_anterior(entorno):
    client, factory, _, _, _, _, llm, adaptacion, cambio = entorno
    url = f"/api/v1/adaptaciones/{adaptacion}/carta"
    decidir(client, adaptacion, cambio)
    original = client.post(url).json()["texto"]
    llm.todo_inventado = True
    respuesta = client.post(url)
    assert respuesta.status_code == 422
    assert respuesta.json()["error"]["codigo"] == "SIN_CONTENIDO_RESPALDADO"
    assert client.get(url).json()["texto"] == original


def test_carta_con_proveedores_caidos_deja_traza_y_codigo(entorno):
    client, factory, _, _, _, _, _, adaptacion, cambio = entorno
    decidir(client, adaptacion, cambio)

    class Caido(LLMPort):
        def generar(self, *args, **kwargs):
            raise ProveedoresNoDisponibles("detalle privado")

    app.dependency_overrides[routes.get_llm] = Caido
    respuesta = client.post(f"/api/v1/adaptaciones/{adaptacion}/carta")
    assert respuesta.status_code == 502
    assert respuesta.json()["error"]["codigo"] == "proveedores_no_disponibles"
    assert "detalle privado" not in respuesta.text
    with factory() as session:
        assert session.query(m.Ejecucion).filter_by(tipo="carta").one().estado == "fallida"
        assert session.query(m.CartaPresentacion).count() == 0


def test_entrevista_filtra_preguntas_y_comentarios(entorno):
    client, factory, current, _, other, _, llm, adaptacion, _ = entorno
    url = f"/api/v1/adaptaciones/{adaptacion}/entrevista"
    assert client.get(url).json()["error"]["codigo"] == "SIN_ENTREVISTA"
    creada = client.post(url)
    assert creada.status_code == 200
    preguntas = creada.json()["preguntas"]
    assert [p["texto"] for p in preguntas] == [
        "¿Tienes experiencia en la nube?",
        "¿Qué servicios construiste?",
    ]
    assert creada.json()["preguntas_descartadas"] == 2

    respuestas = [
        {"pregunta_id": preguntas[0]["id"], "texto": "Escribo desde persona@example.test"},
        {"pregunta_id": preguntas[1]["id"], "texto": "APIs internas"},
    ]
    comentada = client.post(url, json={"respuestas": respuestas}).json()
    assert [c["pregunta_id"] for c in comentada["retroalimentacion"]] == [preguntas[0]["id"]]
    assert comentada["comentarios_descartados"] == 1
    assert comentada["respuestas"][0]["texto"].endswith("persona@example.test")
    assert not any("persona@example.test" in p for p in llm.prompts)
    with factory() as session:
        assert "persona@example.test" not in json.dumps(session.query(m.Entrevista).one().respuestas)
    assert client.get(url).json()["retroalimentacion"] == comentada["retroalimentacion"]

    assert client.post(url).status_code == 200
    assert client.get(url).json()["retroalimentacion"] == []

    current[0] = other
    assert client.get(url).status_code == 404
    assert client.post(url).status_code == 404


def test_respuesta_con_datos_nuevos_se_rechaza_sin_gastar_cupo(entorno):
    client, factory, _, _, _, _, _, adaptacion, _ = entorno
    url = f"/api/v1/adaptaciones/{adaptacion}/entrevista"
    pregunta = client.post(url).json()["preguntas"][0]["id"]
    app.dependency_overrides[master_cv_routes.get_masker] = RegexMasker
    respuesta = client.post(
        url, json={"respuestas": [{"pregunta_id": pregunta, "texto": "Llámame al 987 654 321"}]}
    )
    assert respuesta.status_code == 422
    desconocida = client.post(url, json={"respuestas": [{"pregunta_id": "x", "texto": "hola"}]})
    assert desconocida.status_code == 404
    with factory() as session:
        assert session.query(m.Ejecucion).filter_by(tipo="entrevista").count() == 1


def test_cupo_de_cartas_es_independiente_del_de_adaptaciones(entorno):
    client, factory, _, owner, _, _, _, adaptacion, cambio = entorno
    decidir(client, adaptacion, cambio)
    ahora = ejecuciones.ahora_utc()
    app.dependency_overrides[routes.get_ahora] = lambda: ahora
    with factory() as session:
        for _ in range(ejecuciones.LIMITE_DIARIO):
            ejecuciones.reservar(session, owner, "carta", ahora)
    respuesta = client.post(f"/api/v1/adaptaciones/{adaptacion}/carta")
    assert respuesta.status_code == 429
    assert "cartas" in respuesta.json()["detail"]
    assert final_sse_event(start_adaptation(client))["status"] == "completado"


def test_rotar_clave_vuelve_a_cifrar_cv_y_cartas(entorno):
    client, factory, _, _, _, key, _, adaptacion, cambio = entorno
    decidir(client, adaptacion, cambio)
    assert client.post(f"/api/v1/adaptaciones/{adaptacion}/carta").status_code == 200
    nueva = Fernet.generate_key()

    with factory() as session:
        with pytest.raises(RotacionImposible):
            rotar(session, Fernet.generate_key(), nueva)
        session.rollback()
        Fernet(key).decrypt(session.query(m.CV).one().archivo)

    with factory() as session:
        total = rotar(session, key, nueva)
        session.commit()
    assert (total["cvs"], total["cartas"]) == (1, 1)
    with factory() as session:
        cv = session.query(m.CV).one()
        Fernet(nueva).decrypt(cv.archivo)
        Fernet(nueva).decrypt(cv.mapa_enmascarado_cifrado)
        Fernet(nueva).decrypt(session.query(m.CartaPresentacion).one().texto.encode())
        with pytest.raises(Exception):
            Fernet(key).decrypt(cv.archivo)
    # Repetir la rotación no daña nada.
    with factory() as session:
        assert rotar(session, key, nueva)["cvs"] == 1
