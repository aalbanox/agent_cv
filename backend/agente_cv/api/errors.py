"""Errores de API con código estable, sin romper el campo ``detail``."""
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


class ErrorApi(HTTPException):
    def __init__(
        self,
        status_code: int,
        codigo: str,
        mensaje: str,
        *,
        trace_id: str | None = None,
        extra: dict | None = None,
    ):
        super().__init__(status_code=status_code, detail=mensaje)
        self.error = {"codigo": codigo, "mensaje": mensaje, "trace_id": trace_id, **(extra or {})}


async def manejar_error_api(_: Request, exc: ErrorApi) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "error": exc.error},
    )
