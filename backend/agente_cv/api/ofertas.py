"""Ofertas guardadas, por lote y ordenadas frente a un CV (RF07, RF08, RF20)."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.errors import ErrorApi
from agente_cv.api.master_cv_routes import get_repo
from agente_cv.api.routes import verify_rate_limit, verify_read_rate_limit
from agente_cv.db import models as m
from agente_cv.services import url_segura
from agente_cv.services.ranking import ordenar

router = APIRouter(prefix="/api/v1", tags=["Ofertas"])

MAX_LOTE = 5
MENSAJE_ENLACE = "No se pudo leer la oferta desde ese enlace. Pega el texto de la oferta."


class OfertaNueva(BaseModel):
    tipo: Literal["texto", "enlace"]
    contenido: str = Field(..., min_length=1, max_length=100_000)


class Lote(BaseModel):
    ofertas: list[OfertaNueva] = Field(..., min_length=1)


class SolicitudRanking(BaseModel):
    cv_id: UUID
    oferta_ids: list[UUID] = Field(..., min_length=2, max_length=20)


def get_lector_enlaces():
    return url_segura.leer_oferta


def _salida(oferta: m.Oferta, adaptaciones: int = 0, *, completa: bool = False) -> dict:
    datos = {
        "id": oferta.id, "origen": oferta.origen, "puesto": oferta.puesto,
        "empresa": oferta.empresa, "enlace": oferta.enlace, "fecha": oferta.fecha,
        "extracto": oferta.texto[:200], "adaptaciones": adaptaciones,
    }
    if completa:
        datos["texto"] = oferta.texto
    return datos


def _crear(repo: SQLRepository, dato: OfertaNueva, lector) -> m.Oferta:
    contenido = dato.contenido.strip()
    if not contenido:
        raise ErrorApi(422, "OFERTA_VACIA", "La oferta no puede estar vacía.")
    enlace = None
    if dato.tipo == "enlace":
        try:
            titulo, texto = lector(contenido)
        except url_segura.EnlaceNoLegible:
            raise ErrorApi(422, "ENLACE_NO_LEGIBLE", MENSAJE_ENLACE) from None
        enlace = contenido
    else:
        titulo, texto = "", contenido
    puesto = (titulo or texto.splitlines()[0]).strip()[:120]
    return repo.add(m.Oferta(origen=dato.tipo, texto=texto, enlace=enlace, puesto=puesto))


@router.post("/ofertas", status_code=201)
def crear_oferta(
    dato: OfertaNueva,
    _=Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    lector=Depends(get_lector_enlaces),
):
    oferta = _crear(repo, dato, lector)
    salida = _salida(oferta, completa=True)
    repo.session.commit()
    return salida


@router.post("/ofertas/lote")
def crear_lote(
    lote: Lote,
    _=Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    lector=Depends(get_lector_enlaces),
):
    if len(lote.ofertas) > MAX_LOTE:
        raise ErrorApi(422, "LOTE_EXCEDIDO", f"El lote admite como máximo {MAX_LOTE} ofertas.")
    resultados = []
    for indice, dato in enumerate(lote.ofertas):
        try:
            oferta = _crear(repo, dato, lector)
        except ErrorApi as error:
            resultados.append({"indice": indice, "estado": "fallida", "error": error.error})
            continue
        resultados.append({"indice": indice, "estado": "guardada", "oferta": _salida(oferta)})
        repo.session.commit()
    guardadas = sum(r["estado"] == "guardada" for r in resultados)
    estado = "completo" if guardadas == len(resultados) else "parcial" if guardadas else "fallido"
    return {"estado": estado, "guardadas": guardadas, "total": len(resultados), "resultados": resultados}


@router.get("/ofertas")
def listar_ofertas(
    response: Response,
    _=Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
):
    response.headers["Cache-Control"] = "no-store"
    conteo = dict(repo.session.execute(
        select(m.Adaptacion.oferta_id, func.count())
        .where(m.Adaptacion.usuario_id == repo.usuario_id)
        .group_by(m.Adaptacion.oferta_id)
    ).all())
    ofertas = repo.session.scalars(
        select(m.Oferta).where(m.Oferta.usuario_id == repo.usuario_id)
        .order_by(m.Oferta.fecha.desc(), m.Oferta.id)
    )
    return [_salida(o, conteo.get(o.id, 0)) for o in ofertas]


def _oferta(repo: SQLRepository, oferta_id: str) -> m.Oferta:
    oferta = repo.get(m.Oferta, oferta_id)
    if oferta is None:
        raise ErrorApi(404, "OFERTA_NO_ENCONTRADA", "Oferta no encontrada.")
    return oferta


@router.get("/ofertas/{oferta_id}")
def ver_oferta(oferta_id: str, response: Response, _=Depends(verify_read_rate_limit),
               repo: SQLRepository = Depends(get_repo)):
    response.headers["Cache-Control"] = "no-store"
    return _salida(_oferta(repo, oferta_id), completa=True)


@router.delete("/ofertas/{oferta_id}", status_code=204)
def borrar_oferta(oferta_id: str, _=Depends(verify_rate_limit), repo: SQLRepository = Depends(get_repo)):
    """Borra la oferta junto con sus adaptaciones y versiones."""
    repo.session.delete(_oferta(repo, oferta_id))
    repo.session.commit()
    return Response(status_code=204)


@router.post("/ranking")
def ranking(solicitud: SolicitudRanking, response: Response, _=Depends(verify_read_rate_limit),
            repo: SQLRepository = Depends(get_repo)):
    """Ordena ofertas con análisis ya guardados. No llama a ningún modelo."""
    response.headers["Cache-Control"] = "no-store"
    cv = repo.get(m.CV, str(solicitud.cv_id))
    if cv is None:
        raise ErrorApi(404, "CV_NO_ENCONTRADO", "CV no encontrado.")
    ids = list(dict.fromkeys(str(i) for i in solicitud.oferta_ids))
    if len(ids) < 2:
        raise ErrorApi(422, "OFERTAS_INSUFICIENTES", "Elige al menos dos ofertas distintas.")
    ofertas = [_oferta(repo, i) for i in ids]
    return ordenar(repo, cv, ofertas)
