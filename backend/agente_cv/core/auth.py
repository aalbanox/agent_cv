
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
import jwt

from collections.abc import Callable
from agente_cv.core.security import decode_access_token
from agente_cv.db.dependencies import get_db
from agente_cv.db.models import Usuario

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login"
)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    """Obtiene el usuario autenticado mediante JWT."""

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudieron validar las credenciales.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")

        if not user_id:
            raise credentials_exception

    except jwt.InvalidTokenError:
        raise credentials_exception
    usuario = db.scalar(
        select(Usuario).where(Usuario.id == user_id)
    )

    if usuario is None:
        raise credentials_exception
    # Libera la conexión: una respuesta en vivo no debe retenerla durante minutos.
    db.commit()

    return usuario

def require_role(*allowed_roles: str) -> Callable:
    """Restringe el acceso a usuarios con roles autorizados."""

    def role_checker(
        usuario: Usuario = Depends(get_current_user),
    ) -> Usuario:
        if usuario.rol not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permisos para realizar esta acción.",
            )
        return usuario

    return role_checker