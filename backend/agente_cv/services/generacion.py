"""Cupo, plazos y traza de las ejecuciones con LLM fuera del flujo SSE."""
import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import TypeVar

from sqlalchemy.exc import SQLAlchemyError

from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.errors import ErrorApi
from agente_cv.services import ejecuciones, traza
from agente_cv.services.orchestrator import Coordinacion, OrchestratorService

logger = logging.getLogger(__name__)

R = TypeVar("R")

ESTADOS_HTTP = {
    "tiempo_agotado": 504,
    "proveedores_no_disponibles": 502,
    "respuesta_invalida": 502,
    "proveedor_no_configurado": 503,
}
NOMBRES = {"adaptacion": "adaptaciones", "carta": "cartas", "entrevista": "entrevistas"}


def reservar_o_rechazar(repo: SQLRepository, tipo: str, ahora: datetime):
    try:
        return ejecuciones.reservar(repo.session, repo.usuario_id, tipo, ahora)
    except ejecuciones.LimiteDiarioAlcanzado as exc:
        raise ErrorApi(
            429,
            "LIMITE_DIARIO",
            f"Alcanzaste el límite de {ejecuciones.LIMITE_DIARIO} {NOMBRES[tipo]} hoy. "
            f"Se renueva el {exc.renueva:%d/%m/%Y a las %H:%M} (UTC{exc.renueva:%z}).",
            extra={"renueva": exc.renueva.isoformat()},
        ) from None
    except SQLAlchemyError as exc:
        logger.error("No se pudo reservar la ejecución: %s", type(exc).__name__)
        repo.session.rollback()
        raise ErrorApi(503, "SERVICIO_NO_DISPONIBLE", "No se pudo iniciar la solicitud.") from None


async def ejecutar_generacion(
    repo: SQLRepository,
    *,
    tipo: str,
    adaptacion_id: str,
    ahora: datetime,
    trabajo: Callable[[Coordinacion], Awaitable[R]],
    guardar: Callable[[R], None],
) -> tuple[R, str]:
    ejecucion = reservar_o_rechazar(repo, tipo, ahora)
    execution_id, trace_id = ejecucion.id, ejecucion.trace_id
    recolector = traza.RecolectorTraza()
    inicio = time.monotonic()

    def cerrar(estado: str, codigo: str | None = None) -> None:
        ejecuciones.finalizar(
            repo.session, execution_id, recolector,
            inicio=inicio, estado=estado, codigo_error=codigo, adaptacion_id=adaptacion_id,
        )
        repo.session.commit()

    try:
        with traza.recolectar(recolector):
            resultado = await trabajo(OrchestratorService().iniciar())
        guardar(resultado)
        cerrar("completada")
    except asyncio.CancelledError:
        try:
            repo.session.rollback()
            cerrar("fallida", "cancelada")
        except SQLAlchemyError as registro:
            repo.session.rollback()
            logger.error("No se pudo registrar la cancelación %s: %s", trace_id, type(registro).__name__)
        raise
    except Exception as exc:
        codigo, mensaje = ejecuciones.clasificar_error(exc, "No se pudo generar el texto.")
        if codigo == "adaptacion_fallida":
            codigo = "generacion_fallida"
        logger.error("Ejecución %s fallida (%s): %s", trace_id, codigo, type(exc).__name__)
        try:
            repo.session.rollback()
            cerrar("fallida", codigo)
        except SQLAlchemyError as registro:
            repo.session.rollback()
            logger.error("No se pudo registrar el fallo %s: %s", trace_id, type(registro).__name__)
        raise ErrorApi(ESTADOS_HTTP.get(codigo, 500), codigo, mensaje, trace_id=trace_id) from None
    return resultado, trace_id
