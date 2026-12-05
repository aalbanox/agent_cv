"""Registros y métricas de ejecución, solo para administradores (RF36, RF40, CU13)."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from agente_cv.api.routes import get_ahora
from agente_cv.core.auth import require_role
from agente_cv.db.dependencies import get_db
from agente_cv.services import metricas

router = APIRouter(
    prefix="/admin",
    tags=["Administración"],
    dependencies=[Depends(require_role("administrador"))],
)


@router.get("/registros")
def consultar_registros(
    trace_id: str | None = Query(None, min_length=1, max_length=64),
    limite: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Sin ``trace_id`` lista las ejecuciones recientes; con él, reconstruye una."""
    if trace_id is None:
        return {"ejecuciones": metricas.recientes(db, limite)}
    traza = metricas.traza_de(db, trace_id.strip())
    if traza is None:
        raise HTTPException(status_code=404, detail="No hay ninguna ejecución con ese identificador.")
    return traza


@router.get("/metricas")
def consultar_metricas(
    dias: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    ahora: datetime = Depends(get_ahora),
):
    return metricas.resumen_metricas(db, dias, ahora)
