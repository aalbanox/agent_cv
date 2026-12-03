"""Opciones de personalización de una adaptación (RF21, RF22, RN18)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

from agente_cv.schemas.analysis import IdiomaDocumento
from agente_cv.schemas.rewriting import LongitudCV, ModoRigor

TonoCV = Literal["neutro", "formal", "directo"]
EnfasisCV = Literal["equilibrado", "experiencia", "habilidades", "proyectos", "formacion"]
NivelPuesto = Literal["sin_especificar", "practicante", "junior", "semi_senior", "senior"]


class OpcionesAdaptacion(BaseModel):
    """`rigor` y `longitud` se hacen cumplir; el resto orienta al reescritor."""

    model_config = ConfigDict(extra="ignore")

    rigor: ModoRigor = "moderado"
    idioma: IdiomaDocumento = "es"
    longitud: LongitudCV = "original"
    tono: TonoCV = "neutro"
    enfasis: EnfasisCV = "equilibrado"
    nivel_puesto: NivelPuesto = "sin_especificar"
