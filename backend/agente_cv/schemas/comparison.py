from typing import Literal
from pydantic import BaseModel, Field, field_validator
from agente_cv.schemas.analysis import CVAnalizado, OfertaAnalizada, TipoRequisito

PrioridadBrecha = Literal["alta", "media", "baja"]


class ComparacionInput(BaseModel):
    """Entrada del comparador de requisitos y brechas (contrato T02 para T11)."""

    cv: CVAnalizado
    oferta: OfertaAnalizada


class RequisitoEvaluado(BaseModel):
    """Resultado de comparar un requisito de oferta frente al CV."""

    tipo: TipoRequisito
    termino: str = Field(..., min_length=1)
    cumple: bool
    evidencia_cv: str | None = None


class BrechaDetectada(BaseModel):
    """Brecha identificada entre la oferta y el CV."""

    requisito_faltante: str = Field(..., min_length=1)
    seccion_sugerida: str = Field(..., min_length=1, max_length=255)
    prioridad: PrioridadBrecha = "media"

    @field_validator("requisito_faltante", "seccion_sugerida")
    @classmethod
    def validar_no_vacio(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El campo de brecha no puede estar vacío.")
        return cleaned


class ResultadoComparacion(BaseModel):
    """Salida estructurada del comparador con reglas fijas (RN09)."""

    requisitos_evaluados: list[RequisitoEvaluado] = Field(default_factory=list)
    brechas: list[BrechaDetectada] = Field(default_factory=list)
    puntaje_inicial: int = Field(..., ge=0, le=100)
    preguntas_aclaratorias: list[str] = Field(default_factory=list)
