from typing import Literal
from pydantic import BaseModel, Field, field_validator

TipoRequisito = Literal["obligatorio", "deseable"]
IdiomaDocumento = Literal["es", "en"]
OrigenOferta = Literal["texto", "enlace"]


class OfertaInput(BaseModel):
    """Entrada del analizador de ofertas laborales."""

    texto: str = Field(..., min_length=1)
    origen: OrigenOferta = "texto"
    enlace: str | None = None

    @field_validator("texto")
    @classmethod
    def validar_texto(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El texto de la oferta no puede estar vacío.")
        return cleaned


class RequisitoExtraido(BaseModel):
    """Requisito extraído de la oferta laboral."""

    tipo: TipoRequisito
    termino: str = Field(..., min_length=1)
    categoria: str = Field(default="general", min_length=1)

    @field_validator("termino", "categoria")
    @classmethod
    def limpiar_texto(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El campo no puede estar vacío.")
        return cleaned


class OfertaAnalizada(BaseModel):
    """Salida estructurada del analizador de ofertas (T07)."""

    puesto: str = Field(default="", max_length=255)
    empresa: str = Field(default="", max_length=255)
    idioma_oferta: IdiomaDocumento = "es"
    requisitos: list[RequisitoExtraido] = Field(default_factory=list)
    palabras_clave_ats: list[str] = Field(default_factory=list)
    responsabilidades_clave: list[str] = Field(default_factory=list)

    @field_validator("puesto", "empresa")
    @classmethod
    def limpiar_cabecera(cls, value: str) -> str:
        return value.strip()

    @field_validator("palabras_clave_ats", "responsabilidades_clave")
    @classmethod
    def limpiar_listas(cls, values: list[str]) -> list[str]:
        return [item.strip() for item in values if item and item.strip()]


class CVAnalisisInput(BaseModel):
    """Entrada del analizador de CV usando texto previamente enmascarado."""

    texto_enmascarado: str = Field(..., min_length=1)
    secciones_detectadas: list[str] = Field(default_factory=list)

    @field_validator("texto_enmascarado")
    @classmethod
    def validar_cv(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El texto enmascarado del CV no puede estar vacío.")
        return cleaned


class SeccionCV(BaseModel):
    """Sección estructurada extraída del CV."""

    nombre: str = Field(..., min_length=1)
    titulo_original: str = ""
    contenido: str = Field(..., min_length=1)
    elementos: list[str] = Field(default_factory=list)

    @field_validator("nombre", "contenido")
    @classmethod
    def validar_requeridos(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("La sección requiere nombre y contenido.")
        return cleaned

    @field_validator("elementos")
    @classmethod
    def limpiar_elementos(cls, values: list[str]) -> list[str]:
        return [item.strip() for item in values if item and item.strip()]


class CVAnalizado(BaseModel):
    """Salida estructurada del analizador de CV (T07)."""

    perfil_resumido: str = ""
    secciones: list[SeccionCV] = Field(default_factory=list)
    habilidades_detectadas: list[str] = Field(default_factory=list)
    experiencias_clave: list[str] = Field(default_factory=list)
    idiomas_detectados: list[str] = Field(default_factory=list)
    evidencias_verificables: list[str] = Field(default_factory=list)

    @field_validator(
        "habilidades_detectadas",
        "experiencias_clave",
        "idiomas_detectados",
        "evidencias_verificables",
    )
    @classmethod
    def limpiar_listas(cls, values: list[str]) -> list[str]:
        return [item.strip() for item in values if item and item.strip()]
