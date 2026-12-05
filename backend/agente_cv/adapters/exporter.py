from dataclasses import dataclass
from html import escape
from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from agente_cv.adapters.maquetado import Bloque, estructurar
from agente_cv.ports.documents import ExportedCV, Formato


@dataclass(frozen=True)
class Plantilla:
    fuente: str
    negrita: str
    fuente_docx: str
    cuerpo: float
    nombre: float
    titulo: float
    centrada: bool
    color: str
    margen: int
    aire: float


# Plantillas lineales, sin tablas ni imágenes (RN14). No traduce ni inventa datos.
TEMPLATES = {
    # Estilo de las guías universitarias: serif, cabecera centrada y reglas finas.
    'clasica': Plantilla('Times-Roman', 'Times-Bold', 'Times New Roman', 10.5, 18, 11.5, True, '#000000', 50, 1.0),
    'moderna': Plantilla('Helvetica', 'Helvetica-Bold', 'Calibri', 10, 20, 11.5, False, '#41358f', 48, 1.0),
    'compacta': Plantilla('Helvetica', 'Helvetica-Bold', 'Arial', 9, 15, 10, False, '#000000', 36, 0.55),
}


def _partes(bloque: Bloque) -> tuple[str, str]:
    """Separa el comienzo que va en negrita: el cargo o la etiqueta de una viñeta."""
    texto = bloque.texto
    if bloque.tipo == 'entrada':
        corte = texto.find(' | ')
        corte = len(texto) if corte < 0 else corte
        return texto[:corte], texto[corte:]
    if bloque.tipo == 'vineta':
        etiqueta, dos_puntos, resto = texto.partition(': ')
        if dos_puntos and len(etiqueta) <= 32:
            return etiqueta + ':', ' ' + resto
    return '', texto


def _pdf(bloques: list[Bloque], p: Plantilla) -> bytes:
    alineado = TA_CENTER if p.centrada else TA_LEFT
    base = ParagraphStyle('texto', fontName=p.fuente, fontSize=p.cuerpo, leading=p.cuerpo * 1.32, spaceAfter=3 * p.aire)
    color = HexColor(p.color)
    estilos = {
        'texto': base,
        'nombre': ParagraphStyle('nombre', base, fontName=p.negrita, fontSize=p.nombre, leading=p.nombre * 1.2, alignment=alineado, textColor=color, spaceAfter=4 * p.aire),
        'contacto': ParagraphStyle('contacto', base, alignment=alineado, spaceAfter=1),
        'titulo': ParagraphStyle('titulo', base, fontName=p.negrita, fontSize=p.titulo, leading=p.titulo * 1.2, textColor=color, spaceBefore=11 * p.aire, spaceAfter=1, keepWithNext=True),
        'entrada': ParagraphStyle('entrada', base, spaceBefore=5 * p.aire, keepWithNext=True),
        'vineta': ParagraphStyle('vineta', base, leftIndent=13, bulletIndent=2, spaceAfter=2 * p.aire),
    }
    historia = []
    for bloque in bloques:
        if bloque.tipo == 'espacio':
            historia.append(Spacer(1, 3 * p.aire))
            continue
        fuerte, resto = _partes(bloque)
        marcado = (f'<font name="{p.negrita}">{escape(fuerte)}</font>' if fuerte else '') + escape(resto)
        if bloque.tipo == 'titulo':
            historia.append(Paragraph(escape(bloque.texto.upper()), estilos['titulo']))
            regla = HRFlowable(width='100%', thickness=0.7, color=color, spaceBefore=1, spaceAfter=4 * p.aire)
            regla.keepWithNext = True
            historia.append(regla)
        else:
            vineta = '•' if bloque.tipo == 'vineta' else None
            historia.append(Paragraph(marcado, estilos[bloque.tipo], bulletText=vineta))
    stream = BytesIO()
    SimpleDocTemplate(stream, pagesize=A4, leftMargin=p.margen, rightMargin=p.margen, topMargin=p.margen - 8, bottomMargin=p.margen - 8, title='CV', author='').build(historia)
    return stream.getvalue()


def _regla_inferior(parrafo, color: str) -> None:
    bordes = OxmlElement('w:pBdr')
    abajo = OxmlElement('w:bottom')
    for clave, valor in (('val', 'single'), ('sz', '6'), ('space', '1'), ('color', color.lstrip('#'))):
        abajo.set(qn(f'w:{clave}'), valor)
    bordes.append(abajo)
    parrafo._p.get_or_add_pPr().insert_element_before(bordes, 'w:shd', 'w:tabs', 'w:spacing', 'w:ind', 'w:jc', 'w:rPr')


def _docx(bloques: list[Bloque], p: Plantilla) -> bytes:
    doc = Document()
    doc.core_properties.author = ''
    doc.core_properties.title = 'CV'
    seccion = doc.sections[0]
    seccion.page_width, seccion.page_height = Inches(8.27), Inches(11.69)
    seccion.top_margin = seccion.bottom_margin = Pt(p.margen - 8)
    seccion.left_margin = seccion.right_margin = Pt(p.margen)
    for nombre in ('Normal', 'List Bullet'):
        estilo = doc.styles[nombre]
        estilo.font.name = p.fuente_docx
        estilo.font.size = Pt(p.cuerpo)
        estilo.paragraph_format.space_after = Pt(2 * p.aire)
    color = RGBColor.from_string(p.color.lstrip('#').upper())
    for bloque in bloques:
        if bloque.tipo == 'espacio':
            continue
        parrafo = doc.add_paragraph(style='List Bullet' if bloque.tipo == 'vineta' else 'Normal')
        formato = parrafo.paragraph_format
        if bloque.tipo in {'nombre', 'contacto'} and p.centrada:
            parrafo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if bloque.tipo in {'nombre', 'titulo'}:
            run = parrafo.add_run(bloque.texto)
            run.bold = True
            run.font.color.rgb = color
            run.font.size = Pt(p.nombre if bloque.tipo == 'nombre' else p.titulo)
            if bloque.tipo == 'titulo':
                run.font.all_caps = True
                formato.space_before = Pt(10 * p.aire)
                formato.keep_with_next = True
                _regla_inferior(parrafo, p.color)
            continue
        if bloque.tipo == 'entrada':
            formato.space_before = Pt(5 * p.aire)
            formato.keep_with_next = True
        fuerte, resto = _partes(bloque)
        if fuerte:
            parrafo.add_run(fuerte).bold = True
        if resto:
            parrafo.add_run(resto)
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


class DocumentExporter:
    def export(self, texto: str, formato: Formato, *, plantilla: str = 'clasica', idioma: str = 'es') -> ExportedCV:
        if not texto.strip():
            raise ValueError('No hay contenido para exportar.')
        if plantilla not in TEMPLATES:
            raise ValueError('Plantilla desconocida.')
        if idioma not in {'es', 'en'}:
            raise ValueError('Idioma no admitido.')
        bloques = estructurar(texto)
        if formato == 'docx':
            contenido = _docx(bloques, TEMPLATES[plantilla])
            mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        elif formato == 'pdf':
            # Las fuentes estándar cubren español e inglés; rechazar caracteres no representables.
            try:
                ''.join(b.texto for b in bloques).encode('cp1252')
            except UnicodeEncodeError:
                raise ValueError('PDF: hay caracteres fuera del alfabeto admitido; usa DOCX.') from None
            contenido = _pdf(bloques, TEMPLATES[plantilla])
            mime = 'application/pdf'
        else:
            raise ValueError('Formato no admitido: usa docx o pdf.')
        return ExportedCV(contenido, f'cv_adaptado.{formato}', mime)
