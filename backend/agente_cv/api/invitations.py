from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from agente_cv.core.auth import require_role
from agente_cv.db.dependencies import get_db
from agente_cv.db.models import CodigoInvitacion
from agente_cv.schemas.invitations import (
    InvitationCreateRequest,
    InvitationResponse,
)

router = APIRouter(prefix="/admin", tags=["Administración"])


@router.post(
    "/invitaciones",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_invitacion(
    data: InvitationCreateRequest,
    db: Session = Depends(get_db),
    administrador=Depends(require_role("administrador")),
):
    """Crea un código de invitación. Solo para administradores."""

    if data.vencimiento <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La fecha de vencimiento debe ser futura.",
        )

    invitacion = CodigoInvitacion(
        codigo=data.codigo,
        usos_maximos=data.usos_maximos,
        usos_hechos=0,
        vencimiento=data.vencimiento,
    )

    db.add(invitacion)

    try:
        db.commit()
        db.refresh(invitacion)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El código de invitación ya existe.",
        )

    return invitacion
