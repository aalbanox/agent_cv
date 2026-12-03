from typing import Literal
from pydantic import BaseModel, Field, field_validator
from agente_cv.schemas.analysis import CVAnalizado, IdiomaDocumento, OfertaAnalizada
from agente_cv.schemas.comparison import BrechaDetectada

LongitudCV = Literal["corta", "original", "detallada"]
ModoRigor = Literal["moderado", "estricto"]


class RespuestaAclaratoria(BaseModel):
    """Respuesta proporcionada por el postulante ante una brecha o pregunta."""

    pregunta: str = Field(..., min_length=1)
    respuesta: str = Field(..., min_length=1)

    @field_validator("pregunta", "respuesta")
    @classmethod
    def limpiar_texto(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("La pregunta y la respuesta no pueden estar vacías.")
        return cleaned


class ReescrituraInput(BaseModel):
    """Entrada del subagente reescritor por sección (T12)."""

    texto_enmascarado: str = Field(..., min_length=1)
    cv_analizado: CVAnalizado
    oferta_analizada: OfertaAnalizada
    brechas: list[BrechaDetectada] = Field(default_factory=list)
    respuestas_usuario: list[RespuestaAclaratoria] = Field(default_factory=list)
    idioma: IdiomaDocumento = "es"
    longitud: LongitudCV = "original"
    rigor: ModoRigor = "moderado"
    tono: str = "neutro"
    enfasis: str = "equilibrado"
    nivel_puesto: str = "sin_especificar"
    guia_carrera: str = ""

    @field_validator("texto_enmascarado")
    @classmethod
    def validar_texto(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("El texto enmascarado del CV no puede estar vacío.")
        return value


class CambioPropuesto(BaseModel):
    """Propuesta de cambio en una sección con trazabilidad obligatoria de su fuente."""

    seccion: str = Field(..., min_length=1, max_length=255)
    texto_original: str = Field(..., min_length=1)
    texto_propuesto: str = Field(..., min_length=1)
    fuente: str = Field(..., min_length=1)
    motivo: str = Field(default="", max_length=500)

    @field_validator("seccion", "fuente")
    @classmethod
    def validar_no_vacio(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("La sección y la fuente del cambio son obligatorias.")
        return cleaned

    @field_validator("texto_original", "texto_propuesto")
    @classmethod
    def validar_fragmento(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("El fragmento original y el propuesto no pueden estar vacíos.")
        return value


class ReescrituraSeccionOutput(BaseModel):
    """Salida estructurada esperada del LLM al reescribir una sección."""

    cambios: list[CambioPropuesto] = Field(default_factory=list)


class ResultadoReescritura(BaseModel):
    """Resultado consolidado de reescritura por secciones (T12)."""

    cambios: list[CambioPropuesto] = Field(default_factory=list)
    advertencias: list[str] = Field(default_factory=list)
