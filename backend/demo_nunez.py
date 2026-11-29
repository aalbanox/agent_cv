"""Demostración autónoma, sin LLM ni credenciales, con datos ficticios."""
from pathlib import Path
from io import BytesIO
from docx import Document
from agente_cv.adapters.parser import DocumentParser
from agente_cv.adapters.exporter import DocumentExporter
from agente_cv.adapters.repository import SQLRepository
from agente_cv.db import models as m
from agente_cv.db.session import make_engine, session_factory
from agente_cv.export_service import ExportService


def main():
    engine = make_engine('sqlite:///:memory:')
    m.Base.metadata.create_all(engine)
    doc = Document()
    for line in ('María Ejemplo', 'Experiencia', 'Proyecto de inventario con Python.', 'Educación', 'Ingeniería Informática.'):
        doc.add_paragraph(line)
    buf = BytesIO(); doc.save(buf)
    parser = DocumentParser()
    parsed = parser.parse(buf.getvalue(), 'cv_ejemplo.docx')
    print('Secciones detectadas:', ', '.join(parsed.secciones_detectadas))
    with session_factory(engine)() as session:
        user = m.Usuario(correo='demo@example.test', hash_contrasena='NO_ES_UN_HASH_REAL')
        session.add(user); session.flush()
        repo = SQLRepository(session, user.id)
        # Sustitución ficticia solo para demo. En producción usar MaskerPort de Cruz.
        cv = repo.add(m.CV(nombre_archivo=parsed.nombre_archivo, archivo=buf.getvalue(), texto_enmascarado=parsed.texto.replace('María Ejemplo','[NOMBRE]'), secciones_detectadas=list(parsed.secciones_detectadas)))
        offer = repo.add(m.Oferta(origen='texto', texto='Se solicita experiencia en Python.'))
        ad = repo.add(m.Adaptacion(cv_id=cv.id, oferta_id=offer.id, estado='lista'))
        repo.add(m.Cambio(adaptacion_id=ad.id, seccion='experiencia', texto_original='Proyecto de inventario con Python.', texto_propuesto='Proyecto de inventario desarrollado con Python.', fuente='Experiencia', nivel_fidelidad=1, estado='aprobado'))
        service = ExportService(repo, DocumentExporter())
        destination = Path('salida_demo'); destination.mkdir(exist_ok=True)
        for fmt in ('docx','pdf'):
            result = service.export(ad.id,fmt,restaurar=lambda t:t.replace('[NOMBRE]','María Ejemplo'))
            (destination/result.nombre_archivo).write_bytes(result.contenido)
        session.commit()
        print('Versiones:', len(repo.list(m.VersionCV,adaptacion_id=ad.id)))
        print('Archivos generados en:', destination.resolve())
    engine.dispose()

if __name__ == '__main__':
    main()
