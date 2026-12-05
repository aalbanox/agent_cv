"""N1: catálogo público para usuarios autenticados y mantenimiento por administrador."""
from uuid import UUID
from fastapi import APIRouter, Depends, Response
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from agente_cv.api.errors import ErrorApi
from agente_cv.api.routes import verify_read_rate_limit
from agente_cv.core.auth import get_current_user, require_role
from agente_cv.db.dependencies import get_db
from agente_cv.db import models as m
from agente_cv.services.catalogo import CarreraEntrada, CarreraSalida

router = APIRouter(tags=['Carreras'])
admin = require_role('administrador')


@router.get('/api/v1/carreras', response_model=list[CarreraSalida])
def listar(db: Session = Depends(get_db), usuario=Depends(get_current_user), _=Depends(verify_read_rate_limit)):
    return db.scalars(select(m.Carrera).where(m.Carrera.activa.is_(True)).order_by(m.Carrera.nombre)).all()


@router.get('/admin/carreras', response_model=list[CarreraSalida])
def listar_admin(db: Session = Depends(get_db), usuario=Depends(admin), _=Depends(verify_read_rate_limit)):
    return db.scalars(select(m.Carrera).order_by(m.Carrera.nombre)).all()


def _guardar(db, data, carrera):
    existente = db.scalar(select(m.Carrera).where(func.lower(m.Carrera.nombre) == data.nombre.lower(), m.Carrera.id != carrera.id))
    if existente is not None:
        raise ErrorApi(409, 'CARRERA_DUPLICADA', 'Ya existe una carrera con ese nombre.')
    anterior = carrera.nombre
    for campo, valor in data.model_dump().items():
        setattr(carrera, campo, valor)
    if anterior and anterior != carrera.nombre:
        # Los modelos existentes guardan el nombre de carrera, no su ID.
        for modelo in (m.Plantilla, m.EjemploBiblioteca, m.PreviaBiblioteca):
            for fila in db.scalars(select(modelo).where(modelo.carrera == anterior)):
                fila.carrera = carrera.nombre
    db.add(carrera)
    try:
        db.commit()
        db.refresh(carrera)
    except IntegrityError:
        db.rollback()
        raise ErrorApi(409, 'CARRERA_DUPLICADA', 'Ya existe una carrera con ese nombre.') from None
    return carrera


@router.post('/admin/carreras', status_code=201, response_model=CarreraSalida)
def crear(data: CarreraEntrada, db: Session = Depends(get_db), usuario=Depends(admin)):
    from uuid import uuid4
    return _guardar(db, data, m.Carrera(id=str(uuid4()), nombre=''))


@router.put('/admin/carreras/{id}', response_model=CarreraSalida)
def actualizar(id: UUID, data: CarreraEntrada, db: Session = Depends(get_db), usuario=Depends(admin)):
    carrera = db.get(m.Carrera, str(id))
    if carrera is None:
        raise ErrorApi(404, 'CARRERA_NO_ENCONTRADA', 'Carrera no encontrada.')
    return _guardar(db, data, carrera)


@router.delete('/admin/carreras/{id}', status_code=204)
def desactivar(id: UUID, db: Session = Depends(get_db), usuario=Depends(admin)):
    carrera = db.get(m.Carrera, str(id))
    if carrera is None:
        raise ErrorApi(404, 'CARRERA_NO_ENCONTRADA', 'Carrera no encontrada.')
    carrera.activa = False
    db.commit()
    return Response(status_code=204)
