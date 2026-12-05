"""Orquestador técnico: paralelismo, secuencia, reintentos y plazos (T10, RN10).

Trabaja con funciones, no con subagentes concretos: agregar un subagente no
requiere modificar este módulo (RNF07).
"""
import asyncio
import logging
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, TypeVar

from agente_cv.services import traza

logger = logging.getLogger(__name__)

R = TypeVar("R")

TIMEOUT_SUBAGENTE_SEGUNDOS = 30.0
TIMEOUT_TOTAL_SEGUNDOS = 180.0
MAX_INTENTOS_POR_TIEMPO = 2


@dataclass(frozen=True)
class LimitesEjecucion:
    timeout_subagente: float = TIMEOUT_SUBAGENTE_SEGUNDOS
    timeout_total: float = TIMEOUT_TOTAL_SEGUNDOS
    max_intentos: int = MAX_INTENTOS_POR_TIEMPO

    def __post_init__(self) -> None:
        if self.timeout_subagente <= 0 or self.timeout_total <= 0:
            raise ValueError("Los plazos deben ser mayores que cero.")
        if self.max_intentos < 1:
            raise ValueError("max_intentos debe ser al menos 1.")


class TiempoAgotado(RuntimeError):
    """Un subagente o la ejecución completa superaron su plazo."""

    def __init__(self, agente: str, *, total: bool):
        self.agente = agente
        self.total = total
        ambito = "la ejecución completa" if total else f"el subagente {agente}"
        super().__init__(f"Se agotó el tiempo de {ambito}.")


class Coordinacion:
    """Una ejecución con plazo total propio."""

    def __init__(self, limites: LimitesEjecucion):
        self.limites = limites
        self._fin = time.monotonic() + limites.timeout_total

    def _restante(self) -> float:
        return self._fin - time.monotonic()

    async def ejecutar(self, agente: str, funcion: Callable[[], R]) -> R:
        """Ejecuta un subagente bloqueante; solo reintenta si agotó su tiempo.

        Un hilo en curso no puede interrumpirse: su resultado se descarta, se marca
        como abandonado para que no inicie más llamadas y los clientes LLM tienen su
        propio límite de red.
        """
        for intento in range(1, self.limites.max_intentos + 1):
            restante = self._restante()
            if restante <= 0:
                raise TiempoAgotado(agente, total=True)
            plazo = min(self.limites.timeout_subagente, restante)
            inicio = time.monotonic()
            abandonado = threading.Event()
            try:
                with traza.como_agente(agente, abandonado):
                    resultado = await asyncio.wait_for(asyncio.to_thread(funcion), plazo)
            except asyncio.CancelledError:
                abandonado.set()
                raise
            except TimeoutError:
                abandonado.set()
                duracion = _milisegundos(inicio)
                traza.registrar_agente(agente, "tiempo_agotado", duracion, intento)
                logger.warning("Tiempo agotado en %s (intento %s).", agente, intento)
                if self._restante() <= 0:
                    raise TiempoAgotado(agente, total=True) from None
                if intento < self.limites.max_intentos:
                    traza.avisar_reintento(agente, intento + 1)
                continue
            except Exception:
                traza.registrar_agente(agente, "error", _milisegundos(inicio), intento)
                raise
            traza.registrar_agente(agente, "ok", _milisegundos(inicio), intento)
            return resultado
        raise TiempoAgotado(agente, total=False)

    async def en_paralelo(
        self, tareas: Mapping[str, Callable[[], Any]]
    ) -> dict[str, Any]:
        """Ejecuta subagentes independientes; si uno falla, cancela el resto."""
        pendientes = {
            nombre: asyncio.ensure_future(self.ejecutar(nombre, funcion))
            for nombre, funcion in tareas.items()
        }
        try:
            await asyncio.gather(*pendientes.values())
        finally:
            for tarea in pendientes.values():
                tarea.cancel()
            await asyncio.gather(*pendientes.values(), return_exceptions=True)
        return {nombre: tarea.result() for nombre, tarea in pendientes.items()}


class OrchestratorService:
    def __init__(self, limites: LimitesEjecucion | None = None):
        self.limites = limites or LimitesEjecucion()

    def iniciar(self) -> Coordinacion:
        return Coordinacion(self.limites)


def _milisegundos(inicio: float) -> int:
    return max(0, int((time.monotonic() - inicio) * 1000))
