import asyncio
import logging
from typing import Any, Optional, Type, TypeVar
from pydantic import BaseModel

from agente_cv.ports.llm import LLMPort

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class OrchestratorService:
    """Orquestador técnico para ejecución paralela con timeouts y reintentos (T10)."""

    def __init__(
        self,
        llm: LLMPort,
        *,
        max_reintentos: int = 2,
        timeout_segundos: float = 60.0,
    ):
        if max_reintentos < 1:
            raise ValueError("max_reintentos debe ser al menos 1.")
        if timeout_segundos <= 0:
            raise ValueError("timeout_segundos debe ser mayor que cero.")
        self.llm = llm
        self.max_reintentos = max_reintentos
        self.timeout_segundos = timeout_segundos

    async def _ejecutar_con_timeout_y_reintentos(
        self,
        prompt: str,
        esquema: Type[T],
        system_instruction: Optional[str] = None,
        *,
        task_index: int = 0,
    ) -> dict[str, Any]:
        ultimo_error: Optional[Exception] = None
        for intento in range(self.max_reintentos):
            try:
                raw = await asyncio.wait_for(
                    asyncio.to_thread(
                        self.llm.generar, prompt, esquema, system_instruction
                    ),
                    timeout=self.timeout_segundos,
                )
                return esquema.model_validate(raw).model_dump()
            except asyncio.TimeoutError as exc:
                ultimo_error = exc
                logger.warning(
                    "Timeout en tarea %s (intento %s/%s).",
                    task_index,
                    intento + 1,
                    self.max_reintentos,
                )
            except Exception as exc:
                ultimo_error = exc
                logger.warning(
                    "Error %s en tarea %s (intento %s/%s).",
                    type(exc).__name__,
                    task_index,
                    intento + 1,
                    self.max_reintentos,
                )

        raise RuntimeError(
            f"Fallo en tarea {task_index} tras {self.max_reintentos} intentos "
            f"({type(ultimo_error).__name__ if ultimo_error else 'Error desconocido'})."
        )

    async def procesar_en_paralelo(
        self, tareas: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        tareas_async = [
            self._ejecutar_con_timeout_y_reintentos(
                prompt=tarea["prompt"],
                esquema=tarea["esquema"],
                system_instruction=tarea.get("system_instruction"),
                task_index=idx,
            )
            for idx, tarea in enumerate(tareas)
        ]

        resultados = await asyncio.gather(*tareas_async, return_exceptions=True)

        resultados_finales: list[dict[str, Any]] = []
        for idx, res in enumerate(resultados):
            if isinstance(res, Exception):
                logger.error("Tarea %s falló definitivamente: %s", idx, type(res).__name__)
                resultados_finales.append({"error": str(res)})
            else:
                resultados_finales.append(res)

        return resultados_finales
