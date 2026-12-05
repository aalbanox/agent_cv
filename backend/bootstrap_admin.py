"""Prepara una instalación sin administrador (SQLite local o PostgreSQL).

1. ``python bootstrap_admin.py --invitacion`` crea un código de un solo uso.
2. Registra tu cuenta en la aplicación con ese código.
3. ``python bootstrap_admin.py tu@correo`` la convierte en administradora.

Ambos pasos se rechazan en cuanto existe un administrador.
"""
import argparse
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from agente_cv.db.dependencies import get_session_factory
from agente_cv.db.models import CodigoInvitacion, Usuario


def _hay_administrador(session: Session) -> bool:
    consulta = select(Usuario.id).where(Usuario.rol == "administrador").limit(1)
    return session.scalar(consulta) is not None


def crear_primera_invitacion(session: Session) -> str:
    if _hay_administrador(session):
        raise ValueError("Ya existe un administrador. Usa su cuenta para gestionar invitaciones.")
    codigo = "AGCV-" + secrets.token_hex(16).upper()
    session.add(
        CodigoInvitacion(
            codigo=codigo,
            usos_maximos=1,
            usos_hechos=0,
            vencimiento=datetime.now(timezone.utc) + timedelta(days=7),
        )
    )
    session.commit()
    return codigo


def promote_registered_user(session: Session, email: str) -> bool:
    normalized_email = email.strip().lower()
    if not normalized_email:
        raise ValueError("Indica el correo de una cuenta ya registrada.")

    user = session.scalar(select(Usuario).where(Usuario.correo == normalized_email))
    if user is None:
        raise LookupError("No existe una cuenta registrada con ese correo.")
    if user.rol == "administrador":
        return False

    if _hay_administrador(session):
        raise ValueError(
            "Ya existe un administrador. Usa su cuenta para gestionar invitaciones."
        )

    user.rol = "administrador"
    try:
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise
    return True


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Crea la primera invitación o promueve la primera cuenta."
    )
    parser.add_argument("email", nargs="?", help="Correo de una cuenta ya registrada")
    parser.add_argument(
        "--invitacion", action="store_true", help="crea el primer código de invitación"
    )
    args = parser.parse_args()

    load_dotenv(Path(__file__).resolve().with_name(".env"))
    session_factory = get_session_factory()

    if args.invitacion == bool(args.email):
        parser.error("Indica un correo o usa --invitacion.")

    with session_factory() as session:
        if args.invitacion:
            try:
                codigo = crear_primera_invitacion(session)
            except ValueError as error:
                parser.error(str(error))
            print(f"Código de invitación (un uso, 7 días): {codigo}")
            return 0

        email = args.email.strip().lower()
        user = session.scalar(select(Usuario).where(Usuario.correo == email))
        if user is None:
            parser.error("Registra primero esa cuenta con una invitación válida.")
        if user.rol == "administrador":
            print("La cuenta ya tiene rol de administrador.")
            return 0

        print(
            f"Se cambiará a administrador la cuenta {user.correo}. "
            "Confirma que pertenece a la persona responsable."
        )
        confirmation = input("Escribe el correo exacto para confirmar: ").strip().lower()
        if confirmation != email:
            print("Operación cancelada; no se modificó la cuenta.")
            return 1

        try:
            promoted = promote_registered_user(session, email)
        except (LookupError, ValueError) as error:
            parser.error(str(error))

        if promoted:
            print(f"{email} ahora es administrador.")
        else:
            print("La cuenta ya tenía rol de administrador.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
