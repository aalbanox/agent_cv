"""Validaciones de catálogo y plantillas (N1/N2), sin migraciones nuevas."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from agente_cv.adapters.parser import HEADINGS
from agente_cv.schemas.options import NivelPuesto


class CarreraEntrada(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    nombre: str = Field(min_length=1, max_length=255)
    palabras_clave: list[str] = Field(default_factory=list, max_length=50)
    competencias: list[str] = Field(default_factory=list, max_length=50)
    activa: bool = True

    @field_validator('palabras_clave', 'competencias')
    @classmethod
    def validar_lista(cls, valores):
        vistos = set()
        salida = []
        for valor in valores:
            valor = valor.strip()
            if not valor or len(valor) > 120 or any(c in valor for c in '\r\n'):
                raise ValueError('Cada término debe contener entre 1 y 120 caracteres en una línea.')
            if valor.casefold() in vistos:
                raise ValueError('No se admiten términos repetidos.')
            vistos.add(valor.casefold())
            salida.append(valor)
        return salida


class CarreraSalida(CarreraEntrada):
    model_config = ConfigDict(from_attributes=True)
    id: str


class PlantillaEntrada(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    nombre: str = Field(min_length=1, max_length=255)
    carrera: str = Field(min_length=1, max_length=255)
    nivel: NivelPuesto = 'sin_especificar'
    clave_exportador: Literal['clasica', 'moderna', 'compacta'] = 'clasica'
    orden_secciones: list[str] = Field(default_factory=list, max_length=len(HEADINGS))

    @field_validator('orden_secciones')
    @classmethod
    def validar_orden(cls, orden):
        if len(set(orden)) != len(orden) or any(s not in HEADINGS for s in orden):
            raise ValueError('Usa nombres de sección reconocidos, sin repetirlos.')
        return orden


class PlantillaSalida(PlantillaEntrada):
    model_config = ConfigDict(from_attributes=True)
    id: str
    compatible_ats: bool
