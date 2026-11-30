from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / '.env')

from alembic import context
from agente_cv.db.models import Base
from agente_cv.db.session import make_engine, database_url
from sqlalchemy.engine import make_url

def run():
    if context.is_offline_mode():
        url = make_url(database_url())
        if url.drivername in {'postgres', 'postgresql'}:
            url = url.set(drivername='postgresql+psycopg')
        context.configure(url=url, target_metadata=Base.metadata, literal_binds=True, dialect_opts={'paramstyle':'named'})
        with context.begin_transaction():
            context.run_migrations()
    else:
        engine = make_engine()
        with engine.connect() as conn:
            context.configure(connection=conn, target_metadata=Base.metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
        engine.dispose()
run()
