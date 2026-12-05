from collections import Counter
from io import BytesIO

import pytest
from docx import Document
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from agente_cv.adapters.exporter import DocumentExporter
from agente_cv.db import models as m
from agente_cv.export_text import reordenar_secciones
from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.analysis import CVAnalizado, OfertaAnalizada, SeccionCV
from agente_cv.schemas.rewriting import ReescrituraInput
from agente_cv.services.catalogo import CarreraEntrada, PlantillaEntrada
from agente_cv.services.guia_carrera import construir_guia
from agente_cv.services.rewriter import SectionRewriter


@pytest.mark.parametrize('lista', [['Python', 'python'], [' '], ['a\nb'], ['x'*121]])
def test_listas_invalidas(lista):
    with pytest.raises(ValidationError):
        CarreraEntrada(nombre='Informática', palabras_clave=lista)


@pytest.mark.parametrize('orden', [['experiencia', 'experiencia'], ['inventada']])
def test_orden_invalido(orden):
    with pytest.raises(ValidationError):
        PlantillaEntrada(nombre='ATS', carrera='Informática', orden_secciones=orden)


def test_estilo_invalido():
    with pytest.raises(ValidationError):
        PlantillaEntrada(nombre='ATS', carrera='Informática', clave_exportador='otro')


def test_reordenar_y_exportar_sin_perder_lineas():
    texto = 'Cabecera sintética\nExperiencia\nHice una prueba.\nEducación\nCurso ficticio\n\nHabilidades\nPython'
    ordenado = reordenar_secciones(texto, ['educacion', 'habilidades', 'experiencia'])
    assert Counter(texto.splitlines()) == Counter(ordenado.splitlines())
    assert ordenado.startswith('Cabecera sintética\nEducación')
    for plantilla in ('clasica', 'compacta'):
        resultado = DocumentExporter().export(ordenado, 'docx', plantilla=plantilla)
        doc = Document(BytesIO(resultado.contenido))
        assert not doc.tables and not doc.inline_shapes
        assert Counter(p.text for p in doc.paragraphs if p.text) == Counter(linea for linea in texto.splitlines() if linea)


class Doble(LLMPort):
    def __init__(self):
        self.prompts = []

    def generar(self, prompt, esquema, system_instruction=None):
        self.prompts.extend([prompt, system_instruction or ''])
        return {'cambios': []}


@pytest.mark.parametrize('con_ejemplos', [False, True])
def test_guia_real_en_prompt_sin_fragmentos(con_ejemplos):
    engine = create_engine('sqlite://')
    m.Base.metadata.create_all(engine)
    with Session(engine) as db:
        carrera = m.Carrera(nombre='Informática', palabras_clave=['Python'], competencias=['Pruebas'])
        db.add(carrera)
        if con_ejemplos:
            db.add(m.EjemploBiblioteca(carrera='Informática', texto_anonimizado='Proyectos\nMARCADOR_PRIVADO_FICTICIO_123\nHabilidades\nTexto ejemplo que nunca debe llegar.'))
        db.add(m.EjemploBiblioteca(carrera='Otra', texto_anonimizado='Idiomas\nMARCADOR_OTRA_CARRERA'))
        db.commit()
        guia = construir_guia(db, carrera)
        seccion = SeccionCV(nombre='experiencia', contenido='Texto propio ficticio')
        doble = Doble()
        SectionRewriter(doble).rewrite_section(seccion, ReescrituraInput(texto_enmascarado=seccion.contenido, cv_analizado=CVAnalizado(secciones=[seccion]), oferta_analizada=OfertaAnalizada(), guia_carrera=guia))
        prompt = '\n'.join(doble.prompts)
        assert 'Informática' in prompt and 'Python' in prompt and 'Pruebas' in prompt
        assert ('Secciones frecuentes' in prompt) == con_ejemplos
        if con_ejemplos:
            assert 'proyectos' in prompt and 'habilidades' in prompt
        assert 'MARCADOR_PRIVADO_FICTICIO_123' not in prompt
        assert 'Texto ejemplo que nunca debe llegar' not in prompt
        assert 'MARCADOR_OTRA_CARRERA' not in prompt
    engine.dispose()
