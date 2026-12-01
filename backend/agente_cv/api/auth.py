
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from agente_cv.core.auth import get_current_user
from agente_cv.core.security import (
    hash_password,
    verify_password,
    create_access_token,
)
from agente_cv.db.dependencies import get_db
from agente_cv.db.models import Usuario
from agente_cv.schemas.auth import (
    RegisterRequest,
    LoginRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
):
    """Registra un nuevo usuario postulante."""

    usuario = Usuario(
        correo=data.correo,
        hash_contrasena=hash_password(data.contrasena),
        rol="postulante",
    )

    db.add(usuario)

    try:
        db.commit()
        db.refresh(usuario)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El correo electrónico ya está registrado.",
        )

    return usuario


@router.post("/login", response_model=TokenResponse)
def login(
    data: LoginRequest,
    db: Session = Depends(get_db),
):
    """Autentica al usuario y genera un JWT."""

    usuario = db.scalar(
        select(Usuario).where(Usuario.correo == data.correo)
    )

    if (
        usuario is None
        or not verify_password(
            data.contrasena,
            usuario.hash_contrasena,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(usuario.id)

    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserResponse)
def get_me(
    usuario: Usuario = Depends(get_current_user),
):
    """Devuelve los datos públicos del usuario autenticado."""

    return usuario
