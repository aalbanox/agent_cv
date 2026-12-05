import pytest
from fastapi.testclient import TestClient
from agente_cv.core.auth import get_current_user
from agente_cv.db.dependencies import get_db
from agente_cv.db import models as m
from agente_cv.db.session import make_engine, session_factory
from main import app


@pytest.fixture
def catalogo(tmp_path):
    engine = make_engine('sqlite:///' + str(tmp_path / 'catalogo.db'))
    m.Base.metadata.create_all(engine)
    factory = session_factory(engine)
    actual = [m.Usuario(id='admin', rol='administrador'), m.Usuario(id='post', rol='postulante')]
    rol = [0]
    def db():
        with factory() as session:
            yield session
    prev = app.dependency_overrides.copy()
    app.dependency_overrides.update({get_db: db, get_current_user: lambda: actual[rol[0]]})
    from agente_cv.api.routes import verify_read_rate_limit
    app.dependency_overrides[verify_read_rate_limit] = lambda: None
    try:
        with TestClient(app) as client:
            yield client, rol
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)
        engine.dispose()


def test_carreras_y_permisos(catalogo):
    client, rol = catalogo
    data = {'nombre': 'Informática', 'palabras_clave': ['Python'], 'competencias': ['Pruebas']}
    r = client.post('/admin/carreras', json=data)
    assert r.status_code == 201, r.text
    id = r.json()['id']
    assert client.post('/admin/carreras', json={**data, 'nombre': 'Informática'}).status_code == 409
    assert client.put('/admin/carreras/'+id, json={**data, 'competencias': ['Diseño']}).status_code == 200
    rol[0] = 1
    assert client.get('/api/v1/carreras').json()[0]['competencias'] == ['Diseño']
    assert client.get('/admin/carreras').status_code == 403
    assert client.post('/admin/carreras', json=data).status_code == 403
    assert client.put('/admin/carreras/'+id, json=data).status_code == 403
    assert client.delete('/admin/carreras/'+id).status_code == 403
    rol[0] = 0
    assert client.delete('/admin/carreras/'+id).status_code == 204
    assert client.get('/api/v1/carreras').json() == []
    assert client.get('/admin/carreras').json()[0]['activa'] is False


def test_plantillas_crud_y_permisos(catalogo):
    client, rol = catalogo
    assert client.post('/admin/carreras', json={'nombre':'Informática'}).status_code == 201
    data = {'nombre':'ATS', 'carrera':'Informática', 'nivel':'practicante', 'orden_secciones':['educacion', 'experiencia']}
    r = client.post('/admin/plantillas', json=data)
    assert r.status_code == 201, r.text
    id = r.json()['id']
    assert r.json()['compatible_ats'] is True
    assert client.put('/admin/plantillas/'+id, json={**data, 'clave_exportador':'compacta'}).status_code == 200
    rol[0] = 1
    assert client.get('/api/v1/plantillas', params={'carrera':'Informática'}).json()[0]['clave_exportador'] == 'compacta'
    assert client.get('/api/v1/plantillas', params={'carrera':'Otra'}).json() == []
    assert client.get('/admin/plantillas').status_code == 403
    assert client.post('/admin/plantillas', json=data).status_code == 403
    assert client.put('/admin/plantillas/'+id, json=data).status_code == 403
    assert client.delete('/admin/plantillas/'+id).status_code == 403
    rol[0] = 0
    assert client.delete('/admin/plantillas/'+id).status_code == 204
    assert client.get('/api/v1/plantillas').json() == []
