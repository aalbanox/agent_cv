import sys

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

import bootstrap_admin
from agente_cv.db.models import Base, CodigoInvitacion, Usuario
from bootstrap_admin import promote_registered_user


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield db
    engine.dispose()


def add_user(session, email, role="postulante"):
    user = Usuario(
        nombre="Persona local",
        correo=email,
        hash_contrasena="test-hash",
        rol=role,
    )
    session.add(user)
    session.commit()
    return user


def test_promotes_an_existing_local_user_without_changing_credentials(session):
    user = add_user(session, "person@example.test")
    existing_hash = user.hash_contrasena

    promoted = promote_registered_user(session, " PERSON@EXAMPLE.TEST ")

    assert promoted is True
    assert session.scalar(
        select(Usuario).where(Usuario.correo == "person@example.test")
    ).rol == "administrador"
    assert user.hash_contrasena == existing_hash


def test_does_not_promote_a_second_administrator(session):
    add_user(session, "admin@example.test", "administrador")
    add_user(session, "person@example.test")

    with pytest.raises(ValueError, match="Ya existe un administrador"):
        promote_registered_user(session, "person@example.test")

    assert session.scalar(
        select(Usuario).where(Usuario.correo == "person@example.test")
    ).rol == "postulante"


def test_requires_an_existing_user(session):
    with pytest.raises(LookupError, match="No existe una cuenta registrada"):
        promote_registered_user(session, "missing@example.test")


def test_creates_one_invitation_only_while_there_is_no_administrator(session):
    codigo = bootstrap_admin.crear_primera_invitacion(session)

    invitacion = session.get(CodigoInvitacion, codigo)
    assert invitacion.usos_maximos == 1 and invitacion.usos_hechos == 0

    add_user(session, "admin@example.test", "administrador")
    with pytest.raises(ValueError, match="Ya existe un administrador"):
        bootstrap_admin.crear_primera_invitacion(session)


def test_cli_cancels_without_exact_email_confirmation(monkeypatch, session):
    user = add_user(session, "person@example.test")
    monkeypatch.setattr(bootstrap_admin, "load_dotenv", lambda path: None)
    monkeypatch.setattr(
        bootstrap_admin,
        "get_session_factory",
        lambda: lambda: session,
    )
    monkeypatch.setattr(sys, "argv", ["bootstrap_admin.py", user.correo])
    monkeypatch.setattr("builtins.input", lambda _: "other@example.test")

    assert bootstrap_admin.main() == 1
    assert user.rol == "postulante"
