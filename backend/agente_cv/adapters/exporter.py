from io import BytesIO
from html import escape
from docx import Document
from docx.shared import Pt, Inches
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.lib.enums import TA_LEFT
from agente_cv.ports.documents import ExportedCV, Formato
from agente_cv.adapters.parser import detect_sections

# Plantillas lineales, sin tablas ni imágenes (RN14). No traduce ni inventa datos.
TEMPLATES = {'clasica': (11, 13), 'compacta': (10, 12)}

class DocumentExporter:
    def export(self, texto: str, formato: Formato, *, plantilla: str = 'clasica', idioma: str = 'es') -> ExportedCV:
        if not texto.strip():
            raise ValueError('No hay contenido para exportar.')
        if plantilla not in TEMPLATES:
            raise ValueError('Plantilla desconocida.')
        if idioma not in {'es', 'en'}:
            raise ValueError('Idioma no admitido.')
        normal, heading = TEMPLATES[plantilla]
        stream = BytesIO()
        lines = texto.splitlines()
        if formato == 'docx':
            doc = Document()
            doc.core_properties.author = ''
            doc.core_properties.title = 'CV'
            section = doc.sections[0]
            section.top_margin = section.bottom_margin = Inches(.65)
            section.left_margin = section.right_margin = Inches(.75)
            style = doc.styles['Normal']
            style.font.name = 'Arial'
            style.font.size = Pt(normal)
            style.paragraph_format.space_after = Pt(4)
            for line in lines:
                p = doc.add_paragraph()
                run = p.add_run(line)
                if detect_sections(line):
                    run.bold = True
                    run.font.size = Pt(heading)
            doc.save(stream)
            mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        elif formato == 'pdf':
            # Helvetica estándar cubre el español y el inglés; rechazar caracteres no representables.
            try:
                texto.encode('cp1252')
            except UnicodeEncodeError:
                raise ValueError('PDF: hay caracteres fuera del alfabeto admitido; usa DOCX.') from None
            normal_style = ParagraphStyle('CV', fontName='Helvetica', fontSize=normal, leading=normal+3, alignment=TA_LEFT, spaceAfter=4)
            heading_style = ParagraphStyle('Heading', parent=normal_style, fontName='Helvetica-Bold', fontSize=heading, leading=heading+3, spaceBefore=7, keepWithNext=True)
            story = [Paragraph(escape(line), heading_style if detect_sections(line) else normal_style) if line.strip() else Spacer(1, 5) for line in lines]
            SimpleDocTemplate(stream, pagesize=A4, leftMargin=46, rightMargin=46, topMargin=40, bottomMargin=40, title='CV', author='').build(story)
            mime = 'application/pdf'
        else:
            raise ValueError('Formato no admitido: usa docx o pdf.')
        return ExportedCV(stream.getvalue(), f'cv_adaptado.{formato}', mime)
