
from collections.abc import Generator
from functools import lru_cache

from sqlalchemy.orm import Session

from agente_cv.db.session import make_engine, session_factory


@lru_cache(maxsize=1)
def get_session_factory():
    """Crea y reutiliza la fábrica de sesiones."""
    engine = make_engine()
    return session_factory(engine)


def get_db() -> Generator[Session, None, None]:
    """Proporciona una sesión de base de datos por petición."""
    factory = get_session_factory()

    with factory() as session:
        yield session
