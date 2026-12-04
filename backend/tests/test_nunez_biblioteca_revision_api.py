from datetime import timedelta
from io import BytesIO

import pytest
from cryptography.fernet import Fernet
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.master_cv_routes import get_cipher, get_repo
from agente_cv.api.routes import verify_read_rate_limit
from agente_cv.db import models as m
from agente_cv.db.session import make_engine, session_factory
from main import app


@pytest.fixture
def datos(tmp_path):
    engine = make_engine('sqlite:///' + str(tmp_path / 'biblioteca.db'))
    m.Base.metadata.create_all(engine)
    factory = session_factory(engine)
    cipher = Fernet(Fernet.generate_key())
    doc = Document()
    for linea in ['Cabecera privada', 'Experiencia', 'Pruebas  automáticas', 'Ana Ficticia', 'Contacto', '555555555']:
        doc.add_paragraph(linea)
    b = BytesIO(); doc.save(b)
    with factory() as db:
        a = m.Usuario(nombre='Ana Ficticia', correo='ana@example.invalid', hash_contrasena='ficticia')
        otro = m.Usuario(nombre='Otro', correo='otro@example.invalid', hash_contrasena='ficticia')
        db.add_all([a, otro, m.Carrera(nombre='Informática')]); db.flush()
        repo = SQLRepository(db, a.id)
        cv = repo.add(m.CV(nombre_archivo='sintetico.docx', archivo=cipher.encrypt(b.getvalue()),
                          texto_enmascarado='Experiencia\nPruebas  automáticas', mapa_enmascarado_cifrado=b'NO_LEER'))
        oferta = repo.add(m.Oferta(origen='texto', texto='Oferta ficticia'))
        adapt = repo.add(m.Adaptacion(cv_id=cv.id, oferta_id=oferta.id, estado='lista'))
        cambio = repo.add(m.Cambio(adaptacion_id=adapt.id, seccion='experiencia', texto_original='Pruebas  automáticas',
            texto_propuesto='Pruebas automáticas', fuente='Experiencia', nivel_fidelidad=1, estado='aprobado'))
        db.commit()
    usuario = [a.id]
    def repo_dep():
        with factory() as db:
            yield SQLRepository(db, usuario[0])
    prev = app.dependency_overrides.copy()
    app.dependency_overrides.update({get_repo: repo_dep, get_cipher: lambda: cipher, verify_read_rate_limit: lambda: None})
    try:
        with TestClient(app) as client:
            yield client, factory, usuario, otro.id, cv.id, adapt.id, cambio.id
    finally:
        app.dependency_overrides.clear(); app.dependency_overrides.update(prev); engine.dispose()


def test_publicar_solo_consentimiento_y_una_vez(datos):
    client, factory, usuario, otro, cv, _, _ = datos
    r = client.post('/api/v1/biblioteca/previa', json={'cv_id': cv, 'carrera':'Informática'})
    assert r.status_code == 200, r.text
    previa = r.json(); assert previa['texto_anonimizado'] == 'Experiencia\nPruebas  automáticas'
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(m.EjemploBiblioteca)) == 0
    body = {'previa_id': previa['previa_id'], 'acepto':False}
    assert client.post('/api/v1/biblioteca/ejemplos', json=body).status_code == 422
    body['acepto'] = True
    propio = usuario[0]; usuario[0] = otro
    assert client.post('/api/v1/biblioteca/ejemplos', json=body).status_code == 404
    assert client.post('/api/v1/biblioteca/previa', json={'cv_id':cv,'carrera':'Informática'}).status_code == 404
    usuario[0] = propio
    assert client.post('/api/v1/biblioteca/ejemplos', json=body).status_code == 201
    assert client.post('/api/v1/biblioteca/ejemplos', json=body).status_code == 404
    with factory() as db:
        ejemplo = db.scalar(select(m.EjemploBiblioteca)); assert ejemplo.texto_anonimizado == previa['texto_anonimizado']
        db.delete(db.get(m.Usuario, propio)); db.commit()
        assert db.scalar(select(func.count()).select_from(m.EjemploBiblioteca)) == 1


def test_previa_vencida(datos):
    client, factory, _, _, cv, _, _ = datos
    r = client.post('/api/v1/biblioteca/previa', json={'cv_id':cv,'carrera':'Informática'})
    assert r.status_code == 200, r.text
    id = r.json()['previa_id']
    with factory() as db:
        db.get(m.PreviaBiblioteca, id).vence = m.now() - timedelta(minutes=1); db.commit()
    assert client.post('/api/v1/biblioteca/ejemplos', json={'previa_id':id,'acepto':True}).status_code == 404
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(m.EjemploBiblioteca)) == 0


def test_revision_propia_solo_lectura(datos):
    client, factory, usuario, otro, cv, adapt, cambio = datos
    ruta = f'/api/v1/adaptaciones/{adapt}/revision'
    r = client.get(ruta); assert r.status_code == 200, r.text
    assert r.json()['origen'] == 'decidido' and not r.json()['errores']
    with factory() as db:
        assert db.get(m.CV, cv).texto_enmascarado == 'Experiencia\nPruebas  automáticas'
        db.get(m.Cambio, cambio).estado = 'propuesto'; db.commit()
    r = client.get(ruta); assert r.json()['origen'] == 'original' and r.json()['errores']
    usuario[0] = otro
    assert client.get(ruta).status_code == 404
