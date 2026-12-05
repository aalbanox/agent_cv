"""Recolector de metadatos de una ejecución (RF36, RN16).

Solo guarda nombres de agente, proveedor, modelo, estados, duraciones y
contadores. Nunca recibe texto del CV, prompts ni respuestas.
"""
import threading
from collections.abc import Callable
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
    def __init__(self, al_aviso: Callable[[dict], None] | None = None) -> None:
        self._eventos: list[EventoTraza] = []
        self._lock = threading.Lock()
        self._al_aviso = al_aviso

    def avisar(self, aviso: dict) -> None:
        """Entrega en vivo un reintento o un cambio de proveedor (RF38, RF39)."""
        if self._al_aviso is None:
            return
        try:
            self._al_aviso(aviso)
        except RuntimeError:
            # Un hilo abandonado puede avisar cuando el flujo ya se cerró.
            pass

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


def avisar_reintento(agente: str, intento: int) -> None:
    _avisar(
        {
            "status": "reintento",
            "message": f"Un agente tardó demasiado. Se intenta de nuevo (intento {intento}).",
            "agente": agente,
            "intento": intento,
        }
    )


def avisar_cambio_proveedor(proveedor: str) -> None:
    _avisar(
        {
            "status": "cambio_proveedor",
            "message": "El proveedor principal de IA no respondió bien. Se usa el de respaldo.",
            "agente": _AGENTE.get(),
            "proveedor": proveedor,
        }
    )


def _avisar(aviso: dict) -> None:
    recolector = _RECOLECTOR.get()
    if recolector is not None:
        recolector.avisar(aviso)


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
