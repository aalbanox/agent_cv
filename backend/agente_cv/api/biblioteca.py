"""N3: previa privada y temporal, publicación explícita y de un solo uso."""
from datetime import timedelta
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import delete, select

from agente_cv.adapters.parser import DocumentParser, InvalidCV
from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.errors import ErrorApi
from agente_cv.api.master_cv_routes import get_cipher, get_repo
from agente_cv.api.routes import verify_read_rate_limit
from agente_cv.db import models as m
from agente_cv.services.biblioteca import AVISO, anonimizar

router = APIRouter(prefix='/api/v1/biblioteca', tags=['Biblioteca'])


class SolicitudPrevia(BaseModel):
    cv_id: UUID
    carrera: str = Field(min_length=1, max_length=255)
    terminos: list[str] = Field(default_factory=list, max_length=50)


class Aprobacion(BaseModel):
    previa_id: UUID
    acepto: StrictBool


@router.post('/previa')
def previa(data: SolicitudPrevia, response: Response, repo: SQLRepository = Depends(get_repo),
           cipher: Fernet = Depends(get_cipher), _=Depends(verify_read_rate_limit)):
    response.headers['Cache-Control'] = 'no-store'
    cv = repo.get(m.CV, str(data.cv_id))
    if cv is None:
        raise ErrorApi(404, 'CV_NO_ENCONTRADO', 'CV no encontrado.')
    carrera = repo.session.scalar(select(m.Carrera).where(m.Carrera.nombre == data.carrera, m.Carrera.activa.is_(True)))
    if carrera is None:
        raise ErrorApi(404, 'CARRERA_NO_ENCONTRADA', 'Carrera no encontrada.')
    if any(not t.strip() or len(t) > 200 for t in data.terminos):
        raise ErrorApi(422, 'TERMINOS_INVALIDOS', 'Usa términos de 1 a 200 caracteres.')
    usuario = repo.session.get(m.Usuario, repo.usuario_id)
    try:
        original = DocumentParser().parse(cipher.decrypt(cv.archivo), cv.nombre_archivo)
    except (InvalidCV, InvalidToken):
        raise ErrorApi(409, 'ORIGINAL_NO_DISPONIBLE', 'No se puede leer el original protegido. Vuelve a cargarlo.') from None
    try:
        texto = anonimizar(original.texto, usuario.nombre, usuario.correo, data.terminos)
    except ValueError:
        raise ErrorApi(422, 'SIN_SECCIONES', 'No se reconocen secciones con contenido apto para una previa.') from None
    ahora = m.now()
    # Una única previa activa por flujo de usuario (se invalida la anterior).
    repo.session.execute(delete(m.PreviaBiblioteca).where(m.PreviaBiblioteca.usuario_id == repo.usuario_id))
    fila = repo.add(m.PreviaBiblioteca(carrera=carrera.nombre, texto_anonimizado=texto,
                                      vence=ahora + timedelta(minutes=15)))
    resultado = {'previa_id': fila.id, 'texto_anonimizado': texto, 'vence': fila.vence, 'aviso': AVISO}
    repo.session.commit()
    return resultado


@router.post('/ejemplos', status_code=201)
def publicar(data: Aprobacion, repo: SQLRepository = Depends(get_repo), _=Depends(verify_read_rate_limit)):
    if not data.acepto:
        raise ErrorApi(422, 'APROBACION_REQUERIDA', 'Debes aprobar explícitamente el texto anonimizado.')
    # DELETE ... RETURNING consume la previa de forma atómica; impide publicar dos veces.
    fila = repo.session.execute(delete(m.PreviaBiblioteca).where(
        m.PreviaBiblioteca.id == str(data.previa_id),
        m.PreviaBiblioteca.usuario_id == repo.usuario_id,
        m.PreviaBiblioteca.vence > m.now(),
    ).returning(m.PreviaBiblioteca.carrera, m.PreviaBiblioteca.texto_anonimizado)).first()
    if fila is None:
        raise ErrorApi(404, 'PREVIA_NO_ENCONTRADA', 'Previa no encontrada o vencida.')
    carrera = repo.session.scalar(select(m.Carrera).where(m.Carrera.nombre == fila.carrera, m.Carrera.activa.is_(True)))
    if carrera is None:
        repo.session.rollback()
        raise ErrorApi(409, 'CARRERA_INACTIVA', 'La carrera ya no está disponible.')
    ejemplo = m.EjemploBiblioteca(carrera=fila.carrera, texto_anonimizado=fila.texto_anonimizado)
    repo.session.add(ejemplo)
    repo.session.flush()
    resultado = {'ejemplo_id': ejemplo.id, 'carrera': ejemplo.carrera}
    repo.session.commit()
    return resultado
