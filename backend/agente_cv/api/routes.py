import asyncio
from collections import defaultdict, deque
import hmac
import json
import logging
import os
import time
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from cryptography.fernet import Fernet

from agente_cv.adapters.parser import DocumentParser
from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.master_cv_routes import get_cipher, get_repo
from agente_cv.services.master_cv import MasterCVService
from pydantic import BaseModel, Field, field_validator

from agente_cv.adapters.llm_adapter import LLMAdapter
from agente_cv.adapters.masker import RegexMasker
from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.analysis import IdiomaDocumento
from agente_cv.schemas.rewriting import ModoRigor
from agente_cv.services.pipeline import AdaptationPipelineService
from agente_cv.core.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()

RATE_LIMIT_MAX_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 60.0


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


def get_llm() -> LLMPort:
    return LLMAdapter()


def get_pipeline(llm: LLMPort = Depends(get_llm)) -> AdaptationPipelineService:
    masker = RegexMasker()
    return AdaptationPipelineService(llm, masker)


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

    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(client_ip)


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
class PeticionAdaptacionCV(BaseModel):
    cv_id: str = Field(..., min_length=1, max_length=64)
    oferta_texto: str = Field(..., min_length=1, max_length=100_000)
    rigor: ModoRigor = "moderado"
    idioma: IdiomaDocumento = "es"

    @field_validator("oferta_texto")
    @classmethod
    def validar_oferta(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("La oferta no puede estar vacía.")
        return cleaned


@router.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


def _sse_event(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/api/adaptar")
async def adaptar_cv(
    peticion: PeticionAdaptacion,
    _: None = Depends(verify_access_and_rate_limit),
    usuario=Depends(get_current_user),
    pipeline: AdaptationPipelineService = Depends(get_pipeline),
) -> StreamingResponse:
    """Endpoint SSE (T17) que ejecuta análisis, reescritura y verificación."""

    async def generador_eventos() -> AsyncGenerator[str, None]:
        queue: asyncio.Queue[dict | None] = asyncio.Queue()

        async def on_progress(stage: str, message: str) -> None:
            await queue.put({"status": stage, "message": message})

        async def run_pipeline() -> None:
            try:
                await queue.put({"status": "iniciando", "message": "Recibiendo solicitud..."})
                resultado = await pipeline.run(
                    cv_texto=peticion.cv_texto,
                    oferta_texto=peticion.oferta_texto,
                    rigor=peticion.rigor,
                    idioma=peticion.idioma,
                    on_progress=on_progress,
                )
                await queue.put(
                    {
                        "status": "completado",
                        "resultado": resultado.model_dump(),
                    }
                )
            except Exception as exc:
                logger.exception("Error ejecutando pipeline SSE: %s", type(exc).__name__)
                await queue.put(
                    {
                        "status": "error",
                        "message": "No se pudo completar la adaptación del CV.",
                    }
                )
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

    return StreamingResponse(generador_eventos(), media_type="text/event-stream")

@router.post("/api/adaptar/cv")
async def adaptar_cv_desde_perfil(
    peticion: PeticionAdaptacionCV,
    _: None = Depends(verify_access_and_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    cipher: Fernet = Depends(get_cipher),
    pipeline: AdaptationPipelineService = Depends(get_pipeline),
) -> StreamingResponse:
    """Adapta un CV almacenado y protegido mediante su identificador."""

    try:
        servicio = MasterCVService(
            repo,
            DocumentParser(),
            RegexMasker(),
            cipher,
        )
        cv_enmascarado, mapa = servicio.get_masked_data(peticion.cv_id)

    except LookupError:
        raise HTTPException(404, "CV no encontrado.") from None
    except Exception as exc:
        logger.exception(
            "No se pudo recuperar el perfil: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            503,
            "No se pudo recuperar el perfil de forma segura.",
        ) from None

    async def generador_eventos() -> AsyncGenerator[str, None]:
        queue: asyncio.Queue[dict | None] = asyncio.Queue()

        async def on_progress(stage: str, message: str) -> None:
            await queue.put({"status": stage, "message": message})

        async def ejecutar() -> None:
            try:
                await queue.put({
                    "status": "iniciando",
                    "message": "Preparando CV almacenado...",
                })

                resultado = await pipeline.run_masked(
                    cv_texto_enmascarado=cv_enmascarado,
                    mapa=mapa,
                    oferta_texto=peticion.oferta_texto,
                    rigor=peticion.rigor,
                    idioma=peticion.idioma,
                    on_progress=on_progress,
                )

                await queue.put({
                    "status": "completado",
                    "resultado": resultado.model_dump(),
                })

            except Exception as exc:
                logger.exception(
                    "Error adaptando CV almacenado: %s",
                    type(exc).__name__,
                )
                await queue.put({
                    "status": "error",
                    "message": "No se pudo completar la adaptación del CV.",
                })
            finally:
                await queue.put(None)

        task = asyncio.create_task(ejecutar())

        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield _sse_event(item)
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        generador_eventos(),
        media_type="text/event-stream",
    )
