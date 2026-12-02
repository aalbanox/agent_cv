
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    """Datos necesarios para registrar un usuario."""

    correo: str = Field(..., min_length=5, max_length=320)
    contrasena: str = Field(..., min_length=8, max_length=128)
    codigo_invitacion: str = Field(..., min_length=1, max_length=128)

    @field_validator("correo")
    @classmethod
    def normalizar_correo(cls, value: str) -> str:
        correo = value.strip().lower()

        if "@" not in correo or "." not in correo.split("@")[-1]:
            raise ValueError("El correo electrónico no es válido.")

        return correo


class LoginRequest(BaseModel):
    """Credenciales para iniciar sesión."""

    correo: str = Field(..., min_length=5, max_length=320)
    contrasena: str = Field(..., min_length=1, max_length=128)

    @field_validator("correo")
    @classmethod
    def normalizar_correo(cls, value: str) -> str:
        correo = value.strip().lower()

        if "@" not in correo or "." not in correo.split("@")[-1]:
            raise ValueError("El correo electrónico no es válido.")

        return correo


class TokenResponse(BaseModel):
    """Respuesta de autenticación."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"


class UserResponse(BaseModel):
    """Información pública del usuario autenticado."""

    id: str
    correo: str
    rol: Literal["postulante", "admin"]
    fecha_creacion: datetime
