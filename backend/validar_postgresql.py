"""T03: validación real en una base PostgreSQL DE PRUEBAS del equipo.
No imprime credenciales, no ejecuta downgrade y revierte los datos ficticios.
Las migraciones (DDL) sí quedan aplicadas en la base indicada.
"""
from getpass import getpass
import os
from pathlib import Path
from uuid import uuid4
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from agente_cv.adapters.repository import SQLRepository
from agente_cv.db import models as m
from agente_cv.db.session import make_engine, session_factory


def verify(url):
    parsed = make_url(url)
    if parsed.get_backend_name() != 'postgresql':
        raise ValueError('T03 exige PostgreSQL, no SQLite.')
    if parsed.query.get('sslmode', 'require') not in ('require', 'verify-ca', 'verify-full'):
        raise ValueError('Conexión remota sin TLS obligatorio.')
    engine = make_engine(url)
    old_url = os.environ.get('DATABASE_URL')
    try:
        with engine.connect() as conn:
            if conn.dialect.name != 'postgresql':
                raise ValueError('Motor incorrecto.')
            if not conn.scalar(text('SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()')):
                raise ValueError('La conexión no usa TLS.')
            tables = set(inspect(conn).get_table_names())
            expected = set(m.Base.metadata.tables)
            if tables - {'alembic_version'} and 'alembic_version' not in tables:
                raise ValueError('La base contiene tablas sin historial Alembic; usar una base de prueba nueva.')
            if tables - expected - {'alembic_version'}:
                raise ValueError('La base contiene tablas ajenas; usar una base de prueba separada.')
            print('OK: PostgreSQL real, conexión TLS.')
        os.environ['DATABASE_URL'] = url
        config = Config(str(Path(__file__).resolve().parent / 'alembic.ini'))
        command.upgrade(config, 'head')
        command.check(config)
        with engine.connect() as conn:
            assert set(inspect(conn).get_table_names()) - {'alembic_version'} == expected
            assert conn.scalar(text('SELECT version_num FROM alembic_version')) == '0002'
            print('OK: 15 tablas de dominio, revisión 0002, sin deriva de esquema.')
        with session_factory(engine)() as s:
            try:
                suffix = uuid4().hex
                a = m.Usuario(correo=f'a-{suffix}@example.test', hash_contrasena='solo-prueba')
                b = m.Usuario(correo=f'b-{suffix}@example.test', hash_contrasena='solo-prueba')
                s.add_all([a,b]); s.flush()
                ra, rb = SQLRepository(s,a.id), SQLRepository(s,b.id)
                cv = ra.add(m.CV(nombre_archivo='ficticio.pdf',archivo=b'prueba',texto_enmascarado='Python'))
                offer = ra.add(m.Oferta(origen='texto',texto='Python'))
                ad = ra.add(m.Adaptacion(cv_id=cv.id,oferta_id=offer.id))
                ra.add(m.Pregunta(adaptacion_id=ad.id,texto='Dato ficticio'))
                assert rb.get(m.CV,cv.id) is None and not rb.delete(m.CV,cv.id)
                try:
                    with s.begin_nested():
                        s.add(m.Adaptacion(usuario_id=b.id,cv_id=cv.id,oferta_id=offer.id));s.flush()
                except IntegrityError:
                    pass
                else:
                    raise AssertionError('La FK permitió acceso cruzado.')
                print('OK: persistencia, aislamiento y clave foránea compuesta.')
                assert ra.delete(m.CV,cv.id)
                s.expire_all()
                assert ra.list(m.Adaptacion) == [] and ra.list(m.Pregunta) == []
                print('OK: eliminación en cascada.')
            finally:
                s.rollback()
        print('OK: datos ficticios revertidos. T03 validada en este servidor.')
    finally:
        engine.dispose()
        if old_url is None:
            os.environ.pop('DATABASE_URL',None)
        else:
            os.environ['DATABASE_URL'] = old_url


if __name__ == '__main__':
    print('Usa una base o rama PostgreSQL de PRUEBAS, no producción. Se aplicará Alembic.')
    if input('Escribe PRUEBAS para continuar: ').strip() != 'PRUEBAS':
        raise SystemExit('Cancelado sin cambios.')
    url = getpass('Pega la URL PostgreSQL (no se muestra): ').strip()
    try:
        verify(url)
    except Exception as exc:
        # Evitar que URL, consultas o parámetros privados aparezcan en consola.
        print(f'ERROR: validación no completada ({type(exc).__name__}). Revisa conexión, permisos, TLS y esquema.')
        raise SystemExit(1) from None
