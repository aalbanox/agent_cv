"""Ofertas por texto, enlace y lote, ranking, reglas del puntaje y reutilización (C1-C5)."""
import time

import pytest

from agente_cv.api import adaptations, ofertas
from agente_cv.db import models as m
from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.analysis import CVAnalizado, OfertaAnalizada, RequisitoExtraido
from agente_cv.schemas.comparison import ComparacionInput
from agente_cv.services import url_segura
from agente_cv.services.comparator import RuleComparator
from agente_cv.services.pipeline import AdaptationPipelineService
from main import app

from test_adaptations_t14 import api_setup, final_sse_event, start_adaptation  # noqa: F401

PUBLICA = "93.184.215.14"
PAGINA = ("<html><head><title>Backend junior</title><script>robar()</script></head><body>"
          "<h1>Backend junior</h1><p>Buscamos una persona con Python y SQL para mantener "
          "servicios internos y escribir pruebas automatizadas.</p>"
          "<script>alert(1)</script></body></html>")


def transporte(*respuestas):
    cola, visitas = list(respuestas), []

    def abrir(ip, esquema, host, puerto, ruta, limite):
        visitas.append((ip, esquema, host, puerto, ruta))
        estado, cabeceras, cuerpo = cola.pop(0)
        restante = [cuerpo]
        return estado, cabeceras, lambda _: restante.pop() if restante else b"", lambda: None

    abrir.visitas = visitas
    return abrir


def html(cuerpo=PAGINA, tipo="text/html; charset=utf-8"):
    return 200, {"content-type": tipo}, cuerpo.encode()


def publico(host, puerto):
    return [PUBLICA]


def test_lee_pagina_publica_sin_contenido_activo():
    abrir = transporte(html())
    titulo, texto = url_segura.leer_oferta(
        "https://empleos.example/o?id=1", resolver=publico, transporte=abrir
    )
    assert titulo == "Backend junior"
    assert "Python y SQL" in texto and "alert" not in texto and "robar" not in texto
    assert abrir.visitas == [(PUBLICA, "https", "empleos.example", 443, "/o?id=1")]


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://empleos.example/", "gopher://empleos.example/",
    "http://usuario:clave@empleos.example/", "http://empleos.example:8080/",
    "http://empleos.example:0/", "http://empleos.example/a b", "https:///sin-host",
])
def test_rechaza_direcciones_no_permitidas_sin_conectar(url):
    abrir = transporte()
    with pytest.raises(url_segura.EnlaceNoLegible):
        url_segura.leer_oferta(url, resolver=publico, transporte=abrir)
    assert not abrir.visitas


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.0.0.5", "172.16.3.1", "192.168.1.1", "169.254.169.254", "0.0.0.0",
    "100.64.0.1", "224.0.0.1", "255.255.255.255", "::1", "::", "fe80::1", "fc00::1",
    "::ffff:127.0.0.1", "::ffff:93.184.215.14", "2002:7f00:1::", "64:ff9b::7f00:1",
    "fec0::1", "feff::1", "5f00::1",
])
def test_bloquea_destinos_no_publicos(ip):
    abrir = transporte()
    with pytest.raises(url_segura.EnlaceNoLegible):
        url_segura.leer_oferta(
            "http://empleos.example/", resolver=lambda *_: [PUBLICA, ip], transporte=abrir
        )
    assert not abrir.visitas


def test_revalida_cada_redireccion_y_limita_su_numero():
    abrir = transporte((302, {"location": "http://interno.example/admin"}, b""))
    destinos = {"empleos.example": [PUBLICA], "interno.example": ["10.1.1.1"]}
    with pytest.raises(url_segura.EnlaceNoLegible):
        url_segura.leer_oferta(
            "http://empleos.example/", resolver=lambda h, _: destinos[h], transporte=abrir
        )
    assert len(abrir.visitas) == 1
    bucle = transporte(*[(301, {"location": "/otra"}, b"")] * 4)
    with pytest.raises(url_segura.EnlaceNoLegible):
        url_segura.leer_oferta("http://empleos.example/", resolver=publico, transporte=bucle)
    assert len(bucle.visitas) == 4


@pytest.mark.parametrize("respuesta", [
    (404, {"content-type": "text/html"}, b""),
    (200, {"content-type": "application/pdf"}, b"x" * 200),
    (200, {"content-type": "text/plain", "content-encoding": "gzip"}, b"x" * 200),
    (200, {"content-type": "text/plain"}, b"x" * (url_segura.MAX_BYTES + 1)),
    (200, {"content-type": "text/html"}, b"<html><body><script>solo()</script></body></html>"),
])
def test_rechaza_respuestas_no_legibles(respuesta):
    with pytest.raises(url_segura.EnlaceNoLegible):
        url_segura.leer_oferta(
            "http://empleos.example/", resolver=publico, transporte=transporte(respuesta)
        )


def test_respeta_el_tiempo_total(monkeypatch):
    monkeypatch.setattr(url_segura, "TIEMPO_TOTAL", 0.01)

    def lento(*_):
        time.sleep(0.05)
        return 200, {"content-type": "text/plain"}, lambda _: b"", lambda: None

    with pytest.raises(url_segura.EnlaceNoLegible):
        url_segura.leer_oferta("http://empleos.example/", resolver=publico, transporte=lento)


@pytest.fixture
def cliente(api_setup):
    client, factory, current, owner, other, _ = api_setup

    def lector(url):
        if "mala" in url:
            raise url_segura.EnlaceNoLegible("destino")
        return "Puesto leído", "Texto de la oferta leída desde el enlace."

    app.dependency_overrides[ofertas.get_lector_enlaces] = lambda: lector
    app.dependency_overrides[ofertas.verify_rate_limit] = lambda: None
    return client, factory, current, owner, other


def test_crear_listar_y_borrar_ofertas_con_aislamiento(cliente):
    client, _, current, owner, other = cliente
    creada = client.post("/api/v1/ofertas", json={"tipo": "texto", "contenido": "Analista QA\nPython"})
    assert creada.status_code == 201 and creada.json()["puesto"] == "Analista QA"
    oferta_id = creada.json()["id"]
    fallo = client.post("/api/v1/ofertas", json={"tipo": "enlace", "contenido": "http://mala.example"})
    assert fallo.status_code == 422 and "Pega el texto" in fallo.json()["detail"]
    assert [o["id"] for o in client.get("/api/v1/ofertas").json()] == [oferta_id]
    current[0] = other
    assert client.get("/api/v1/ofertas").json() == []
    assert client.get(f"/api/v1/ofertas/{oferta_id}").status_code == 404
    assert client.delete(f"/api/v1/ofertas/{oferta_id}").status_code == 404
    current[0] = owner
    assert client.delete(f"/api/v1/ofertas/{oferta_id}").status_code == 204
    assert client.get("/api/v1/ofertas").json() == []


def test_lote_indica_exito_parcial_y_rechaza_mas_de_cinco(cliente):
    client = cliente[0]

    def enlace(url):
        return {"tipo": "enlace", "contenido": url}

    seis = client.post("/api/v1/ofertas/lote", json={"ofertas": [enlace("http://a.example")] * 6})
    assert seis.status_code == 422 and client.get("/api/v1/ofertas").json() == []
    parcial = client.post("/api/v1/ofertas/lote", json={"ofertas": [
        enlace("http://a.example"), enlace("http://mala.example")]}).json()
    assert parcial["estado"] == "parcial" and parcial["guardadas"] == 1
    assert [r["estado"] for r in parcial["resultados"]] == ["guardada", "fallida"]
    fallido = client.post("/api/v1/ofertas/lote", json={"ofertas": [enlace("http://mala.example")]})
    assert fallido.json()["estado"] == "fallido"


def test_ranking_sin_cifras_y_ofertas_sin_analizar(cliente):
    client, factory, current, owner, other = cliente
    done = final_sse_event(start_adaptation(client))
    with factory() as session:
        adaptacion = session.get(m.Adaptacion, done["adaptacion_id"])
        cv_id, analizada = adaptacion.cv_id, adaptacion.oferta_id
    otra = client.post("/api/v1/ofertas", json={"tipo": "texto", "contenido": "Otra oferta"}).json()["id"]
    cuerpo = {"cv_id": cv_id, "oferta_ids": [otra, analizada]}
    respuesta = client.post("/api/v1/ranking", json=cuerpo)
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["preliminar"] and [o["oferta_id"] for o in datos["ofertas"]] == [analizada]
    assert [o["oferta_id"] for o in datos["sin_analizar"]] == [otra]
    assert datos["ofertas"][0]["requisitos"][0]["estado"] == "con_evidencia"
    assert "puntaje" not in respuesta.text
    assert client.post("/api/v1/ranking", json=cuerpo).json() == datos
    assert client.post("/api/v1/ranking", json={**cuerpo, "oferta_ids": [otra, otra]}).status_code == 422
    current[0] = other
    assert client.post("/api/v1/ranking", json=cuerpo).status_code == 404


def test_sin_mencion_queda_indeterminado_y_sigue_siendo_brecha():
    resultado = RuleComparator().compare(ComparacionInput(
        cv=CVAnalizado(habilidades_detectadas=["Python"]),
        oferta=OfertaAnalizada(requisitos=[
            RequisitoExtraido(tipo="obligatorio", termino="Python"),
            RequisitoExtraido(tipo="deseable", termino="Docker"),
        ]),
    ))
    assert [r.cumple for r in resultado.requisitos_evaluados] == [True, None]
    assert [b.requisito_faltante for b in resultado.brechas] == ["Docker"]
    assert resultado.puntaje_inicial is None


class LLMContador(LLMPort):
    def __init__(self):
        self.esquemas = []

    def generar(self, prompt, esquema, system_instruction=None):
        self.esquemas.append(esquema.__name__)
        if esquema.__name__ == "OfertaAnalizada":
            return {"puesto": "Backend", "requisitos": [{"tipo": "obligatorio", "termino": "Python"}]}
        if esquema.__name__ == "CVAnalizado":
            return {"habilidades_detectadas": ["Python"],
                    "secciones": [{"nombre": "experiencia", "contenido": "Desarrollé servicios Python"}]}
        return {"cambios": []}


def test_reutiliza_el_analisis_del_mismo_cv_y_oferta(cliente):
    client, factory = cliente[0], cliente[1]
    llm = LLMContador()
    app.dependency_overrides[adaptations.get_pipeline] = lambda: AdaptationPipelineService(llm)
    primero = final_sse_event(start_adaptation(client))
    assert primero["status"] == "completado", primero
    assert "analisis_enmascarado" not in primero["resultado"]
    with factory() as session:
        adaptacion = session.get(m.Adaptacion, primero["adaptacion_id"])
        ids = {"cv_id": adaptacion.cv_id, "oferta_id": adaptacion.oferta_id}
    llm.esquemas.clear()
    segundo = final_sse_event(client.post("/api/v1/adaptaciones", data=ids))
    assert segundo["status"] == "completado", segundo
    assert not {"OfertaAnalizada", "CVAnalizado"} & set(llm.esquemas)
    detalle = client.get(f"/api/v1/adaptaciones/{segundo['adaptacion_id']}")
    assert "analisis_enmascarado" not in detalle.text
