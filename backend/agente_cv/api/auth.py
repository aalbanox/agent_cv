
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from fastapi.security import OAuth2PasswordRequestForm

from agente_cv.core.auth import get_current_user
from agente_cv.core.security import (
    hash_password,
    verify_password,
    create_access_token,
)
from agente_cv.db.dependencies import get_db
from agente_cv.db.models import Usuario, CodigoInvitacion
from agente_cv.schemas.auth import (
    RegisterRequest,
    LoginRequest,
    AuthResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Autenticación"])


def _auth_response(usuario: Usuario) -> AuthResponse:
    return AuthResponse(
        token=create_access_token(usuario.id),
        usuario=UserResponse(
            id=usuario.id,
            nombre=usuario.nombre,
            email=usuario.correo,
            rol=usuario.rol,
        ),
    )


@router.post(
    "/registro",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
):
    """Registra un usuario postulante con un código de invitación válido."""

    # Verificar si el correo ya está registrado.
    usuario_existente = db.scalar(
        select(Usuario).where(Usuario.correo == data.correo)
    )

    if usuario_existente:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El correo electrónico ya está registrado.",
        )

    # Buscar y bloquear el código de invitación.
    invitacion = db.scalar(
        select(CodigoInvitacion)
        .where(CodigoInvitacion.codigo == data.codigo_invitacion.strip())
        .with_for_update()
    )

    if invitacion is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código de invitación no existe.",
        )

    # Comprobar vencimiento.
    vencimiento = invitacion.vencimiento

    if vencimiento.tzinfo is None:
        vencimiento = vencimiento.replace(tzinfo=timezone.utc)

    if vencimiento <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código de invitación ha vencido.",
        )

    # Comprobar el límite de usos.
    if invitacion.usos_hechos >= invitacion.usos_maximos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código de invitación ya no tiene usos disponibles.",
        )

    # Crear el usuario y consumir un uso de la invitación.
    usuario = Usuario(
        nombre=data.nombre,
        correo=data.correo,
        hash_contrasena=hash_password(data.contrasena),
        rol="postulante",
        codigo_invitacion=invitacion.codigo,
    )

    invitacion.usos_hechos += 1
    db.add(usuario)

    try:
        db.flush()
        response = _auth_response(usuario)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se pudo registrar el usuario. Verifica los datos.",
        ) from None
    except RuntimeError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Autenticación no configurada.",
        ) from None

    return response


@router.post("/login", response_model=AuthResponse)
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

    return _auth_response(usuario)
@router.post("/token")
def login_oauth2(
    data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    usuario = db.scalar(
        select(Usuario).where(Usuario.correo == data.username.lower().strip())
    )

    if (
        usuario is None
        or not verify_password(data.password, usuario.hash_contrasena)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos.",
        )

    return {
        "access_token": create_access_token(usuario.id),
        "token_type": "bearer",
    }

@router.get("/me", response_model=UserResponse)
def get_me(
    usuario: Usuario = Depends(get_current_user),
):
    return UserResponse(
        id=usuario.id,
        nombre=usuario.nombre,
        email=usuario.correo,
        rol=usuario.rol,
    )
