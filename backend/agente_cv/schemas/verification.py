from typing import Annotated, Literal
from pydantic import BaseModel, Field, field_validator
from agente_cv.schemas.analysis import CVAnalizado
from agente_cv.schemas.rewriting import CambioPropuesto, ModoRigor, RespuestaAclaratoria

NivelFidelidad = Annotated[int, Field(ge=0, le=3)]
EstadoCambioVerificado = Literal["propuesto", "bloqueado"]
MAX_REINTENTOS_VERIFICADOR = 2


class EvaluacionFidelidadLLM(BaseModel):
    """Veredicto estructurado emitido por el LLM verificador (niveles 0..3)."""

    nivel_fidelidad: NivelFidelidad
    es_fiel: bool
    razon: str = Field(..., min_length=1)
    afirmaciones_no_respaldadas: list[str] = Field(default_factory=list)
    sugerencia_correccion: str | None = None

    @field_validator("razon")
    @classmethod
    def limpiar_razon(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("La razón de verificación no puede estar vacía.")
        return cleaned


class CambioVerificado(BaseModel):
    """Cambio tras pasar por el verificador y el flujo de reintentos (T13)."""

    seccion: str = Field(..., min_length=1, max_length=255)
    texto_original: str = Field(..., min_length=1)
    texto_propuesto: str = Field(..., min_length=1)
    fuente: str = Field(..., min_length=1)
    motivo: str = ""
    nivel_fidelidad: NivelFidelidad
    reintentos: int = Field(default=0, ge=0, le=MAX_REINTENTOS_VERIFICADOR)
    estado: EstadoCambioVerificado
    razon_verificacion: str = ""
    afirmaciones_no_respaldadas: list[str] = Field(default_factory=list)


class VerificacionInput(BaseModel):
    """Entrada del subagente verificador (T13)."""

    texto_enmascarado: str = Field(..., min_length=1)
    cv_analizado: CVAnalizado
    cambios: list[CambioPropuesto] = Field(default_factory=list)
    respuestas_usuario: list[RespuestaAclaratoria] = Field(default_factory=list)
    rigor: ModoRigor = "moderado"


class ResultadoVerificacion(BaseModel):
    """Resultado consolidado de la verificación de cambios (T13)."""

    cambios: list[CambioVerificado] = Field(default_factory=list)
    total_propuestos: int = 0
    total_bloqueados: int = 0
    total_reintentos: int = 0
