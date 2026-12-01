
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from agente_cv.adapters.masker import RegexMasker
from agente_cv.adapters.parser import DocumentParser, InvalidCV
from agente_cv.core.auth import get_current_user
from agente_cv.db.dependencies import get_db
from agente_cv.db.models import CV, Usuario
from agente_cv.adapters.repository import SQLRepository
from agente_cv.schemas.cv import CVResponse


router = APIRouter(
    prefix="/api/v1/cvs",
    tags=["CV"],
)


@router.post(
    "",
    response_model=CVResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_cv(
    archivo: UploadFile = File(...),
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Carga un CV y lo asocia al usuario autenticado."""

    contenido = archivo.file.read(5 * 1024 * 1024 + 1)

    parser = DocumentParser()
    masker = RegexMasker()
    repo = SQLRepository(db, usuario.id)

    try:
        parsed = parser.parse(contenido, archivo.filename or "")
        masked = masker.mask(parsed.texto)

        cv = CV(
            nombre_archivo=parsed.nombre_archivo,
            archivo=contenido,
            texto_enmascarado=masked.texto_enmascarado,
            secciones_detectadas=list(parsed.secciones_detectadas),
        )

        repo.add(cv)
        db.commit()
        db.refresh(cv)

        return cv

    except InvalidCV as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except Exception:
        db.rollback()
        raise


@router.get(
    "",
    response_model=list[CVResponse],
)
def list_cvs(
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lista únicamente los CV del usuario autenticado."""

    repo = SQLRepository(db, usuario.id)
    return repo.list(CV)


@router.delete(
    "/{cv_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_cv(
    cv_id: str,
    usuario: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Elimina un CV propio, sin revelar recursos ajenos."""

    repo = SQLRepository(db, usuario.id)

    if not repo.delete(CV, cv_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="CV no encontrado.",
        )

    db.commit()
