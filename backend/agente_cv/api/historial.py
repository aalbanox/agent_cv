"""Historial y comparación de versiones (CU08, RF24, RF26). Sin puntajes."""
from difflib import SequenceMatcher

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select

from agente_cv.adapters.exporter import DocumentExporter
from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.adaptations import _mapa_cv, _restaurar_valores
from agente_cv.api.master_cv_routes import get_cipher, get_masker, get_repo
from agente_cv.api.routes import verify_read_rate_limit
from agente_cv.db import models as m
from agente_cv.export_text import reordenar_secciones
from agente_cv.ports.documents import Formato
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
    incluir_versiones: bool = Query(False),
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
    version = m.VersionCV
    consulta_versiones = (
        select(version.id, version.adaptacion_id, version.numero, version.fecha, version.idioma, version.longitud)
        .join(m.Adaptacion, m.Adaptacion.id == version.adaptacion_id)
        .where(m.Adaptacion.usuario_id == repo.usuario_id)
        .order_by(version.numero.desc())
    )
    if oferta_id:
        consulta_versiones = consulta_versiones.where(m.Adaptacion.oferta_id == oferta_id)

    versiones: dict[str, list[dict]] = {}
    for fila in repo.session.execute(consulta_versiones):
        versiones.setdefault(fila.adaptacion_id, []).append(
            {"id": fila.id, "numero": fila.numero, "fecha": fila.fecha.isoformat(),
             "idioma": fila.idioma, "longitud": fila.longitud}
        )
    return {
        "adaptaciones": [
            {
                "adaptacion_id": adaptacion.id,
                "fecha": adaptacion.fecha.isoformat(),
                "estado": adaptacion.estado,
                "oferta": {"id": oferta.id, "puesto": oferta.puesto, "empresa": oferta.empresa},
                "cv": {"id": adaptacion.cv_id, "nombre_archivo": nombre},
                "total_versiones": len(versiones.get(adaptacion.id, [])),
                **({"versiones": versiones.get(adaptacion.id, [])} if incluir_versiones else {}),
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
        version, adaptacion, mapa = _version_con_mapa(repo, cipher, version_id)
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


def _version_con_mapa(
    repo: SQLRepository, cipher: Fernet, version_id: str, adaptacion_id: str | None = None
) -> tuple[m.VersionCV, m.Adaptacion, dict[str, str]]:
    version = repo.get(m.VersionCV, version_id)
    if version is None or (adaptacion_id is not None and version.adaptacion_id != adaptacion_id):
        raise HTTPException(404, "Versión no encontrada.")
    adaptacion = repo.get(m.Adaptacion, version.adaptacion_id)
    cv = repo.get(m.CV, adaptacion.cv_id) if adaptacion else None
    if cv is None:
        raise HTTPException(404, "Versión no encontrada.")
    return version, adaptacion, _mapa_cv(cv, cipher)


@router.get("/{adaptacion_id}/versiones/{version_id}")
def consultar_version(
    adaptacion_id: str,
    version_id: str,
    response: Response,
    _: None = Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    cipher: Fernet = Depends(get_cipher),
    masker: MaskerPort = Depends(get_masker),
) -> dict:
    version, _adaptacion, mapa = _version_con_mapa(repo, cipher, version_id, adaptacion_id)
    response.headers["Cache-Control"] = "private, no-store"
    return {**_resumen_version(version), "contenido": masker.restore(version.contenido, mapa)}


@router.get("/{adaptacion_id}/versiones/{version_id}/archivo")
def descargar_version(
    adaptacion_id: str,
    version_id: str,
    formato: Formato = "pdf",
    _: None = Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    cipher: Fernet = Depends(get_cipher),
    masker: MaskerPort = Depends(get_masker),
) -> Response:
    version, _adaptacion, mapa = _version_con_mapa(repo, cipher, version_id, adaptacion_id)
    plantilla = repo.get_template(version.plantilla_id) if version.plantilla_id else None
    orden = list(plantilla.orden_secciones or []) if plantilla else []
    texto = reordenar_secciones(version.contenido, orden)
    try:
        archivo = DocumentExporter().export(
            masker.restore(texto, mapa), formato, plantilla=version.plantilla_clave, idioma=version.idioma
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    return Response(
        content=archivo.contenido,
        media_type=archivo.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="cv-version-{version.numero}.{formato}"',
            "Cache-Control": "private, no-store",
        },
    )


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
