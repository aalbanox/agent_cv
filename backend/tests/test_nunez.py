from io import BytesIO
from types import SimpleNamespace
from pathlib import Path
import pytest
from docx import Document
from pypdf import PdfReader, PdfWriter
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from alembic import command
from alembic.config import Config
from agente_cv.adapters.parser import DocumentParser, InvalidCV, MAX_BYTES
from agente_cv.adapters.exporter import DocumentExporter
from agente_cv.adapters.repository import SQLRepository
from agente_cv.db import models as m
from agente_cv.db.session import make_engine, session_factory
from agente_cv.export_service import ExportService, apply_approved

TEXT = 'María Pérez\nExperiencia\nDesarrollo con Python.\nEducación\nIngeniería informática.'

@pytest.mark.parametrize('fmt', ['docx', 'pdf'])
def test_roundtrip(fmt):
    out = DocumentExporter().export(TEXT, fmt)
    parsed = DocumentParser().parse(out.contenido, out.nombre_archivo)
    assert 'María Pérez' in parsed.texto
    assert 'Python' in parsed.texto
    assert parsed.secciones_detectadas == ('experiencia','educacion')
    if fmt == 'docx':
        doc = Document(BytesIO(out.contenido))
        assert not doc.tables and not doc.inline_shapes
    else:
        assert PdfReader(BytesIO(out.contenido)).pages[0].extract_text()

@pytest.mark.parametrize('data,name', [(b'', 'x.pdf'), (b'x','x.docx'), (b'x','x.txt'), (b'x'*(MAX_BYTES+1),'x.pdf')])
def test_reject_invalid(data, name):
    with pytest.raises(InvalidCV): DocumentParser().parse(data,name)

def test_blank_pdf():
    buf = BytesIO(); writer = PdfWriter(); writer.add_blank_page(width=100,height=100); writer.write(buf)
    with pytest.raises(InvalidCV): DocumentParser().parse(buf.getvalue(),'x.pdf')

def test_docx_table():
    doc = Document(); doc.add_paragraph('Habilidades'); doc.add_table(rows=1,cols=2).rows[0].cells[0].text='Python'
    buf = BytesIO(); doc.save(buf)
    assert 'Python' in DocumentParser().parse(buf.getvalue(),'cv.docx').texto

@pytest.fixture
def db(tmp_path, monkeypatch):
    url = 'sqlite:///' + str(tmp_path/'test.db'); monkeypatch.setenv('DATABASE_URL',url)
    config = Config(str(Path(__file__).resolve().parents[1]/'alembic.ini')); command.upgrade(config,'head')
    engine=make_engine(url)
    with session_factory(engine)() as session:
        a=m.Usuario(correo='a@example.test',hash_contrasena='hash-de-prueba'); b=m.Usuario(correo='b@example.test',hash_contrasena='hash-de-prueba')
        session.add_all([a,b]);session.flush()
        yield session, SQLRepository(session,a.id), SQLRepository(session,b.id), engine
    engine.dispose()

def setup(repo):
    cv=repo.add(m.CV(nombre_archivo='x.pdf',archivo=b'original',texto_enmascarado='[NOMBRE]\nExperiencia\nPython básico'))
    offer=repo.add(m.Oferta(origen='texto',texto='Python'))
    ad=repo.add(m.Adaptacion(cv_id=cv.id,oferta_id=offer.id,estado='lista'))
    return cv,offer,ad

def test_schema_and_ownership(db):
    session,a,b,engine=db
    # 15 entidades del documento y 3 de apoyo: ejecuciones, carreras y previas.
    assert len(set(inspect(engine).get_table_names())-{'alembic_version'}) == 18
    cv,offer,ad=setup(a)
    assert b.get(m.CV,cv.id) is None and not b.delete(m.CV,cv.id)
    assert b.list(m.Adaptacion)==[]
    with pytest.raises(LookupError): b.add(m.Adaptacion(cv_id=cv.id,oferta_id=offer.id))
    with pytest.raises(LookupError): b.add(m.Pregunta(adaptacion_id=ad.id,texto='X'))
    # Incluso si se evita el repositorio, la FK compuesta rechaza otro dueño.
    with pytest.raises(IntegrityError):
        with session.begin_nested():
            session.add(m.Adaptacion(usuario_id=b.usuario_id,cv_id=cv.id,oferta_id=offer.id));session.flush()

def test_delete_and_anonymous(db):
    session,a,b,_=db; cv,offer,ad=setup(a)
    a.add(m.Pregunta(adaptacion_id=ad.id,texto='X'))
    session.add(m.EjemploBiblioteca(carrera='Informática',texto_anonimizado='Python'));session.flush()
    assert a.delete_account(); session.expire_all()
    assert a.list(m.CV)==[] and a.list(m.Pregunta)==[] and a.list(m.Adaptacion)==[]
    assert session.query(m.EjemploBiblioteca).count()==1

def change(state='aprobado', level=1, old='Python básico', new='Conocimientos básicos de Python'):
    return SimpleNamespace(estado=state,nivel_fidelidad=level,texto_original=old,texto_propuesto=new,fuente='Experiencia')

@pytest.mark.parametrize('c,rigor', [(change('propuesto'),'moderado'),(change(level=2),'moderado'),(change(level=1),'estricto'),(change(old='inexistente'),'moderado')])
def test_block_invalid_changes(c,rigor):
    with pytest.raises(ValueError): apply_approved('Python básico',[c],rigor=rigor)

def test_ambiguous_overlap():
    with pytest.raises(ValueError): apply_approved('Python básico y Python básico',[change()])
    with pytest.raises(ValueError): apply_approved('Python básico',[change(),change(old='Python')])

def test_export_approved_and_original(db):
    session,a,b,_=db; cv,_,ad=setup(a)
    c=change(); a.add(m.Cambio(adaptacion_id=ad.id,seccion='Experiencia',**vars(c)))
    service=ExportService(a,DocumentExporter())
    out=service.export(ad.id,'docx',restaurar=lambda t:t.replace('[NOMBRE]','María'))
    parsed=DocumentParser().parse(out.contenido,out.nombre_archivo)
    assert 'María' in parsed.texto and 'Conocimientos básicos de Python' in parsed.texto
    assert cv.texto_enmascarado=='[NOMBRE]\nExperiencia\nPython básico'
    assert 'María' not in a.list(m.VersionCV,adaptacion_id=ad.id)[0].contenido
    with pytest.raises(LookupError): ExportService(b,DocumentExporter()).export(ad.id,'pdf',restaurar=lambda t:t)

def test_log_privacy(db):
    _,a,_,_=db; _,_,ad=setup(a)
    r=a.add(m.RegistroEjecucion(adaptacion_id=ad.id,agente='comparador',duracion_ms=12,estado='ok',entrada_resumida={'cantidad':3}))
    assert r.trace_id==ad.trace_id
    with pytest.raises(ValueError): a.add(m.RegistroEjecucion(adaptacion_id=ad.id,agente='comparador',duracion_ms=12,estado='ok',salida={'texto':'correo@example.test'}))

def test_template_link(db):
    session,a,_,_=db; _,_,ad=setup(a)
    template=m.Plantilla(nombre='Informática',carrera='Informática',clave_exportador='compacta');session.add(template);session.flush()
    out=ExportService(a,DocumentExporter()).export(ad.id,'pdf',plantilla_id=template.id,restaurar=lambda t:t)
    assert out.contenido.startswith(b'%PDF')
    assert a.list(m.VersionCV,adaptacion_id=ad.id)[0].plantilla_id==template.id

def test_migration_roundtrip(tmp_path, monkeypatch):
    url='sqlite:///'+str(tmp_path/'migration.db');monkeypatch.setenv('DATABASE_URL',url)
    config=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'))
    command.upgrade(config,'head');command.check(config);command.downgrade(config,'base')
    engine=make_engine(url)
    assert set(inspect(engine).get_table_names()) <= {'alembic_version'}
    engine.dispose()
