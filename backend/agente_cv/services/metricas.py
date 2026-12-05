"""Consultas de administración sobre metadatos de ejecución (RF36, RF40, RNF08).

Solo leen contadores, estados, duraciones y nombres técnicos. No devuelven
identificadores de usuario ni contenido de CV, ofertas, prompts o respuestas.
"""
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from agente_cv.db import models as m

COSTO_DESCONOCIDO = "desconocido"


def _utc(fecha: datetime) -> datetime:
    # SQLite devuelve las fechas sin zona; se guardan en UTC.
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=timezone.utc)


def _resumen(ejecucion: m.Ejecucion) -> dict:
    return {
        "trace_id": ejecucion.trace_id,
        "tipo": ejecucion.tipo,
        "estado": ejecucion.estado,
        "codigo_error": ejecucion.codigo_error,
        "fecha": _utc(ejecucion.fecha),
        "duracion_ms": ejecucion.duracion_ms,
        "llamadas": ejecucion.llamadas,
    }


def recientes(session: Session, limite: int) -> list[dict]:
    consulta = select(m.Ejecucion).order_by(m.Ejecucion.fecha.desc()).limit(limite)
    return [_resumen(ejecucion) for ejecucion in session.scalars(consulta)]


def traza_de(session: Session, trace_id: str) -> dict | None:
    ejecucion = session.scalar(select(m.Ejecucion).where(m.Ejecucion.trace_id == trace_id))
    if ejecucion is None:
        return None
    registros = session.scalars(
        select(m.RegistroEjecucion).where(m.RegistroEjecucion.ejecucion_id == ejecucion.id)
    ).all()
    eventos = [
        {
            # Lista blanca: ningún otro campo guardado sale por esta consulta.
            "orden": registro.salida.get("orden"),
            "intento": registro.salida.get("intento"),
            "tokens": registro.salida.get("tokens"),
            "agente": registro.agente,
            "estado": registro.estado,
            "proveedor": registro.proveedor,
            "modelo": registro.modelo,
            "duracion_ms": registro.duracion_ms,
        }
        for registro in registros
    ]
    eventos.sort(key=lambda evento: evento["orden"] or 0)
    return {"ejecucion": _resumen(ejecucion), "eventos": eventos}


def _percentil(valores: list[int], proporcion: float) -> int | None:
    """Percentil por rango más cercano: siempre es una duración observada."""
    if not valores:
        return None
    ordenados = sorted(valores)
    return ordenados[math.ceil(proporcion * len(ordenados)) - 1]


def resumen_metricas(session: Session, dias: int, ahora: datetime) -> dict:
    desde = ahora.astimezone(timezone.utc) - timedelta(days=dias)
    ejecuciones = session.execute(
        select(m.Ejecucion.estado, m.Ejecucion.tipo, m.Ejecucion.duracion_ms).where(
            m.Ejecucion.fecha >= desde
        )
    ).all()
    llamadas = session.execute(
        select(
            m.RegistroEjecucion.proveedor,
            m.RegistroEjecucion.estado,
            m.RegistroEjecucion.salida,
        ).where(
            m.RegistroEjecucion.fecha >= desde,
            m.RegistroEjecucion.proveedor.is_not(None),
        )
    ).all()

    por_estado = {"en_curso": 0, "completada": 0, "fallida": 0}
    por_tipo = {"adaptacion": 0, "carta": 0, "entrevista": 0}
    for estado, tipo, _ in ejecuciones:
        por_estado[estado] += 1
        por_tipo[tipo] += 1
    duraciones = [duracion for _, _, duracion in ejecuciones if duracion is not None]

    proveedores: dict[str, dict] = {}
    for proveedor, estado, salida in llamadas:
        datos = proveedores.setdefault(
            proveedor,
            {"proveedor": proveedor, "llamadas": 0, "fallidas": 0, "como_respaldo": 0,
             "tokens": None, "llamadas_con_tokens": 0},
        )
        datos["llamadas"] += 1
        datos["fallidas"] += estado != "success"
        # Un segundo intento de la misma llamada es el proveedor de respaldo.
        datos["como_respaldo"] += (salida.get("intento") or 1) > 1
        if salida.get("tokens") is not None:
            datos["tokens"] = (datos["tokens"] or 0) + salida["tokens"]
            datos["llamadas_con_tokens"] += 1

    return {
        "dias": dias,
        "ejecuciones": {"total": len(ejecuciones), "por_estado": por_estado, "por_tipo": por_tipo},
        "duracion_ms": {
            "muestras": len(duraciones),
            "media": round(sum(duraciones) / len(duraciones)) if duraciones else None,
            "p95": _percentil(duraciones, 0.95),
        },
        "proveedores": sorted(proveedores.values(), key=lambda datos: datos["proveedor"]),
        "costo": COSTO_DESCONOCIDO,
    }
