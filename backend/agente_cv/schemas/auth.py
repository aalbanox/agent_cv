
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=255)

    correo: str = Field(..., min_length=5, max_length=320)
    contrasena: str = Field(..., min_length=8, max_length=128)
    codigo_invitacion: str = Field(..., min_length=1, max_length=128)

    @field_validator("nombre")
    @classmethod
    def normalizar_nombre(cls, value: str) -> str:
        nombre = value.strip()
        if not nombre:
            raise ValueError("El nombre es obligatorio.")
        return nombre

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


class UserResponse(BaseModel):
    id: str
    nombre: str
    email: str
    rol: Literal["postulante", "administrador"]


class AuthResponse(BaseModel):
    token: str
    token_type: Literal["bearer"] = "bearer"
    usuario: UserResponse
