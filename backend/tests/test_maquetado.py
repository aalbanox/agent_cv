"""Formato del CV exportado a partir de texto con renglones cortados."""
from io import BytesIO

import pytest
from docx import Document
from pypdf import PdfReader

from agente_cv.adapters.exporter import TEMPLATES, DocumentExporter
from agente_cv.adapters.maquetado import estructurar

CV = "\n".join([
    "PERSONA SINTÉTICA",
    "Estudiante de Ingeniería | Desarrollo de software",
    "PERFIL PROFESIONAL",
    "Estudiante de octavo ciclo y practicante, donde desarrollé un sistema",
    "de venta de entradas con pagos en línea y control de acceso. Experiencia con",
    "React y PostgreSQL.",
    "EXPERIENCIA",
    "Practicante — Entidad Ficticia | Junio 2026",
    "\x7f Integré pagos en línea; implementé control de acceso por",
    "QR y un panel administrativo.",
    "CERTIFICACIONES Y LOGROS",
    "- Curso sintético",
])


def test_une_renglones_cortados_y_reconoce_titulos_y_vinetas():
    bloques = [(b.tipo, b.texto) for b in estructurar(CV)]
    assert bloques[0] == ("nombre", "PERSONA SINTÉTICA")
    assert bloques[1][0] == "contacto"
    assert ("texto", "Estudiante de octavo ciclo y practicante, donde desarrollé un sistema de venta de entradas "
            "con pagos en línea y control de acceso. Experiencia con React y PostgreSQL.") in bloques
    assert ("entrada", "Practicante — Entidad Ficticia | Junio 2026") in bloques
    assert ("vineta", "Integré pagos en línea; implementé control de acceso por QR y un panel administrativo.") in bloques
    assert ("titulo", "CERTIFICACIONES Y LOGROS") in bloques
    assert bloques[-1] == ("vineta", "Curso sintético")


def test_el_formato_no_pierde_ni_inventa_palabras():
    def palabras(texto):
        return [p for p in texto.split() if p not in {"-", "\x7f"}]

    assert palabras(" ".join(b.texto for b in estructurar(CV))) == palabras(CV)


@pytest.mark.parametrize("plantilla", sorted(TEMPLATES))
def test_cada_plantilla_genera_pdf_y_word_sin_tablas(plantilla):
    exportador = DocumentExporter()
    pdf = exportador.export(CV, "pdf", plantilla=plantilla).contenido
    texto = " ".join(pagina.extract_text() for pagina in PdfReader(BytesIO(pdf)).pages)
    # El extractor devuelve la viñeta como carácter de control: así llegan muchos CV cargados.
    assert "PERSONA SINTÉTICA" in texto and "■" not in texto
    word = Document(BytesIO(exportador.export(CV, "docx", plantilla=plantilla).contenido))
    assert not word.tables and not word.inline_shapes
    assert any(p.style.name == "List Bullet" for p in word.paragraphs)


def test_una_linea_muy_larga_al_final_no_impide_unir_los_renglones():
    bloques = estructurar(CV + "\n- " + "Línea añadida muy extensa " * 8)
    assert any(b.tipo == "vineta" and b.texto.endswith("QR y un panel administrativo.") for b in bloques)
    assert any(b.texto.endswith("React y PostgreSQL.") and b.texto.startswith("Estudiante de octavo") for b in bloques)
