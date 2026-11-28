import os
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

def database_url():
    return os.getenv('DATABASE_URL', 'sqlite:///./agentecv.db')

def make_engine(url=None):
    url = make_url(url or database_url())
    if url.drivername in {'postgres','postgresql'}:
        url = url.set(drivername='postgresql+psycopg')
    if url.get_backend_name() == 'postgresql' and 'sslmode' not in url.query:
        url = url.update_query_dict({'sslmode': 'require'})
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
    if url.get_backend_name() == 'sqlite':
        @event.listens_for(engine, 'connect')
        def foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
    return engine

def session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)
