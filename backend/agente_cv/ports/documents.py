from dataclasses import dataclass
from typing import Protocol, Literal

Formato = Literal['docx', 'pdf']

@dataclass(frozen=True)
class ParsedCV:
    nombre_archivo: str
    texto: str
    secciones_detectadas: tuple[str, ...]

@dataclass(frozen=True)
class ExportedCV:
    contenido: bytes
    nombre_archivo: str
    media_type: str

class ParserPort(Protocol):
    def parse(self, archivo: bytes, nombre_archivo: str) -> ParsedCV: ...

class ExporterPort(Protocol):
    def export(self, texto: str, formato: Formato, *, plantilla: str = 'clasica', idioma: str = 'es') -> ExportedCV: ...
