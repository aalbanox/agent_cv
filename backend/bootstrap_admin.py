"""Promote the first registered local SQLite user to administrator."""
import argparse
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from agente_cv.db.dependencies import get_session_factory
from agente_cv.db.models import Usuario


def promote_registered_user(session: Session, email: str) -> bool:
    if session.get_bind().dialect.name != "sqlite":
        raise ValueError("Este comando solo permite preparar la base SQLite local.")

    normalized_email = email.strip().lower()
    if not normalized_email:
        raise ValueError("Indica el correo de una cuenta ya registrada.")

    user = session.scalar(select(Usuario).where(Usuario.correo == normalized_email))
    if user is None:
        raise LookupError("No existe una cuenta registrada con ese correo.")
    if user.rol == "administrador":
        return False

    admin_exists = session.scalar(
        select(Usuario.id).where(Usuario.rol == "administrador").limit(1)
    )
    if admin_exists is not None:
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
        description="Promueve la primera cuenta registrada en la SQLite local."
    )
    parser.add_argument("email", help="Correo de una cuenta postulante ya registrada")
    args = parser.parse_args()

    load_dotenv(Path(__file__).resolve().with_name(".env"))
    session_factory = get_session_factory()

    with session_factory() as session:
        if session.get_bind().dialect.name != "sqlite":
            parser.error("Este comando solo puede ejecutarse con SQLite local.")

        email = args.email.strip().lower()
        user = session.scalar(select(Usuario).where(Usuario.correo == email))
        if user is None:
            parser.error("Registra primero esa cuenta con una invitación válida.")
        if user.rol == "administrador":
            print("La cuenta ya tiene rol de administrador.")
            return 0

        print(
            f"Se cambiará a administrador la cuenta local {user.correo}. "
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
            print(f"{email} ahora es administrador local.")
        else:
            print("La cuenta ya tenía rol de administrador.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
