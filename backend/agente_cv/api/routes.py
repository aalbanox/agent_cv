import asyncio
from collections import defaultdict, deque
import hmac
import json
import logging
import os
import time
from datetime import datetime
from typing import AsyncGenerator, Callable

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
import jwt
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from agente_cv.adapters.llm_adapter import LLMAdapter
from agente_cv.adapters.masker import RegexMasker
from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.analysis import IdiomaDocumento
from agente_cv.schemas.rewriting import ModoRigor
from agente_cv.services.pipeline import AdaptationPipelineService
from agente_cv.services import ejecuciones, traza
from agente_cv.core.auth import get_current_user
from agente_cv.core.security import decode_access_token
from agente_cv.db.dependencies import get_db
from agente_cv.api.errors import ErrorApi

logger = logging.getLogger(__name__)

router = APIRouter()

RATE_LIMIT_MAX_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 60.0
# Revisar una propuesta genera muchas peticiones baratas y sin LLM.
READ_RATE_LIMIT_MAX_REQUESTS = 120


class InMemoryRateLimiter:
    """Limitador simple por ventana deslizante en memoria (429)."""

    def __init__(
        self,
        max_requests: int = RATE_LIMIT_MAX_REQUESTS,
        window_seconds: float = RATE_LIMIT_WINDOW_SECONDS,
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Límite de solicitudes excedido. Intenta de nuevo en unos segundos.",
            )
        bucket.append(now)


rate_limiter = InMemoryRateLimiter()
read_rate_limiter = InMemoryRateLimiter(max_requests=READ_RATE_LIMIT_MAX_REQUESTS)


def get_llm() -> LLMPort:
    return LLMAdapter()


def get_pipeline(llm: LLMPort = Depends(get_llm)) -> AdaptationPipelineService:
    masker = RegexMasker()
    return AdaptationPipelineService(llm, masker)


def ip_del_cliente(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def clave_de_limite(request: Request) -> str:
    """La cuenta, si el token es válido; si no, la dirección de origen."""
    esquema, _, token = request.headers.get("authorization", "").partition(" ")
    if esquema.lower() == "bearer":
        try:
            usuario = decode_access_token(token).get("sub")
        except (jwt.InvalidTokenError, RuntimeError):
            usuario = None
        if usuario:
            return f"cuenta:{usuario}"
    return f"ip:{ip_del_cliente(request)}"


def verify_rate_limit(request: Request) -> None:
    rate_limiter.check(clave_de_limite(request))


def verify_read_rate_limit(request: Request) -> None:
    read_rate_limiter.check(clave_de_limite(request))


def get_ahora() -> datetime:
    return ejecuciones.ahora_utc()


def verify_access_and_rate_limit(
    request: Request,
    access_token: str | None = Header(
        default=None,
        alias="X-API-Access-Token",
    ),
) -> None:
    expected_token = os.getenv("API_ACCESS_TOKEN", "").strip()

    if expected_token:
        if not access_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Se requiere token de acceso válido.",
            )

        if not hmac.compare_digest(access_token.strip(), expected_token):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Token de acceso inválido.",
            )

    verify_rate_limit(request)


class PeticionAdaptacion(BaseModel):
    cv_texto: str = Field(..., min_length=1, max_length=300_000)
    oferta_texto: str = Field(..., min_length=1, max_length=100_000)
    rigor: ModoRigor = "moderado"
    idioma: IdiomaDocumento = "es"

    @field_validator("cv_texto", "oferta_texto")
    @classmethod
    def validar_no_vacio(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El texto de CV y oferta no puede estar vacío.")
        return cleaned


@router.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


class UsoDiarioResponse(BaseModel):
    usadas: int
    limite: int
    ahora: datetime
    renueva: datetime


@router.get("/api/v1/uso-diario", dependencies=[Depends(verify_read_rate_limit)])
def consultar_uso_diario(
    response: Response,
    usuario=Depends(get_current_user),
    session: Session = Depends(get_db),
    ahora: datetime = Depends(get_ahora),
) -> UsoDiarioResponse:
    response.headers["Cache-Control"] = "private, no-store"
    _, renueva = ejecuciones.ventana_del_dia(ahora)
    return UsoDiarioResponse(
        usadas=ejecuciones.usadas_hoy(session, usuario.id, ahora),
        limite=ejecuciones.LIMITE_DIARIO,
        ahora=ahora,
        renueva=renueva,
    )


def _sse_event(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


class CuotaLegada:
    """Aplica RN11 y deja traza también en la ruta de compatibilidad."""

    def __init__(self, session: Session, usuario_id: str):
        try:
            ejecucion = ejecuciones.reservar(session, usuario_id, "adaptacion", ejecuciones.ahora_utc())
        except ejecuciones.LimiteDiarioAlcanzado as exc:
            raise ErrorApi(
                429,
                "LIMITE_DIARIO",
                f"Alcanzaste el límite de {ejecuciones.LIMITE_DIARIO} adaptaciones hoy.",
                extra={"renueva": exc.renueva.isoformat()},
            ) from None
        self.session = session
        self.id = ejecucion.id
        self.trace_id = ejecucion.trace_id

    def cerrar(self, collector, inicio: float, estado: str, codigo: str | None = None) -> None:
        ejecuciones.finalizar(
            self.session, self.id, collector, inicio=inicio, estado=estado, codigo_error=codigo
        )
        self.session.commit()


def reservar_cuota_legada(
    _: None = Depends(verify_access_and_rate_limit),
    usuario=Depends(get_current_user),
    session: Session = Depends(get_db),
) -> Callable[[], CuotaLegada]:
    """Devuelve la reserva sin ejecutarla: una petición inválida no gasta cupo."""
    return lambda: CuotaLegada(session, usuario.id)


def _sin_puntajes(resultado: dict) -> dict:
    """RN09 sin validar: esta ruta tampoco publica puntajes."""
    resultado.pop("puntaje_inicial", None)
    comparacion = resultado.get("comparacion_inicial")
    if isinstance(comparacion, dict):
        comparacion.pop("puntaje_inicial", None)
        for requisito in comparacion.get("requisitos_evaluados", []):
            requisito.pop("puntaje", None)
    return resultado


@router.post("/api/adaptar")
async def adaptar_cv(
    peticion: PeticionAdaptacion,
    _: None = Depends(verify_access_and_rate_limit),
    usuario=Depends(get_current_user),
    pipeline: AdaptationPipelineService = Depends(get_pipeline),
    reservar: Callable[[], CuotaLegada] = Depends(reservar_cuota_legada),
) -> StreamingResponse:
    """Endpoint SSE (T17) de compatibilidad, sin persistir CV ni propuesta."""
    cuota = reservar()

    async def generador_eventos() -> AsyncGenerator[str, None]:
        queue: asyncio.Queue[dict | None] = asyncio.Queue()
        collector = traza.RecolectorTraza()
        inicio = time.monotonic()

        async def on_progress(stage: str, message: str) -> None:
            await queue.put({"status": stage, "message": message})

        async def run_pipeline() -> None:
            try:
                await queue.put({"status": "iniciando", "message": "Recibiendo solicitud..."})
                with traza.recolectar(collector):
                    resultado = await pipeline.run(
                        cv_texto=peticion.cv_texto,
                        oferta_texto=peticion.oferta_texto,
                        rigor=peticion.rigor,
                        idioma=peticion.idioma,
                        on_progress=on_progress,
                    )
                datos = _sin_puntajes(resultado.model_dump())
                cuota.cerrar(collector, inicio, "completada")
                await queue.put({"status": "completado", "resultado": datos})
            except asyncio.CancelledError:
                cuota.cerrar(collector, inicio, "fallida", "cancelada")
                raise
            except Exception as exc:
                codigo, mensaje = ejecuciones.clasificar_error(
                    exc, "No se pudo completar la adaptación del CV."
                )
                # Sin traza de pila: puede incluir respuestas del proveedor.
                logger.error("Error en el pipeline SSE (%s): %s", codigo, type(exc).__name__)
                cuota.cerrar(collector, inicio, "fallida", codigo)
                await queue.put({"status": "error", "code": codigo, "message": mensaje})
            finally:
                await queue.put(None)

        task = asyncio.create_task(run_pipeline())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield _sse_event(item)
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    return StreamingResponse(generador_eventos(), media_type="text/event-stream")
