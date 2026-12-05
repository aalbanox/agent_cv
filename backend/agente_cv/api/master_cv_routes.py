"""Rutas T08 del perfil maestro protegidas por autenticación JWT."""
import logging
import os
from datetime import datetime
from functools import lru_cache
from collections.abc import Generator
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from agente_cv.adapters.masker import RegexMasker
from agente_cv.adapters.parser import DocumentParser, InvalidCV, MAX_BYTES
from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.routes import verify_rate_limit
from agente_cv.core.auth import get_current_user
from agente_cv.db.models import Usuario
from agente_cv.db.session import database_url, make_engine, session_factory
from agente_cv.ports.masker import MaskerPort
from agente_cv.services.master_cv import MasterCVService

router = APIRouter(prefix='/api/v1/cvs', tags=['Perfil maestro'])
logger = logging.getLogger(__name__)


class PerfilCV(BaseModel):
    cv_id: str
    nombre_archivo: str
    secciones_detectadas: list[str]
    fecha: datetime


def current_user_id(usuario: Usuario = Depends(get_current_user)) -> str:
    return usuario.id


def get_masker() -> MaskerPort:
    return RegexMasker()


def get_cipher() -> Fernet:
    try:
        return Fernet(os.environ['CV_MASK_KEY'].encode('ascii'))
    except (KeyError, ValueError, UnicodeError):
        raise HTTPException(503, 'Protección del perfil no configurada.') from None


@lru_cache(maxsize=1)
def _factory(url: str):
    return session_factory(make_engine(url))


def get_session() -> Generator[Session, None, None]:
    with _factory(database_url())() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise


def get_repo(user_id: str = Depends(current_user_id), session: Session = Depends(get_session)) -> SQLRepository:
    if not user_id or session.get(Usuario, user_id) is None:
        raise HTTPException(401, 'Se requiere una sesión autenticada.')
    session.commit()
    return SQLRepository(session, user_id)


def datos_del_titular(repo: SQLRepository) -> tuple[str, str]:
    """Nombre y correo de la cuenta, para ocultarlos aunque no lleven etiqueta."""
    usuario = repo.session.get(Usuario, repo.usuario_id)
    titular = (usuario.nombre or '', usuario.correo or '') if usuario else ('', '')
    repo.session.commit()
    return titular


def _summary(cv) -> PerfilCV:
    return PerfilCV(cv_id=cv.id, nombre_archivo=cv.nombre_archivo,
                    secciones_detectadas=cv.secciones_detectadas, fecha=cv.fecha)


@router.post('', status_code=201, response_model=PerfilCV, dependencies=[Depends(verify_rate_limit)])
def upload_cv(archivo: UploadFile = File(...), repo: SQLRepository = Depends(get_repo),
              masker: MaskerPort = Depends(get_masker), cipher: Fernet = Depends(get_cipher)):
    try:
        data = archivo.file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, 'El CV no puede superar 5 MB.')
        servicio = MasterCVService(repo, DocumentParser(), masker, cipher)
        cv = servicio.create(data, archivo.filename or '', datos_del_titular(repo))
        result = _summary(cv)
        repo.session.commit()
        return result
    except InvalidCV as exc:
        raise HTTPException(400, str(exc)) from None
    except HTTPException:
        raise
    except (RuntimeError, TypeError, ValueError, SQLAlchemyError) as exc:
        logger.error('No se pudo proteger o guardar el perfil: %s', type(exc).__name__)
        repo.session.rollback()
        raise HTTPException(503, 'No se pudo proteger o guardar el perfil.') from None
    finally:
        archivo.file.close()


@router.get('', response_model=list[PerfilCV])
def list_cvs(repo: SQLRepository = Depends(get_repo)):
    return [_summary(cv) for cv in MasterCVService(repo, DocumentParser()).list()]


@router.get('/{cv_id}', response_model=PerfilCV)
def get_cv(cv_id: str, repo: SQLRepository = Depends(get_repo)):
    try:
        return _summary(MasterCVService(repo, DocumentParser()).get(cv_id))
    except LookupError:
        raise HTTPException(404, 'CV no encontrado.') from None


@router.delete('/{cv_id}', status_code=204)
def delete_cv(cv_id: str, repo: SQLRepository = Depends(get_repo)):
    try:
        MasterCVService(repo, DocumentParser()).delete(cv_id)
        repo.session.commit()
    except LookupError:
        raise HTTPException(404, 'CV no encontrado.') from None
    return Response(status_code=204)
