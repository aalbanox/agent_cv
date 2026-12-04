import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from io import BytesIO
from docx import Document

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from cryptography.fernet import Fernet

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agente_cv.adapters.repository import SQLRepository
from agente_cv.adapters.parser import DocumentParser
from agente_cv.db.models import Base, CV, Usuario, CodigoInvitacion
from agente_cv.core.auth import get_current_user, require_role
from agente_cv.core.security import create_access_token, hash_password
from agente_cv.db.dependencies import get_db
from agente_cv.api import master_cv_routes

from main import app

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "clave-de-prueba-local-no-usar-en-produccion-123456789",
    )
    encryption_key = Fernet.generate_key()
    monkeypatch.setenv("CV_MASK_KEY", encryption_key.decode("ascii"))

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )
    app.state.testing_session_local = TestingSessionLocal
    with TestingSessionLocal() as session:
        invitacion = CodigoInvitacion(
            codigo="PRUEBA-T05",
            usos_maximos=100,
            usos_hechos=0,
            vencimiento=datetime.now(timezone.utc) + timedelta(days=30),
        )
        session.add(invitacion)
        session.commit()

    def override_get_db():
        with TestingSessionLocal() as session:
            yield session

    def override_get_session():
        with TestingSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[master_cv_routes.get_session] = override_get_session
    app.state.t05_session_factory = TestingSessionLocal
    app.state.t05_encryption_key = encryption_key

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    del app.state.t05_session_factory
    del app.state.t05_encryption_key
    Base.metadata.drop_all(bind=engine)
    engine.dispose()

def test_registro_correcto(client):
    response = client.post(
        "/api/v1/auth/registro",
        json={
            "nombre": "Persona de prueba",
            "correo": "prueba@example.com",
            "contrasena": "Password123",
            "codigo_invitacion": "PRUEBA-T05",
        },
    )
    assert response.status_code == 201
    assert response.json()["usuario"]["email"] == "prueba@example.com"
    assert response.json()["usuario"]["nombre"] == "Persona de prueba"
    assert response.json()["usuario"]["rol"] == "postulante"
    assert response.json()["token"]
    assert "hash_contrasena" not in response.json()
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {response.json()['token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "prueba@example.com"
    with client.app.state.t05_session_factory() as session:
        invitacion = session.get(CodigoInvitacion, "PRUEBA-T05")
        assert invitacion.usos_hechos == 1


def test_registro_requiere_codigo_de_invitacion(client):
    response = client.post(
        "/api/v1/auth/registro",
        json={
            "nombre": "Persona de prueba",
            "correo": "prueba@example.com",
            "contrasena": "Password123",
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("codigo", "usos_maximos", "usos_hechos", "vencimiento", "detalle"),
    [
        (
            "VENCIDO",
            1,
            0,
            datetime.now(timezone.utc) - timedelta(days=1),
            "ha vencido",
        ),
        (
            "AGOTADO",
            1,
            1,
            datetime.now(timezone.utc) + timedelta(days=1),
            "usos disponibles",
        ),
    ],
)
def test_registro_rechaza_invitacion_no_valida(
    client, codigo, usos_maximos, usos_hechos, vencimiento, detalle
):
    with client.app.state.t05_session_factory() as session:
        session.add(
            CodigoInvitacion(
                codigo=codigo,
                usos_maximos=usos_maximos,
                usos_hechos=usos_hechos,
                vencimiento=vencimiento,
            )
        )
        session.commit()

    response = client.post(
        "/api/v1/auth/registro",
        json={
            "nombre": "Persona de prueba",
            "correo": "prueba@example.com",
            "contrasena": "Password123",
            "codigo_invitacion": codigo,
        },
    )
    assert response.status_code == 400
    assert detalle in response.json()["detail"]


def test_correo_duplicado(client):
    datos = {
        "nombre": "Persona de prueba",
        "correo": "prueba@example.com",
        "contrasena": "Password123",
        "codigo_invitacion": "PRUEBA-T05",
    }

    client.post("/api/v1/auth/registro", json=datos)
    response = client.post("/api/v1/auth/registro", json=datos)

    assert response.status_code == 409


def test_login_correcto(client):
    client.post(
        "/api/v1/auth/registro",
        json={
            "nombre": "Persona de prueba",
            "correo": "prueba@example.com",
            "contrasena": "Password123",
            "codigo_invitacion": "PRUEBA-T05",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "correo": "prueba@example.com",
            "contrasena": "Password123",
        },
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["token"]


def test_login_contrasena_incorrecta(client):
    client.post(
        "/api/v1/auth/registro",
        json={
            "nombre": "Persona de prueba",
            "correo": "prueba@example.com",
            "contrasena": "Password123",
            "codigo_invitacion": "PRUEBA-T05",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "correo": "prueba@example.com",
            "contrasena": "Incorrecta123",
        },
    )

    assert response.status_code == 401


def test_me_sin_token(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_me_token_invalido(client):
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer token-invalido"},
    )

    assert response.status_code == 401



def test_me_token_expirado(client):
    token = create_access_token(
        "usuario-prueba",
        expires_delta=timedelta(seconds=-1),
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401

@pytest.mark.parametrize(
    ("rol", "resultado_esperado"),
    [
        ("administrador", 200),
        ("postulante", 403),
    ],
)
def test_autorizacion_por_rol(rol, resultado_esperado):
    app_test = FastAPI()

    @app_test.get("/admin")
    def ruta_administrador(
        usuario=Depends(require_role("administrador")),
    ):
        return {"rol": usuario.rol}

    app_test.dependency_overrides[get_current_user] = (
        lambda: SimpleNamespace(rol=rol)
    )

    try:
        with TestClient(app_test) as client:
            response = client.get("/admin")
            assert response.status_code == resultado_esperado
    finally:
        app_test.dependency_overrides.clear()
def crear_cv_prueba():
    documento = Document()
    documento.add_paragraph("Ana Perez")
    documento.add_paragraph("ana@example.test")
    documento.add_paragraph("Experiencia profesional")
    documento.add_paragraph("Educación")

    archivo = BytesIO()
    documento.save(archivo)
    archivo.seek(0)

    return archivo.getvalue()
@pytest.mark.parametrize(
    "metodo,ruta",
    [
        ("get", "/api/v1/cvs"),
        ("post", "/api/v1/cvs"),
        ("delete", "/api/v1/cvs/cv-inexistente"),
    ],
)
def test_rutas_cv_requieren_autenticacion(client, metodo, ruta):
    respuesta = getattr(client, metodo)(ruta)
    assert respuesta.status_code == 401

def obtener_token(client, correo):
    datos = {
        "nombre": "Persona de prueba",
        "correo": correo,
        "contrasena": "Password123",
        "codigo_invitacion": "PRUEBA-T05",
    }

    registro = client.post("/api/v1/auth/registro", json=datos)
    assert registro.status_code == 201

    login = client.post("/api/v1/auth/login", json=datos)
    assert login.status_code == 200

    return {
        "Authorization": f"Bearer {login.json()['token']}"
    }
def obtener_token_por_rol(client, correo, rol):
    TestingSessionLocal = app.state.testing_session_local

    with TestingSessionLocal() as session:
        usuario = Usuario(
            correo=correo,
            hash_contrasena=hash_password("Password123"),
            rol=rol,
        )
        session.add(usuario)
        session.commit()
        session.refresh(usuario)

        token = create_access_token(usuario.id)

    return {
        "Authorization": f"Bearer {token}"
    }

def test_aislamiento_cv_entre_usuarios(client):
    headers_a = obtener_token(client, "usuarioa@example.com")
    headers_b = obtener_token(client, "usuariob@example.com")

    subida = client.post(
        "/api/v1/cvs",
        headers=headers_a,
        files={
            "archivo": (
                "cv.docx",
                crear_cv_prueba(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )

    assert subida.status_code == 201
    cv_id = subida.json()["cv_id"]

    lista_a = client.get("/api/v1/cvs", headers=headers_a)
    lista_b = client.get("/api/v1/cvs", headers=headers_b)

    assert len(lista_a.json()) == 1
    assert len(lista_b.json()) == 0

    eliminar_b = client.delete(
        f"/api/v1/cvs/{cv_id}",
        headers=headers_b,
    )
    assert eliminar_b.status_code == 404

    lista_a_final = client.get("/api/v1/cvs", headers=headers_a)
    assert len(lista_a_final.json()) == 1

def test_usuario_puede_eliminar_su_propio_cv(client):
    headers = obtener_token(client, "propietario@example.com")

    subida = client.post(
        "/api/v1/cvs",
        headers=headers,
        files={
            "archivo": (
                "cv.docx",
                crear_cv_prueba(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )

    assert subida.status_code == 201
    cv_id = subida.json()["cv_id"]

    eliminacion = client.delete(
        f"/api/v1/cvs/{cv_id}",
        headers=headers,
    )

    assert eliminacion.status_code == 204

    lista = client.get("/api/v1/cvs", headers=headers)
    assert lista.json() == []

def test_cv_autenticado_mantiene_cifrado_y_mapa_reversible(client):
    headers = obtener_token(client, "cifrado@example.com")
    subida = client.post(
        "/api/v1/cvs",
        headers=headers,
        files={
            "archivo": (
                "cv.docx",
                crear_cv_prueba(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )

    assert subida.status_code == 201
    cv_id = subida.json()["cv_id"]
    factory = client.app.state.t05_session_factory
    cipher = Fernet(client.app.state.t05_encryption_key)
    with factory() as session:
        cv = session.get(CV, cv_id)

    assert cv is not None
    assert b"ana@example.test" not in cv.archivo
    assert b"ana@example.test" not in cv.mapa_enmascarado_cifrado
    assert "ana@example.test" not in cv.texto_enmascarado
    original = cipher.decrypt(cv.archivo)
    assert "ana@example.test" in DocumentParser().parse(original, "cv.docx").texto
    assert b"ana@example.test" in cipher.decrypt(cv.mapa_enmascarado_cifrado)


def test_administrador_puede_crear_invitacion(client):
    headers = obtener_token_por_rol(
        client,
        "admin@example.com",
        "administrador",
    )

    response = client.post(
        "/admin/invitaciones",
        headers=headers,
        json={
            "codigo": "NUEVA-INVITACION",
            "usos_maximos": 5,
            "vencimiento": (
                datetime.now(timezone.utc) + timedelta(days=10)
            ).isoformat(),
        },
    )

    assert response.status_code == 201
    assert response.json()["codigo"] == "NUEVA-INVITACION"
    assert response.json()["usos_maximos"] == 5
    assert response.json()["usos_hechos"] == 0


def test_postulante_no_puede_crear_invitacion(client):
    headers = obtener_token_por_rol(
        client,
        "postulante@example.com",
        "postulante",
    )

    response = client.post(
        "/admin/invitaciones",
        headers=headers,
        json={
            "codigo": "INVITACION-BLOQUEADA",
            "usos_maximos": 5,
            "vencimiento": (
                datetime.now(timezone.utc) + timedelta(days=10)
            ).isoformat(),
        },
    )

    assert response.status_code == 403


def test_invitacion_requiere_autenticacion(client):
    response = client.post(
        "/admin/invitaciones",
        json={
            "codigo": "INVITACION-SIN-TOKEN",
            "usos_maximos": 5,
            "vencimiento": (
                datetime.now(timezone.utc) + timedelta(days=10)
            ).isoformat(),
        },
    )

    assert response.status_code == 401


def test_admin_lista_y_revoca_invitaciones_sin_borrar_historial(client):
    headers = obtener_token_por_rol(
        client,
        "admin-lista@example.com",
        "administrador",
    )

    lista = client.get("/admin/invitaciones", headers=headers)
    assert lista.status_code == 200
    invitacion = next(
        item for item in lista.json() if item["codigo"] == "PRUEBA-T05"
    )
    assert invitacion["revocada"] is False

    response = client.delete(
        "/admin/invitaciones/PRUEBA-T05",
        headers=headers,
    )
    assert response.status_code == 204
    assert client.delete(
        "/admin/invitaciones/NO-EXISTE",
        headers=headers,
    ).status_code == 404

    with client.app.state.t05_session_factory() as session:
        invitacion = session.get(CodigoInvitacion, "PRUEBA-T05")
        assert invitacion is not None
        assert invitacion.revocada is True


def test_invitacion_revocada_no_admite_registro(client):
    with client.app.state.t05_session_factory.begin() as session:
        invitacion = session.get(CodigoInvitacion, "PRUEBA-T05")
        invitacion.revocada = True

    response = client.post(
        "/api/v1/auth/registro",
        json={
            "nombre": "Persona de prueba",
            "correo": "revocada@example.com",
            "contrasena": "Password123",
            "codigo_invitacion": "PRUEBA-T05",
        },
    )

    assert response.status_code == 400
    assert "revocado" in response.json()["detail"]


def test_postulante_no_puede_listar_ni_revocar_invitaciones(client):
    headers = obtener_token_por_rol(
        client,
        "postulante-lista@example.com",
        "postulante",
    )

    assert client.get("/admin/invitaciones", headers=headers).status_code == 403
    assert (
        client.delete(
            "/admin/invitaciones/PRUEBA-T05",
            headers=headers,
        ).status_code
        == 403
    )


def test_eliminar_cuenta_borra_recursos_y_revoca_su_token(client):
    headers = obtener_token(client, "eliminar@example.com")
    usuario_id = client.get(
        "/api/v1/auth/me",
        headers=headers,
    ).json()["id"]
    with client.app.state.t05_session_factory.begin() as session:
        session.add(
            CV(
                usuario_id=usuario_id,
                nombre_archivo="cv.docx",
                archivo=b"cifrado",
                texto_enmascarado="[EMAIL_1]",
                mapa_enmascarado_cifrado=b"mapa-cifrado",
                secciones_detectadas=[],
            )
        )

    response = client.delete("/api/v1/auth/cuenta", headers=headers)

    assert response.status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    with client.app.state.t05_session_factory() as session:
        assert session.get(Usuario, usuario_id) is None
        assert session.query(CV).filter_by(usuario_id=usuario_id).count() == 0
