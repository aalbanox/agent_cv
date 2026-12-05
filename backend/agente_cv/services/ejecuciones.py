"""Cuota diaria por usuario (RN11) y traza persistida por ``trace_id`` (RN16)."""
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from agente_cv.db import models as m
from agente_cv.ports.llm import (
    InvalidLLMResponse,
    ProveedoresNoDisponibles,
    ProveedorNoConfigurado,
)
from agente_cv.services._llm_helpers import StructuredOutputError
from agente_cv.services.orchestrator import TiempoAgotado
from agente_cv.services.traza import RecolectorTraza

logger = logging.getLogger("agente_cv.traza")

LIMITE_DIARIO = 10


class LimiteDiarioAlcanzado(Exception):
    def __init__(self, renueva: datetime):
        self.renueva = renueva
        super().__init__("Límite diario alcanzado.")


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def zona_del_limite() -> timezone:
    """El día se cuenta en hora de Lima (UTC-5) salvo configuración."""
    horas = float(os.getenv("LIMITE_DIARIO_UTC_OFFSET") or -5)
    return timezone(timedelta(hours=horas))


def ventana_del_dia(ahora: datetime) -> tuple[datetime, datetime]:
    local = ahora.astimezone(zona_del_limite())
    inicio = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return inicio.astimezone(timezone.utc), (inicio + timedelta(days=1)).astimezone(timezone.utc)


def usadas_hoy(
    session: Session, usuario_id: str, ahora: datetime, tipo: str = "adaptacion"
) -> int:
    """Una ejecución fallida solo consume cupo si llegó a llamar a un proveedor."""
    inicio, fin = ventana_del_dia(ahora)
    return session.scalar(
        select(func.count())
        .select_from(m.Ejecucion)
        .where(
            m.Ejecucion.usuario_id == usuario_id,
            m.Ejecucion.tipo == tipo,
            m.Ejecucion.fecha >= inicio,
            m.Ejecucion.fecha < fin,
            or_(m.Ejecucion.estado != "fallida", m.Ejecucion.llamadas > 0),
        )
    )


def reservar(session: Session, usuario_id: str, tipo: str, ahora: datetime) -> m.Ejecucion:
    """Registra el inicio y confirma de inmediato, antes de llamar a un LLM."""
    session.scalar(select(m.Usuario.id).where(m.Usuario.id == usuario_id).with_for_update())
    ejecucion = m.Ejecucion(usuario_id=usuario_id, tipo=tipo, fecha=ahora.astimezone(timezone.utc))
    session.add(ejecucion)
    # Insertar antes de contar serializa las reservas concurrentes en SQLite.
    session.flush()
    # Cada tipo (adaptación, carta, entrevista) tiene su propio cupo diario.
    if usadas_hoy(session, usuario_id, ahora, tipo) > LIMITE_DIARIO:
        session.rollback()
        raise LimiteDiarioAlcanzado(ventana_del_dia(ahora)[1].astimezone(zona_del_limite()))
    session.commit()
    return ejecucion


def finalizar(
    session: Session,
    ejecucion_id: str,
    recolector: RecolectorTraza,
    *,
    inicio: float,
    estado: str,
    codigo_error: str | None = None,
    adaptacion_id: str | None = None,
) -> None:
    """Añade la traza a la transacción en curso; quien llama confirma."""
    ejecucion = session.get(m.Ejecucion, ejecucion_id)
    if ejecucion is None:
        # La cuenta se borró mientras se procesaba.
        return
    ejecucion.estado = estado
    ejecucion.codigo_error = codigo_error
    ejecucion.adaptacion_id = adaptacion_id
    ejecucion.duracion_ms = max(0, int((time.monotonic() - inicio) * 1000))
    ejecucion.llamadas = recolector.llamadas_a_proveedor
    _registrar_eventos(session, ejecucion, recolector, adaptacion_id, desde=1)
    logger.info(
        json.dumps(
            {
                "trace_id": ejecucion.trace_id,
                "tipo": ejecucion.tipo,
                "estado": estado,
                "codigo": codigo_error,
                "duracion_ms": ejecucion.duracion_ms,
                "llamadas": ejecucion.llamadas,
            }
        )
    )


def _registrar_eventos(
    session: Session,
    ejecucion: m.Ejecucion,
    recolector: RecolectorTraza,
    adaptacion_id: str | None,
    *,
    desde: int,
) -> None:
    for orden, evento in enumerate(recolector.eventos, desde):
        metricas = {"orden": orden, "intento": evento.intento}
        if evento.tokens is not None:
            metricas["tokens"] = evento.tokens
        session.add(
            m.RegistroEjecucion(
                adaptacion_id=adaptacion_id,
                ejecucion_id=ejecucion.id,
                trace_id=ejecucion.trace_id,
                agente=evento.agente,
                proveedor=evento.proveedor,
                modelo=evento.modelo,
                estado=evento.estado[:30],
                duracion_ms=evento.duracion_ms,
                entrada_resumida={},
                salida=metricas,
            )
        )


def sumar_a_la_traza(
    session: Session, trace_id: str, recolector: RecolectorTraza, adaptacion_id: str
) -> None:
    """Añade llamadas a una ejecución ya contada: no consume otro cupo."""
    ejecucion = session.scalar(select(m.Ejecucion).where(m.Ejecucion.trace_id == trace_id))
    if ejecucion is None:
        return
    previos = session.scalar(
        select(func.count()).select_from(m.RegistroEjecucion)
        .where(m.RegistroEjecucion.ejecucion_id == ejecucion.id)
    )
    ejecucion.llamadas += recolector.llamadas_a_proveedor
    _registrar_eventos(session, ejecucion, recolector, adaptacion_id, desde=previos + 1)


def clasificar_error(exc: Exception, mensaje_generico: str) -> tuple[str, str]:
    """Código y mensaje seguros; nunca incluye el texto de la excepción."""
    if isinstance(exc, TiempoAgotado):
        limite = "de la adaptación completa" if exc.total else "de uno de los agentes"
        return "tiempo_agotado", f"Se superó el tiempo máximo {limite}. Inténtalo de nuevo."
    if isinstance(exc, ProveedoresNoDisponibles):
        return (
            "proveedores_no_disponibles",
            "Los proveedores de IA no respondieron. No se generó ningún resultado.",
        )
    if isinstance(exc, ProveedorNoConfigurado):
        return "proveedor_no_configurado", "El servidor no tiene un proveedor de IA configurado."
    if isinstance(exc, (StructuredOutputError, InvalidLLMResponse)):
        return "respuesta_invalida", "La IA devolvió una respuesta no válida. Inténtalo de nuevo."
    return "adaptacion_fallida", mensaje_generico
