"""Historial compacto, lectura y descarga de versiones guardadas."""

from io import BytesIO

from docx import Document
from pypdf import PdfReader

from test_historial_carta_entrevista import api_setup, decidir, entorno  # noqa: F401


def test_historial_lista_metadatos_y_descarga_la_version_elegida(entorno):
    client, _, current, _, other, _, _, adaptacion, cambio = entorno
    decidir(client, adaptacion, cambio, "rechazado")
    decidir(client, adaptacion, cambio, "aprobado")

    normal = client.get("/api/v1/adaptaciones").json()["adaptaciones"][0]
    assert "versiones" not in normal
    respuesta = client.get("/api/v1/adaptaciones", params={"incluir_versiones": True})
    datos = respuesta.json()
    assert datos["puntaje"]["visible"] is False
    historial = datos["adaptaciones"][0]
    assert historial["total_versiones"] == 2
    nueva, anterior = historial["versiones"]
    assert [nueva["numero"], anterior["numero"]] == [2, 1]
    assert set(nueva) == {"id", "numero", "fecha", "idioma", "longitud"}

    base = f"/api/v1/adaptaciones/{adaptacion}/versiones"
    rutas = [f"{base}/{version['id']}" for version in (nueva, anterior)]
    vista_nueva = client.get(rutas[0])
    assert vista_nueva.headers["cache-control"] == "private, no-store"
    assert "servicios Python escalables" in vista_nueva.json()["contenido"]
    assert "servicios Python escalables" not in client.get(rutas[1]).json()["contenido"]

    archivo = client.get(rutas[0] + "/archivo", params={"formato": "pdf"})
    assert archivo.status_code == 200
    assert archivo.headers["content-disposition"] == 'attachment; filename="cv-version-2.pdf"'
    assert "servicios Python escalables" in PdfReader(BytesIO(archivo.content)).pages[0].extract_text()

    archivo = client.get(rutas[1] + "/archivo", params={"formato": "docx"})
    assert archivo.status_code == 200
    texto = "\n".join(parrafo.text for parrafo in Document(BytesIO(archivo.content)).paragraphs)
    assert "Desarrollé servicios Python" in texto
    assert "escalables" not in texto
    assert len(client.get(base).json()["versiones"]) == 2

    assert client.get(f"/api/v1/adaptaciones/otra/versiones/{nueva['id']}").status_code == 404
    current[0] = other
    assert client.get("/api/v1/adaptaciones?incluir_versiones=true").json()["adaptaciones"] == []
    assert client.get(rutas[0]).status_code == 404
    assert client.get(rutas[0] + "/archivo").status_code == 404
