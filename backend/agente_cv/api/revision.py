"""N5: revisión de solo lectura del texto original o decidido."""
from fastapi import APIRouter, Depends, Response
from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.errors import ErrorApi
from agente_cv.api.master_cv_routes import get_repo
from agente_cv.api.routes import verify_read_rate_limit
from agente_cv.db import models as m
from agente_cv.export_text import apply_approved
from agente_cv.services.revision import revisar
from agente_cv.services.versions import todos_decididos

router = APIRouter(prefix='/api/v1/adaptaciones', tags=['Revisión'])


@router.get('/{adaptacion_id}/revision')
def revision(adaptacion_id: str, response: Response, repo: SQLRepository = Depends(get_repo), _=Depends(verify_read_rate_limit)):
    response.headers['Cache-Control'] = 'no-store'
    adaptacion = repo.get(m.Adaptacion, adaptacion_id)
    if adaptacion is None:
        raise ErrorApi(404, 'ADAPTACION_NO_ENCONTRADA', 'Adaptación no encontrada.')
    cv = repo.get(m.CV, adaptacion.cv_id)
    if cv is None:
        raise ErrorApi(404, 'ADAPTACION_NO_ENCONTRADA', 'Adaptación no encontrada.')
    cambios = repo.list(m.Cambio, adaptacion_id=adaptacion_id)
    texto, origen = cv.texto_enmascarado, 'original'
    if todos_decididos(cambios) and adaptacion.estado == 'lista':
        try:
            texto = apply_approved(texto, cambios, rigor=(adaptacion.opciones or {}).get('rigor', 'moderado'))
        except ValueError:
            raise ErrorApi(409, 'CAMBIOS_INVALIDOS', 'Revisa las decisiones antes de revisar el CV final.') from None
        origen = 'decidido'
    return {**revisar(texto), 'origen': origen}
