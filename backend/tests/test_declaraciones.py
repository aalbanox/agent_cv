"""Respuestas del postulante guardadas sin llamar a un modelo ni gastar cupo."""
from sqlalchemy import select

from agente_cv.db import models as m
from agente_cv.services.comparator import RuleComparator
from agente_cv.services.declaraciones import declaracion_de
from agente_cv.services.explicacion import explicar
from test_adaptations_t14 import api_setup, final_sse_event, start_adaptation  # noqa: F401


def preparar(client):
    base = final_sse_event(start_adaptation(client))
    url = f"/api/v1/adaptaciones/{base['adaptacion_id']}"
    cambio = base["resultado"]["cambios"][0]["id"]
    assert client.patch(f"{url}/cambios/{cambio}", json={"estado": "aprobado"}).status_code == 200
    return url, client.get(url).json()["preguntas"][0]


def ejecuciones(sesiones):
    with sesiones() as db:
        return len(db.scalars(select(m.Ejecucion)).all())


def test_guardar_no_gasta_cupo_y_admite_retirar_la_respuesta(api_setup):
    client, sesiones, *_ = api_setup
    url, pregunta = preparar(client)
    antes = ejecuciones(sesiones)
    dato = {"pregunta_id": pregunta["id"], "texto": "Lo apliqué en un proyecto del curso."}

    guardada = client.put(f"{url}/declaraciones", json={"respuestas": [dato], "incluir_en_cv": True})
    assert guardada.status_code == 200
    assert guardada.json()["preguntas"][0]["respuesta"] == dato["texto"]
    assert guardada.json()["declaraciones_en_cv"] is True
    assert ejecuciones(sesiones) == antes
    assert client.post(f"{url}/exportar", json={"formato": "pdf"}).status_code == 200

    retirada = client.put(f"{url}/declaraciones", json={"respuestas": [{**dato, "texto": ""}]})
    assert retirada.json()["preguntas"][0]["respuesta"] is None


def test_los_datos_conocidos_se_guardan_enmascarados_y_se_ignoran_preguntas_ajenas(api_setup):
    client, sesiones, *_ = api_setup
    url, pregunta = preparar(client)
    contacto = {"pregunta_id": pregunta["id"], "texto": "Escríbeme a persona@example.test"}
    assert client.put(f"{url}/declaraciones", json={"respuestas": [contacto]}).status_code == 200
    with sesiones() as db:
        assert db.get(m.Pregunta, pregunta["id"]).respuesta == "Escríbeme a [EMAIL]"
    ajena = {"pregunta_id": "no-existe", "texto": "Algo"}
    assert client.put(f"{url}/declaraciones", json={"respuestas": [ajena]}).status_code == 404


def test_una_respuesta_marca_el_requisito_como_declarado_y_no_como_cumplido():
    requisito = {"tipo": "obligatorio", "termino": "Base de Datos MSSQL", "dimension": "requisito",
                 "cumple": None, "puntaje": None, "terminos_sin_mencion": ["MSSQL"]}
    pregunta = RuleComparator._preguntar_por(requisito["termino"], [], ["MSSQL"])
    texto = declaracion_de(requisito, {pregunta: "Curso de bases de datos."})
    assert texto == "Curso de bases de datos."
    item = explicar([requisito], [texto], aplicar=True)["requisitos"][0]
    assert item["estado"] == "declarado" and item["declaracion"] == texto
    assert explicar([requisito], [texto])["requisitos"][0]["estado"] == "indeterminado"


def test_los_anios_se_reconocen_despues_de_la_palabra_experiencia():
    assert RuleComparator._anios("experiencia minima de 1 ano a mas") == 1
    assert RuleComparator._anios("3 anos de experiencia") == 3
    assert RuleComparator._anios("experiencia con python") is None


def test_la_adaptacion_rehecha_conserva_lo_respondido_antes(api_setup):
    client, *_ = api_setup
    url, pregunta = preparar(client)
    dato = {"pregunta_id": pregunta["id"], "texto": "Lo apliqué en un proyecto."}
    nueva = final_sse_event(client.post(f"{url}/respuestas", json={"respuestas": [dato]}))
    detalle = client.get(f"/api/v1/adaptaciones/{nueva['adaptacion_id']}").json()
    heredada = next(p for p in detalle["preguntas"] if p["texto"] == pregunta["texto"])
    assert heredada["respuesta"] == dato["texto"]
