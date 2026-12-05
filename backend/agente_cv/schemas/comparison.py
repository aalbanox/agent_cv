from typing import Literal
from pydantic import BaseModel, Field, field_validator
from agente_cv.schemas.analysis import CVAnalizado, OfertaAnalizada, TipoRequisito

PrioridadBrecha = Literal["alta", "media", "baja"]
DimensionComparacion = Literal["requisito", "nivel_experiencia", "formacion"]


class ComparacionInput(BaseModel):
    """Entrada del comparador de requisitos y brechas (contrato T02 para T11)."""

    cv: CVAnalizado
    oferta: OfertaAnalizada


class RequisitoEvaluado(BaseModel):
    """Resultado de comparar un requisito de oferta frente al CV.

    Un puntaje nulo indica que la evidencia explícita no permite decidir.
    """

    tipo: TipoRequisito
    termino: str = Field(..., min_length=1)
    dimension: DimensionComparacion = Field(
        default="requisito",
        description="Dimensión utilizada para ponderar el requisito.",
    )
    cumple: bool | None = Field(
        description=(
            "True si obtiene 100; false si se determinó un puntaje menor; "
            "null si falta evidencia para decidir."
        )
    )
    puntaje: int | None = Field(
        default=None,
        ge=0,
        le=100,
        description="Puntaje del requisito (0, 50, 100 o null si es indeterminado).",
    )
    evidencia_cv: str | None = None
    terminos_hallados: list[str] = Field(default_factory=list)
    terminos_sin_mencion: list[str] = Field(default_factory=list)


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
    """Salida estructurada del comparador con reglas fijas (RN09).

    El puntaje general es nulo si algún criterio aplicable es indeterminado.
    """

    requisitos_evaluados: list[RequisitoEvaluado] = Field(default_factory=list)
    brechas: list[BrechaDetectada] = Field(default_factory=list)
    puntaje_inicial: int | None = Field(
        default=None,
        ge=0,
        le=100,
        description="Nulo mientras haya criterios aplicables indeterminados.",
    )
    preguntas_aclaratorias: list[str] = Field(
        default_factory=list,
        description="Preguntas necesarias para resolver requisitos indeterminados.",
    )
