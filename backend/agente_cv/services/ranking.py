"""Orden de ofertas por evidencia en el CV, sin cifras ni llamadas a un modelo (RF20)."""
from pydantic import ValidationError
from sqlalchemy import select

from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.errors import ErrorApi
from agente_cv.db import models as m
from agente_cv.schemas.analysis import CVAnalizado, OfertaAnalizada
from agente_cv.schemas.comparison import ComparacionInput
from agente_cv.services.comparator import RuleComparator


def _analisis(repo: SQLRepository, clave: str, esquema, filtro):
    """Análisis guardado más reciente que cumpla el filtro."""
    filas = repo.session.scalars(
        select(m.Adaptacion)
        .where(m.Adaptacion.usuario_id == repo.usuario_id, filtro)
        .order_by(m.Adaptacion.fecha.desc(), m.Adaptacion.id)
    )
    for fila in filas:
        try:
            return esquema.model_validate((fila.resultado_json or {})[clave])
        except (KeyError, ValidationError):
            continue
    return None


def _proporcion(requisitos: list[dict], tipo: str) -> float:
    del_tipo = [r for r in requisitos if r["tipo"] == tipo]
    if not del_tipo:
        return 0.0
    return sum(r["estado"] == "con_evidencia" for r in del_tipo) / len(del_tipo)


def ordenar(repo: SQLRepository, cv: m.CV, ofertas: list[m.Oferta]) -> dict:
    perfil = _analisis(repo, "cv", CVAnalizado, m.Adaptacion.cv_id == cv.id)
    if perfil is None:
        raise ErrorApi(409, "CV_SIN_ANALISIS", "Adapta este CV al menos una vez antes de ordenar ofertas.")
    comparador = RuleComparator()
    evaluadas, sin_analizar = [], []
    for oferta in ofertas:
        resumen = {"oferta_id": oferta.id, "puesto": oferta.puesto, "empresa": oferta.empresa}
        analizada = _analisis(repo, "oferta", OfertaAnalizada, m.Adaptacion.oferta_id == oferta.id)
        if analizada is None or not analizada.requisitos:
            sin_analizar.append(resumen)
            continue
        comparacion = comparador.compare(ComparacionInput(cv=perfil, oferta=analizada))
        requisitos = [{
            "termino": r.termino,
            "tipo": r.tipo,
            "estado": "con_evidencia" if r.cumple else "sin_evidencia" if r.cumple is None else "por_debajo",
            "evidencia": r.evidencia_cv,
        } for r in comparacion.requisitos_evaluados]
        clave = (
            -_proporcion(requisitos, "obligatorio"),
            sum(r["tipo"] == "obligatorio" and r["estado"] != "con_evidencia" for r in requisitos),
            -_proporcion(requisitos, "deseable"),
            oferta.fecha.isoformat(),
            oferta.id,
        )
        incierta = any(r["estado"] == "sin_evidencia" for r in requisitos)
        evaluadas.append((clave, {**resumen, "requisitos": requisitos, "incierta": incierta}))
    evaluadas.sort(key=lambda par: par[0])
    orden = [{"posicion": i, **datos} for i, (_, datos) in enumerate(evaluadas, 1)]
    return {
        "preliminar": True,
        "orden_incierto": any(o["incierta"] for o in orden),
        "ofertas": orden,
        "sin_analizar": sin_analizar,
    }
