"""Respuestas del postulante convertidas en propuestas sin gastar otro cupo."""
from sqlalchemy import select

from agente_cv.api.routes import get_llm
from agente_cv.db import models as m
from agente_cv.export_text import FUENTE_DECLARADA
from agente_cv.ports.llm import LLMPort
from agente_cv.services.comparator import RuleComparator
from agente_cv.services.declaraciones import asunto_de, declaracion_de
from agente_cv.services.explicacion import explicar
from main import app
from test_adaptations_t14 import api_setup, final_sse_event, start_adaptation  # noqa: F401


def preparar(client):
    base = final_sse_event(start_adaptation(client))
    url = f"/api/v1/adaptaciones/{base['adaptacion_id']}"
    cambio = base["resultado"]["cambios"][0]["id"]
    assert client.patch(f"{url}/cambios/{cambio}", json={"estado": "aprobado"}).status_code == 200
    return url, client.get(url).json()["preguntas"][0]


def ejecuciones(sesiones):
    with sesiones() as db:
        return [(e.tipo, e.trace_id) for e in db.scalars(select(m.Ejecucion))]


def con_redactor(texto, nivel=1):
    """Doble del modelo: redacta todas las respuestas igual y las evalúa."""
    class Redactor(LLMPort):
        llamadas = 0

        def generar(self, prompt, esquema, system_instruction=None):
            Redactor.llamadas += 1
            if esquema.__name__ == "Redacciones":
                return {"redacciones": [{"id": 0, "texto": texto}]}
            return {"nivel_fidelidad": nivel, "es_fiel": nivel < 2, "razon": "Revisado."}

    app.dependency_overrides[get_llm] = Redactor
    return Redactor


def responder(client, url, pregunta, texto):
    dato = {"pregunta_id": pregunta["id"], "texto": texto}
    return client.post(f"{url}/redactar", json={"respuestas": [dato]})


def test_redactar_propone_un_cambio_en_la_misma_adaptacion_sin_gastar_cupo(api_setup):
    client, sesiones, *_ = api_setup
    url, pregunta = preparar(client)
    antes = ejecuciones(sesiones)
    doble = con_redactor("Uso de la herramienta en un proyecto académico.")

    detalle = responder(client, url, pregunta, "lo use en un proyecto de la u").json()
    nuevo = detalle["resultado"]["cambios"][-1]
    assert nuevo["fuente"] == FUENTE_DECLARADA and nuevo["estado"] == "propuesto"
    assert nuevo["texto_original"] == "lo use en un proyecto de la u"
    assert detalle["estado"] == "pendiente" and detalle["redacciones_disponibles"] == 2
    assert ejecuciones(sesiones) == antes

    assert client.patch(f"{url}/cambios/{nuevo['id']}", json={"estado": "aprobado"}).status_code == 200
    final = client.get(url).json()
    assert final["estado"] == "lista"
    with sesiones() as db:
        version = max(db.scalars(select(m.VersionCV)), key=lambda v: v.numero)
        assert "INFORMACIÓN ADICIONAL\n- Uso de la herramienta en un proyecto académico." in version.contenido
    assert client.post(f"{url}/exportar", json={"formato": "pdf"}).status_code == 200

    # La misma respuesta no se vuelve a redactar; retirarla quita el cambio.
    llamadas = doble.llamadas
    assert responder(client, url, pregunta, "lo use en un proyecto de la u").status_code == 200
    assert doble.llamadas == llamadas
    retirada = responder(client, url, pregunta, "").json()
    assert all(c["fuente"] != FUENTE_DECLARADA for c in retirada["resultado"]["cambios"])
    assert retirada["estado"] == "lista"


def test_una_redaccion_sin_respaldo_queda_bloqueada(api_setup):
    client, *_ = api_setup
    url, pregunta = preparar(client)
    con_redactor("Cinco años liderando equipos.", nivel=3)
    cambio = responder(client, url, pregunta, "lo vi en clase").json()["resultado"]["cambios"][-1]
    assert cambio["estado"] == "bloqueado"
    assert client.patch(f"{url}/cambios/{cambio['id']}", json={"estado": "aprobado"}).status_code == 409


def test_las_redacciones_por_adaptacion_tienen_tope(api_setup):
    client, *_ = api_setup
    url, pregunta = preparar(client)
    con_redactor("Línea redactada.")
    for numero in range(3):
        assert responder(client, url, pregunta, f"respuesta {numero}").status_code == 200
    assert responder(client, url, pregunta, "una más").status_code == 429


def test_los_datos_conocidos_se_guardan_enmascarados_y_se_rechazan_preguntas_ajenas(api_setup):
    client, sesiones, *_ = api_setup
    url, pregunta = preparar(client)
    con_redactor("")
    assert responder(client, url, pregunta, "Escríbeme a persona@example.test").status_code == 200
    with sesiones() as db:
        assert db.get(m.Pregunta, pregunta["id"]).respuesta == "Escríbeme a [EMAIL]"
    ajena = {"respuestas": [{"pregunta_id": "no-existe", "texto": "Algo"}]}
    assert client.post(f"{url}/redactar", json=ajena).status_code == 404


def test_una_respuesta_marca_el_requisito_como_declarado_y_no_como_cumplido():
    requisito = {"tipo": "obligatorio", "termino": "Base de Datos MSSQL", "dimension": "requisito",
                 "cumple": None, "puntaje": None, "terminos_sin_mencion": ["MSSQL"]}
    pregunta = RuleComparator._preguntar_por(requisito["termino"], [], ["MSSQL"])
    texto = declaracion_de(requisito, {pregunta: "Curso de bases de datos."})
    assert texto == "Curso de bases de datos."
    item = explicar([requisito], [texto], aplicar=True)["requisitos"][0]
    assert item["estado"] == "declarado" and item["declaracion"] == texto
    assert asunto_de(pregunta, [requisito]) == "MSSQL"
    assert asunto_de("¿Has trabajado con cloud?", [requisito]) == "¿Has trabajado con cloud?"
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


def test_una_redaccion_que_pierde_el_tiempo_indicado_se_bloquea(api_setup):
    client, *_ = api_setup
    url, pregunta = preparar(client)
    con_redactor("Experiencia acumulada en la entidad.")
    cambio = responder(client, url, pregunta, "ya cumplí un año en la entidad").json()["resultado"]["cambios"][-1]
    assert cambio["estado"] == "bloqueado" and "tiempo" in cambio["razon_verificacion"]
