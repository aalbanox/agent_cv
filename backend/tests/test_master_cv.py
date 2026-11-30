from io import BytesIO
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import pytest
from alembic.config import Config
from alembic import command
from cryptography.fernet import Fernet
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, Table
from agente_cv.adapters.repository import SQLRepository
from agente_cv.adapters.parser import MAX_BYTES, DocumentParser
from agente_cv.adapters.exporter import DocumentExporter
from agente_cv.api import master_cv_routes as routes
from agente_cv.db.models import CV, Usuario, Oferta, Adaptacion
from agente_cv.db.session import make_engine, session_factory
from agente_cv.ports.masker import MaskedText
from agente_cv.services.master_cv import MasterCVService
from main import app


class FakeMasker:
    # Exclusivamente de prueba: no es un enmascarador de producción.
    def mask(self, texto):
        return MaskedText(texto.replace('persona@example.test', '[EMAIL]'), {'[EMAIL]': 'persona@example.test'})

    def restore(self, texto, mapa):
        for k, v in mapa.items():
            texto = texto.replace(k, v)
        return texto


@pytest.fixture
def setup(tmp_path, monkeypatch):
    url = 'sqlite:///' + str(tmp_path / 'master.db')
    monkeypatch.setenv('DATABASE_URL', url)
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini')), 'head')
    engine = make_engine(url)
    factory = session_factory(engine)
    with factory.begin() as session:
        a = Usuario(correo='a@example.test', hash_contrasena='test')
        b = Usuario(correo='b@example.test', hash_contrasena='test')
        session.add_all([a, b]); session.flush()
        ids = [a.id, b.id]
    key = Fernet.generate_key()
    monkeypatch.setenv('CV_MASK_KEY', key.decode())
    def session_dep():
        with factory() as s:
            yield s
    owner = [ids[0]]
    previous = app.dependency_overrides.copy()
    app.dependency_overrides.update({routes.current_user_id: lambda: owner[0], routes.get_session: session_dep,
                                     routes.get_masker: FakeMasker})
    try:
        with TestClient(app) as client:
            yield client, factory, owner, ids, key
    finally:
        app.dependency_overrides.clear(); app.dependency_overrides.update(previous)
        engine.dispose()


def docx_bytes():
    doc = Document(); doc.add_paragraph('persona@example.test'); doc.add_paragraph('Experiencia'); doc.add_paragraph('Python')
    f = BytesIO(); doc.save(f); return f.getvalue()


def upload(client, data=None, name='cv.docx'):
    return client.post('/api/v1/cvs', files={'archivo': (name, docx_bytes() if data is None else data)})


def test_upload_and_masked_analysis(setup):
    client, factory, _, ids, key = setup
    data = docx_bytes(); r = upload(client, data)
    assert r.status_code == 201, r.text
    info = r.json(); assert info['secciones_detectadas'] == ['experiencia']
    assert set(info) == {'cv_id', 'nombre_archivo', 'secciones_detectadas', 'fecha'}
    with factory() as s:
        repo = SQLRepository(s, ids[0]); cv = repo.get(CV, info['cv_id'])
        assert Fernet(key).decrypt(cv.archivo) == data
        assert b'persona@example.test' not in cv.archivo
        assert 'persona@example.test' not in cv.texto_enmascarado
        assert b'persona@example.test' not in cv.mapa_enmascarado_cifrado
        service = MasterCVService(repo, DocumentParser(), FakeMasker(), Fernet(key))
        assert '[EMAIL]' in service.analysis_input(cv.id).texto_enmascarado
        assert service.restore_for_export(cv.id, cv.texto_enmascarado) == DocumentParser().parse(data, 'cv.docx').texto
    assert client.get('/api/v1/cvs').json()[0]['cv_id'] == info['cv_id']
    assert client.get('/api/v1/cvs/' + info['cv_id']).status_code == 200


def test_pdf(setup):
    client, *_ = setup
    data = DocumentExporter().export('Experiencia\nPython','pdf').contenido
    assert upload(client, data, 'cv.pdf').status_code == 201


def test_owner_and_delete(setup):
    client, factory, owner, ids, _ = setup
    cv_id = upload(client).json()['cv_id']
    with factory.begin() as s:
        repo = SQLRepository(s, ids[0]); oferta = repo.add(Oferta(origen='texto',texto='Python'))
        ad = repo.add(Adaptacion(cv_id=cv_id, oferta_id=oferta.id)); ad_id = ad.id
    owner[0] = ids[1]
    assert client.get('/api/v1/cvs').json() == []
    assert client.get('/api/v1/cvs/' + cv_id).status_code == 404
    assert client.delete('/api/v1/cvs/' + cv_id).status_code == 404
    owner[0] = ids[0]
    assert client.delete('/api/v1/cvs/' + cv_id).status_code == 204
    with factory() as s:
        assert s.get(CV, cv_id) is None and s.get(Adaptacion, ad_id) is None


@pytest.mark.parametrize('data,name,status', [(b'bad','cv.pdf',400),(b'','cv.docx',400),(b'x'*(MAX_BYTES+1),'cv.pdf',413)])
def test_invalid(setup, data, name, status):
    client, *_ = setup
    assert upload(client,data,name).status_code == status
    assert client.get('/api/v1/cvs').json() == []


def test_auth_fail_closed(setup):
    client, *_ = setup
    app.dependency_overrides.pop(routes.current_user_id)
    assert upload(client).status_code == 401
    assert client.get('/api/v1/cvs').status_code == 401


def test_real_masker_is_used_when_no_override_is_configured(setup):
    client, factory, _, ids, _ = setup
    app.dependency_overrides.pop(routes.get_masker)
    response = upload(client)
    assert response.status_code == 201
    with factory() as session:
        cv = SQLRepository(session, ids[0]).get(CV, response.json()['cv_id'])
        assert cv is not None
        assert 'persona@example.test' not in cv.texto_enmascarado
        assert '[EMAIL_1]' in cv.texto_enmascarado


def test_key_missing(setup, monkeypatch):
    client, *_ = setup
    monkeypatch.delenv('CV_MASK_KEY')
    assert upload(client).status_code == 503
    assert client.get('/api/v1/cvs').json() == []


def test_legacy_no_analysis(setup):
    _, factory, _, ids, _ = setup
    with factory.begin() as s:
        repo = SQLRepository(s, ids[0]); cv = repo.add(CV(nombre_archivo='old.pdf', archivo=b'x',texto_enmascarado='sin verificar'))
        with pytest.raises(ValueError): MasterCVService(repo, DocumentParser()).analysis_input(cv.id)


def test_migration_encrypts_existing_original_files(tmp_path, monkeypatch):
    url = 'sqlite:///' + str(tmp_path / 'legacy.db')
    monkeypatch.setenv('DATABASE_URL', url)
    monkeypatch.setenv('CV_MASK_KEY', '')
    config = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
    command.upgrade(config, '0001')

    user_id, cv_id = str(uuid4()), str(uuid4())
    original = b'legacy original CV'
    created = datetime.now(timezone.utc)
    engine = make_engine(url)
    with engine.begin() as connection:
        metadata = MetaData()
        users = Table('usuarios', metadata, autoload_with=connection)
        cvs = Table('cvs', metadata, autoload_with=connection)
        connection.execute(
            users.insert().values(
                id=user_id,
                correo='legacy@example.test',
                hash_contrasena='test-hash',
                rol='postulante',
                fecha_creacion=created,
            )
        )
        connection.execute(
            cvs.insert().values(
                id=cv_id,
                usuario_id=user_id,
                fecha=created,
                nombre_archivo='legacy.pdf',
                archivo=original,
                texto_enmascarado='[EMAIL_1]',
                secciones_detectadas=[],
            )
        )
    engine.dispose()

    with pytest.raises(RuntimeError, match='CV_MASK_KEY'):
        command.upgrade(config, 'head')

    engine = make_engine(url)
    with engine.connect() as connection:
        cvs = Table('cvs', MetaData(), autoload_with=connection)
        row = connection.execute(
            cvs.select().where(cvs.c.id == cv_id)
        ).one()
        assert row.archivo == original
        assert 'mapa_enmascarado_cifrado' not in cvs.c
    engine.dispose()

    key = Fernet.generate_key()
    monkeypatch.setenv('CV_MASK_KEY', key.decode('ascii'))
    command.upgrade(config, 'head')

    engine = make_engine(url)
    with engine.connect() as connection:
        cvs = Table('cvs', MetaData(), autoload_with=connection)
        row = connection.execute(
            cvs.select().where(cvs.c.id == cv_id)
        ).one()
    engine.dispose()

    assert Fernet(key).decrypt(row.archivo) == original
    assert row.mapa_enmascarado_cifrado is None
