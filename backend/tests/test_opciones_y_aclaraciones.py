"""Opciones y aclaraciones del recorrido del postulante con pipeline simulado."""

from test_adaptations_t14 import api_setup, final_sse_event, start_adaptation  # noqa: F401


def test_reutilizar_cv_y_oferta_con_opciones_al_exportar(api_setup):
    client, *_ = api_setup
    base = final_sse_event(start_adaptation(client))
    anterior = client.get(f"/api/v1/adaptaciones/{base['adaptacion_id']}").json()

    respuesta = client.post("/api/v1/adaptaciones", data={
        "cv_id": anterior["cv"]["id"],
        "oferta_id": anterior["oferta"]["id"],
        "rigor": "estricto",
        "idioma": "en",
        "longitud": "corta",
        "tono": "directo",
    })
    nueva = final_sse_event(respuesta)
    assert nueva["status"] == "completado"
    url = f"/api/v1/adaptaciones/{nueva['adaptacion_id']}"
    detalle = client.get(url).json()
    assert detalle["cv"]["id"] == anterior["cv"]["id"]
    assert detalle["oferta"]["id"] == anterior["oferta"]["id"]
    assert detalle["opciones"]["idioma"] == "en"
    assert detalle["opciones"]["longitud"] == "corta"
    assert detalle["opciones"]["rigor"] == "estricto"
    assert detalle["explicacion"]["final"] is None

    cambio = nueva["resultado"]["cambios"][0]["id"]
    assert client.patch(f"{url}/cambios/{cambio}", json={"estado": "aprobado"}).status_code == 200
    assert client.get(url).json()["explicacion"]["final"] is not None
    descarga = client.post(f"{url}/exportar", json={"formato": "pdf", "plantilla": "clasica"})
    assert descarga.status_code == 200
    assert descarga.content.startswith(b"%PDF")


def test_responder_crea_adaptacion_y_guarda_respuesta_en_la_base(api_setup):
    client, *_ = api_setup
    base = final_sse_event(start_adaptation(client))
    url = f"/api/v1/adaptaciones/{base['adaptacion_id']}"
    pregunta = client.get(url).json()["preguntas"][0]
    dato = {"pregunta_id": pregunta["id"], "texto": "Automaticé reportes con Python."}

    invalida = client.post(f"{url}/respuestas", json={"respuestas": [{**dato, "texto": "x" * 2001}]})
    assert invalida.status_code == 422
    assert client.get(url).json()["preguntas"][0]["respuesta"] is None

    nueva = final_sse_event(client.post(f"{url}/respuestas", json={"respuestas": [dato]}))
    assert nueva["status"] == "completado"
    assert nueva["adaptacion_id"] != base["adaptacion_id"]
    detalle = client.get(url).json()
    assert detalle["preguntas"][0]["respuesta"] == dato["texto"]
    assert detalle["puntaje"]["visible"] is False
