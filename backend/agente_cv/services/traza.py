"""Recolector de metadatos de una ejecución (RF36, RN16).

Solo guarda nombres de agente, proveedor, modelo, estados, duraciones y
contadores. Nunca recibe texto del CV, prompts ni respuestas.
"""
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class EventoTraza:
    agente: str
    estado: str
    duracion_ms: int
    intento: int = 1
    proveedor: str | None = None
    modelo: str | None = None
    tokens: int | None = None


class RecolectorTraza:
    def __init__(self) -> None:
        self._eventos: list[EventoTraza] = []
        self._lock = threading.Lock()

    def agregar(self, evento: EventoTraza) -> None:
        with self._lock:
            self._eventos.append(evento)

    @property
    def eventos(self) -> list[EventoTraza]:
        with self._lock:
            return list(self._eventos)

    @property
    def llamadas_a_proveedor(self) -> int:
        return sum(1 for evento in self.eventos if evento.proveedor)


_RECOLECTOR: ContextVar[RecolectorTraza | None] = ContextVar("recolector", default=None)
_AGENTE: ContextVar[str] = ContextVar("agente", default="desconocido")


@contextmanager
def recolectar(recolector: RecolectorTraza):
    token = _RECOLECTOR.set(recolector)
    try:
        yield recolector
    finally:
        _RECOLECTOR.reset(token)


@contextmanager
def como_agente(nombre: str):
    token = _AGENTE.set(nombre)
    try:
        yield
    finally:
        _AGENTE.reset(token)


def registrar_agente(agente: str, estado: str, duracion_ms: int, intento: int) -> None:
    recolector = _RECOLECTOR.get()
    if recolector is not None:
        recolector.agregar(EventoTraza(agente, estado, duracion_ms, intento))


def registrar_llamada(
    *,
    proveedor: str,
    modelo: str,
    estado: str,
    duracion_ms: int,
    intento: int,
    tokens: int | None,
) -> None:
    recolector = _RECOLECTOR.get()
    if recolector is not None:
        recolector.agregar(
            EventoTraza(_AGENTE.get(), estado, duracion_ms, intento, proveedor, modelo, tokens)
        )
