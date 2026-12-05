from io import BytesIO
from pathlib import PurePath
import re
import unicodedata
from zipfile import ZipFile
from docx import Document
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph
from pypdf import PdfReader
from agente_cv.ports.documents import ParsedCV

MAX_BYTES = 5 * 1024 * 1024
MAX_UNCOMPRESSED = 40 * 1024 * 1024
MAX_PAGES = 100
MAX_TEXT = 300_000

class InvalidCV(ValueError):
    """Entrada no admitida; el API puede responder 400 o 413."""

HEADINGS = {
    'perfil': {'perfil', 'perfil profesional', 'resumen', 'sobre mi', 'objetivo', 'summary', 'professional summary', 'profile'},
    'experiencia': {'experiencia', 'experiencia laboral', 'experiencia profesional', 'experience', 'work experience'},
    'educacion': {'educacion', 'formacion', 'formacion academica', 'estudios', 'education'},
    'habilidades': {'habilidades', 'competencias', 'habilidades tecnicas', 'skills', 'technical skills', 'tecnologias'},
    'proyectos': {'proyectos', 'projects', 'proyectos personales', 'proyectos academicos'},
    'idiomas': {'idiomas', 'languages'},
    'certificaciones': {'certificaciones', 'certificados', 'certifications', 'cursos'},
    'logros': {'logros', 'achievements', 'premios'},
    'contacto': {'contacto', 'contact', 'datos personales'},
}

def detect_sections(texto: str) -> tuple[str, ...]:
    found = []
    for line in texto.splitlines():
        plain = ''.join(c for c in unicodedata.normalize('NFD', line.casefold()) if not unicodedata.combining(c))
        plain = re.sub(r'^[\s•#\-]+|[\s:]+$', '', plain)
        for key, labels in HEADINGS.items():
            if plain in labels and key not in found:
                found.append(key)
    return tuple(found)

def _bloques_docx(doc):
    for item in doc.iter_inner_content():
        if isinstance(item, Paragraph):
            yield item.text
        elif isinstance(item, Table):
            for fila in item._tbl.tr_lst:
                # Solo las celdas escritas: `row.cells` repite cada celda combinada
                # tantas veces como declare el archivo, sin tope.
                yield ' | '.join(_Cell(celda, item).text for celda in fila.tc_lst)

def _limitar(bloques):
    """Deja de leer en cuanto el documento supera el texto admitido."""
    partes, total = [], 0
    for bloque in bloques:
        total += len(bloque) + 1
        if total > MAX_TEXT + 1:
            raise InvalidCV('El documento supera el límite de texto.')
        partes.append(bloque)
    return partes

class DocumentParser:
    def parse(self, archivo: bytes, nombre_archivo: str) -> ParsedCV:
        if not archivo or len(archivo) > MAX_BYTES:
            raise InvalidCV('El CV debe tener entre 1 byte y 5 MB.')
        nombre = PurePath(nombre_archivo.replace('\\', '/')).name
        ext = PurePath(nombre).suffix.lower()
        try:
            if ext == '.pdf' and archivo.startswith(b'%PDF-'):
                pdf = PdfReader(BytesIO(archivo))
                if pdf.is_encrypted or len(pdf.pages) > MAX_PAGES:
                    raise InvalidCV('PDF protegido o con demasiadas páginas.')
                parts = _limitar(p.extract_text() or '' for p in pdf.pages)
            elif ext == '.docx' and archivo.startswith(b'PK'):
                with ZipFile(BytesIO(archivo)) as z:
                    if len(z.infolist()) > 2000 or sum(i.file_size for i in z.infolist()) > MAX_UNCOMPRESSED:
                        raise InvalidCV('DOCX demasiado complejo.')
                    if not {'[Content_Types].xml', 'word/document.xml'} <= set(z.namelist()):
                        raise InvalidCV('El archivo no es un DOCX válido.')
                parts = _limitar(_bloques_docx(Document(BytesIO(archivo))))
            else:
                raise InvalidCV('Solo se admiten archivos PDF o DOCX válidos.')
        except InvalidCV:
            raise
        except Exception:
            raise InvalidCV('No se pudo leer el documento.') from None
        texto = '\n'.join(parts).strip()
        if not texto or not any(c.isalnum() for c in texto):
            raise InvalidCV('El CV no contiene texto extraíble. No se aplica OCR.')
        return ParsedCV(nombre, texto, detect_sections(texto))
