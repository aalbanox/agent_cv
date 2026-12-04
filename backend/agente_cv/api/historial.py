"""Historial y comparación de versiones (CU08, RF24, RF26). Sin puntajes."""
from difflib import SequenceMatcher

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.adaptations import _mapa_cv, _restaurar_valores
from agente_cv.api.master_cv_routes import get_cipher, get_masker, get_repo
from agente_cv.api.routes import verify_read_rate_limit
from agente_cv.db import models as m
from agente_cv.ports.masker import MaskerPort
from agente_cv.services.explicacion import ESTADO_PUNTAJE, explicar

# Se registra antes que las rutas de adaptación: «/comparar» no es un identificador.
router = APIRouter(prefix="/api/v1/adaptaciones", tags=["Historial"])


def _resumen_version(version: m.VersionCV) -> dict:
    explicacion = explicar(version.requisitos_json)
    return {
        "id": version.id,
        "adaptacion_id": version.adaptacion_id,
        "numero": version.numero,
        "fecha": version.fecha.isoformat(),
        "plantilla": version.plantilla_clave,
        "plantilla_id": version.plantilla_id,
        "idioma": version.idioma,
        "longitud": version.longitud,
        "resumen_requisitos": explicacion["resumen"] if explicacion else None,
    }


@router.get("")
def listar_adaptaciones(
    oferta_id: str | None = Query(None),
    _: None = Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
) -> dict:
    if oferta_id and repo.get(m.Oferta, oferta_id) is None:
        raise HTTPException(404, "Oferta no encontrada.")
    consulta = (
        select(m.Adaptacion, m.Oferta, m.CV.nombre_archivo)
        .join(m.Oferta, m.Oferta.id == m.Adaptacion.oferta_id)
        .join(m.CV, m.CV.id == m.Adaptacion.cv_id)
        .where(m.Adaptacion.usuario_id == repo.usuario_id)
        .order_by(m.Adaptacion.fecha.desc())
    )
    if oferta_id:
        consulta = consulta.where(m.Adaptacion.oferta_id == oferta_id)
    versiones: dict[str, int] = {}
    for version in repo.list(m.VersionCV):
        versiones[version.adaptacion_id] = versiones.get(version.adaptacion_id, 0) + 1
    return {
        "adaptaciones": [
            {
                "adaptacion_id": adaptacion.id,
                "fecha": adaptacion.fecha.isoformat(),
                "estado": adaptacion.estado,
                "oferta": {"id": oferta.id, "puesto": oferta.puesto, "empresa": oferta.empresa},
                "cv": {"id": adaptacion.cv_id, "nombre_archivo": nombre},
                "total_versiones": versiones.get(adaptacion.id, 0),
            }
            for adaptacion, oferta, nombre in repo.session.execute(consulta)
        ],
        "puntaje": ESTADO_PUNTAJE,
    }


@router.get("/comparar")
def comparar_versiones(
    a: str = Query(...),
    b: str = Query(...),
    _: None = Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    cipher: Fernet = Depends(get_cipher),
    masker: MaskerPort = Depends(get_masker),
) -> dict:
    lados = []
    for version_id in (a, b):
        version = repo.get(m.VersionCV, version_id)
        adaptacion = repo.get(m.Adaptacion, version.adaptacion_id) if version else None
        cv = repo.get(m.CV, adaptacion.cv_id) if adaptacion else None
        if cv is None:
            raise HTTPException(404, "Versión no encontrada.")
        mapa = _mapa_cv(cv, cipher)
        lados.append(
            {
                "version": version,
                "oferta_id": adaptacion.oferta_id,
                "contenido": masker.restore(version.contenido, mapa),
                "requisitos": _restaurar_valores(version.requisitos_json or [], masker, mapa),
            }
        )
    primera, segunda = lados
    misma_oferta = primera["oferta_id"] == segunda["oferta_id"]
    return {
        "a": {**_resumen_version(primera["version"]), "contenido": primera["contenido"]},
        "b": {**_resumen_version(segunda["version"]), "contenido": segunda["contenido"]},
        "misma_oferta": misma_oferta,
        "diferencias": _diferencias(primera["contenido"], segunda["contenido"]),
        # Entre ofertas distintas los requisitos no son comparables.
        "requisitos": _requisitos(primera["requisitos"], segunda["requisitos"]) if misma_oferta else [],
        "puntaje": ESTADO_PUNTAJE,
    }


@router.get("/{adaptacion_id}/versiones")
def listar_versiones(
    adaptacion_id: str,
    _: None = Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
) -> dict:
    if repo.get(m.Adaptacion, adaptacion_id) is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    versiones = sorted(repo.list(m.VersionCV, adaptacion_id=adaptacion_id), key=lambda v: v.numero)
    return {"versiones": [_resumen_version(v) for v in versiones], "puntaje": ESTADO_PUNTAJE}


def _diferencias(antes: str, despues: str) -> list[dict]:
    """Bloques de líneas que cambian, en orden de lectura."""
    a, b = antes.splitlines(), despues.splitlines()
    tipos = {"replace": "cambiado", "delete": "quitado", "insert": "agregado"}
    return [
        {"tipo": tipos[op], "antes": a[i1:i2], "despues": b[j1:j2]}
        for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
        if op != "equal"
    ]


def _requisitos(primeros: list[dict], segundos: list[dict]) -> list[dict]:
    def por_clave(lista: list[dict]) -> dict:
        detalle = explicar(lista)["requisitos"]
        return {(r["tipo"], r["dimension"], r["termino"]): r["estado"] for r in detalle}

    a, b = por_clave(primeros), por_clave(segundos)
    return [
        {
            "tipo": tipo,
            "dimension": dimension,
            "termino": termino,
            "estado_a": a.get((tipo, dimension, termino)),
            "estado_b": b.get((tipo, dimension, termino)),
        }
        for tipo, dimension, termino in dict.fromkeys([*a, *b])
    ]
