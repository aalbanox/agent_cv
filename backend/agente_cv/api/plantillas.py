"""N2: plantillas ATS sobre el modelo y exportador existentes."""
from uuid import UUID
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from agente_cv.api.errors import ErrorApi
from agente_cv.api.routes import verify_read_rate_limit
from agente_cv.core.auth import get_current_user, require_role
from agente_cv.db.dependencies import get_db
from agente_cv.db import models as m
from agente_cv.services.catalogo import PlantillaEntrada, PlantillaSalida

router = APIRouter(tags=['Plantillas'])
admin = require_role('administrador')


@router.get('/api/v1/plantillas', response_model=list[PlantillaSalida])
def listar(carrera: str | None = Query(None, max_length=255), db: Session = Depends(get_db), usuario=Depends(get_current_user), _=Depends(verify_read_rate_limit)):
    consulta = select(m.Plantilla).where(m.Plantilla.compatible_ats.is_(True))
    if carrera is not None:
        consulta = consulta.where(m.Plantilla.carrera == carrera)
    return db.scalars(consulta.order_by(m.Plantilla.nombre, m.Plantilla.id)).all()


@router.get('/admin/plantillas', response_model=list[PlantillaSalida])
def listar_admin(db: Session = Depends(get_db), usuario=Depends(admin), _=Depends(verify_read_rate_limit)):
    return db.scalars(select(m.Plantilla).order_by(m.Plantilla.nombre, m.Plantilla.id)).all()


def _guardar(db, data, plantilla):
    if db.scalar(select(m.Carrera).where(m.Carrera.nombre == data.carrera, m.Carrera.activa.is_(True))) is None:
        raise ErrorApi(422, 'CARRERA_INVALIDA', 'Selecciona una carrera activa del catálogo.')
    for campo, valor in data.model_dump().items():
        setattr(plantilla, campo, valor)
    plantilla.compatible_ats = True
    db.add(plantilla)
    db.commit()
    db.refresh(plantilla)
    return plantilla


@router.post('/admin/plantillas', status_code=201, response_model=PlantillaSalida)
def crear(data: PlantillaEntrada, db: Session = Depends(get_db), usuario=Depends(admin)):
    return _guardar(db, data, m.Plantilla())


@router.put('/admin/plantillas/{id}', response_model=PlantillaSalida)
def actualizar(id: UUID, data: PlantillaEntrada, db: Session = Depends(get_db), usuario=Depends(admin)):
    plantilla = db.get(m.Plantilla, str(id))
    if plantilla is None:
        raise ErrorApi(404, 'PLANTILLA_NO_ENCONTRADA', 'Plantilla no encontrada.')
    return _guardar(db, data, plantilla)


@router.delete('/admin/plantillas/{id}', status_code=204)
def borrar(id: UUID, db: Session = Depends(get_db), usuario=Depends(admin)):
    plantilla = db.get(m.Plantilla, str(id))
    if plantilla is None:
        raise ErrorApi(404, 'PLANTILLA_NO_ENCONTRADA', 'Plantilla no encontrada.')
    db.delete(plantilla)
    db.commit()
    return Response(status_code=204)
