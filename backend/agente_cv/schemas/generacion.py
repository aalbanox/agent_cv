"""Contratos de la carta de presentación y del simulador de entrevista."""
from pydantic import BaseModel, Field


class ParrafoCarta(BaseModel):
    texto: str = Field(..., min_length=1, max_length=1500)
    citas: list[str] = Field(default_factory=list, max_length=8)


class CartaGenerada(BaseModel):
    parrafos: list[ParrafoCarta] = Field(default_factory=list, max_length=4)


class PreguntaGenerada(BaseModel):
    texto: str = Field(..., min_length=1, max_length=500)
    brecha: str | None = None
    cita: str | None = None


class EntrevistaGenerada(BaseModel):
    preguntas: list[PreguntaGenerada] = Field(default_factory=list, max_length=5)


class ComentarioGenerado(BaseModel):
    pregunta_id: str
    fortaleza: str = Field(..., min_length=1, max_length=800)
    mejora: str = Field(..., min_length=1, max_length=800)


class RetroalimentacionGenerada(BaseModel):
    comentarios: list[ComentarioGenerado] = Field(default_factory=list, max_length=5)
