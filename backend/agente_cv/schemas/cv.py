
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CVResponse(BaseModel):
    """Información pública de un CV registrado."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    nombre_archivo: str
    secciones_detectadas: list[str]
    fecha: datetime
