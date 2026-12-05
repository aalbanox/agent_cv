from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator


class InvitationCreateRequest(BaseModel):
    """Datos para crear un código de invitación."""

    codigo: str = Field(..., min_length=4, max_length=128)
    usos_maximos: int = Field(..., gt=0)
    vencimiento: datetime

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo(cls, value: str) -> str:
        codigo = value.strip()

        if not codigo:
            raise ValueError("El código de invitación no puede estar vacío.")

        return codigo

    @field_validator("vencimiento")
    @classmethod
    def validar_vencimiento(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("El vencimiento debe incluir zona horaria.")

        return value


class InvitationResponse(BaseModel):
    """Información pública de un código de invitación."""

    codigo: str
    usos_maximos: int
    usos_hechos: int
    vencimiento: datetime
    revocada: bool

    @field_validator("vencimiento")
    @classmethod
    def en_utc(cls, value: datetime) -> datetime:
        # SQLite devuelve la fecha sin zona; se guarda siempre en UTC.
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)