
import os
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash


password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Genera un hash seguro de la contraseña."""
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Verifica una contraseña contra su hash."""
    return password_hash.verify(password, hashed_password)


def create_access_token(
    subject: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Genera un token JWT para el usuario."""
    secret = os.getenv("JWT_SECRET_KEY")

    if not secret or secret == "CAMBIAR_POR_UN_SECRETO_ALEATORIO":
        raise RuntimeError("JWT_SECRET_KEY no está configurada de forma segura.")

    algorithm = "HS256"
    minutes = int(os.getenv("JWT_ACCESS_TOKEN_MINUTES", "30"))

    expiration = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=minutes)
    )

    payload = {
        "sub": str(subject),
        "exp": expiration,
    }

    return jwt.encode(payload, secret, algorithm=algorithm)


def decode_access_token(token: str) -> dict:
    """Valida el JWT y devuelve sus datos."""
    secret = os.getenv("JWT_SECRET_KEY")

    if not secret or secret == "CAMBIAR_POR_UN_SECRETO_ALEATORIO":
        raise RuntimeError("JWT_SECRET_KEY no está configurada de forma segura.")

    algorithm = "HS256"

    payload = jwt.decode(
        token,
        secret,
        algorithms=[algorithm],
    )

    if not payload.get("sub"):
        raise jwt.InvalidTokenError("El token no contiene un usuario.")

    return payload
