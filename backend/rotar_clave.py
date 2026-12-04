"""Cambia la clave que cifra los CV y las cartas guardadas.

Pasos, desde ``backend``, con la API detenida y una copia de seguridad de la base:

1. En el entorno, CV_MASK_KEY_ANTERIOR = clave actual y CV_MASK_KEY = clave nueva.
2. ``python rotar_clave.py`` comprueba que todo se puede descifrar.
3. ``python rotar_clave.py --aplicar`` guarda los cambios.
4. Arranca la API con la clave nueva y borra CV_MASK_KEY_ANTERIOR.

Nunca muestra claves ni contenido.
"""
import argparse
import os
import sys

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.orm import Session

from agente_cv.db import models as m
from agente_cv.db.session import database_url, make_engine, session_factory


class RotacionImposible(RuntimeError):
    pass


def rotar(session: Session, anterior: bytes, nueva: bytes) -> dict[str, int]:
    """Vuelve a cifrar en la transacción en curso; quien llama confirma o revierte."""
    if anterior == nueva:
        raise RotacionImposible("La clave nueva es igual a la anterior.")
    claves = MultiFernet([Fernet(nueva), Fernet(anterior)])
    total = {"cvs": 0, "cartas": 0, "cvs_sin_proteccion": 0}
    try:
        for cv in session.scalars(select(m.CV)):
            if cv.mapa_enmascarado_cifrado is None:
                # Perfil anterior al cifrado: la API ya exige volver a cargarlo.
                total["cvs_sin_proteccion"] += 1
                continue
            cv.archivo = claves.rotate(cv.archivo)
            cv.mapa_enmascarado_cifrado = claves.rotate(cv.mapa_enmascarado_cifrado)
            total["cvs"] += 1
        for carta in session.scalars(select(m.CartaPresentacion)):
            carta.texto = claves.rotate(carta.texto.encode("ascii")).decode("ascii")
            total["cartas"] += 1
    except (InvalidToken, UnicodeError):
        raise RotacionImposible(
            "Hay datos que no se descifran con ninguna de las dos claves. No se cambió nada."
        ) from None
    session.flush()
    return total


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rota la clave de cifrado de los CV.")
    parser.add_argument("--aplicar", action="store_true", help="guarda los cambios")
    args = parser.parse_args(argv)
    load_dotenv()
    anterior = os.getenv("CV_MASK_KEY_ANTERIOR", "").encode("ascii")
    nueva = os.getenv("CV_MASK_KEY", "").encode("ascii")
    engine = make_engine(database_url())
    try:
        with session_factory(engine)() as session:
            total = rotar(session, anterior, nueva)
            if args.aplicar:
                session.commit()
            else:
                session.rollback()
    except (RotacionImposible, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    estado = "Aplicado" if args.aplicar else "Simulación (nada guardado)"
    print(
        f"{estado}: {total['cvs']} CV y {total['cartas']} cartas; "
        f"{total['cvs_sin_proteccion']} CV antiguos sin protección omitidos."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
