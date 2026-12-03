"""Adaptaciones persistidas, decisiones y exportación del CV."""
import asyncio
import copy
import json
import logging
import os
from collections.abc import AsyncGenerator
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from agente_cv.adapters.exporter import DocumentExporter
from agente_cv.adapters.parser import DocumentParser, InvalidCV, MAX_BYTES
from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.master_cv_routes import get_cipher, get_masker, get_repo
from agente_cv.api.routes import _sse_event, get_pipeline, verify_rate_limit
from agente_cv.db import models as m
from agente_cv.ports.masker import MaskerPort
from agente_cv.export_service import ExportService
from agente_cv.services.master_cv import MasterCVService
from agente_cv.services.pipeline import AdaptationPipelineService, ResultadoPipelineAdaptacion

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/adaptaciones", tags=["Adaptaciones"])


class DecisionCambio(BaseModel):
    estado: Literal["aprobado", "rechazado"]


class SolicitudExportacion(BaseModel):
    formato: Literal["pdf", "docx"]
    plantilla: Literal["clasica", "compacta"] = "clasica"
    idioma: Literal["es", "en"] = "es"
    longitud: Literal["original"] = "original"


def _restaurar_valores(value, masker: MaskerPort, mapa: dict[str, str]):
    if isinstance(value, str):
        return masker.restore(value, mapa)
    if isinstance(value, list):
        return [_restaurar_valores(item, masker, mapa) for item in value]
    if isinstance(value, dict):
        return {
            key: _restaurar_valores(item, masker, mapa)
            for key, item in value.items()
        }
    return value


def _ocultar_puntajes(result: dict) -> dict:
    result.pop("puntaje_inicial", None)
    comparison = result.get("comparacion_inicial")
    if isinstance(comparison, dict):
        comparison.pop("puntaje_inicial", None)
        for requirement in comparison.get("requisitos_evaluados", []):
            if isinstance(requirement, dict):
                requirement.pop("puntaje", None)
    return result


def _mapa_cv(cv: m.CV, cipher: Fernet) -> dict[str, str]:
    if cv.mapa_enmascarado_cifrado is None:
        raise HTTPException(409, "El CV debe cargarse de nuevo antes de usarlo.")
    try:
        value = json.loads(cipher.decrypt(cv.mapa_enmascarado_cifrado))
    except (InvalidToken, UnicodeDecodeError, json.JSONDecodeError):
        logger.error("No se pudo descifrar el mapa de un CV.")
        raise HTTPException(503, "No se pudo proteger o restaurar el perfil.") from None
    if not isinstance(value, dict) or any(
        not isinstance(key, str) or not isinstance(item, str)
        for key, item in value.items()
    ):
        logger.error("El mapa cifrado de un CV tiene un formato inválido.")
        raise HTTPException(503, "No se pudo proteger o restaurar el perfil.")
    return value


def _save_result(
    repo: SQLRepository,
    cv: m.CV,
    offer_text: str,
    rigor: str,
    idioma: str,
    result: ResultadoPipelineAdaptacion,
) -> tuple[m.Adaptacion, dict]:
    offer = repo.add(
        m.Oferta(
            origen="texto",
            texto=offer_text,
            puesto=result.oferta.puesto,
            empresa=result.oferta.empresa,
        )
    )
    adaptation = repo.add(
        m.Adaptacion(
            cv_id=cv.id,
            oferta_id=offer.id,
            estado=(
                "pendiente"
                if any(
                    item.estado not in {"aprobado", "rechazado", "bloqueado"}
                    for item in result.cambios
                )
                else "lista"
            ),
            puntaje_inicial=result.puntaje_inicial,
            opciones={"rigor": rigor, "idioma": idioma, "longitud": "original"},
        )
    )
    serialized = result.model_dump(mode="json")
    changes = []
    for item in result.cambios:
        change = repo.add(
            m.Cambio(
                adaptacion_id=adaptation.id,
                seccion=item.seccion,
                texto_original=item.texto_original,
                texto_propuesto=item.texto_propuesto,
                fuente=item.fuente,
                motivo=item.motivo,
                nivel_fidelidad=item.nivel_fidelidad,
                reintentos=item.reintentos,
                estado=item.estado,
                razon_verificacion=item.razon_verificacion,
            )
        )
        change_data = item.model_dump(mode="json")
        change_data["id"] = change.id
        changes.append(change_data)
    serialized["cambios"] = changes

    comparison = result.comparacion_inicial
    if comparison is not None:
        for item in comparison.requisitos_evaluados:
            repo.add(
                m.Requisito(
                    adaptacion_id=adaptation.id,
                    tipo=item.tipo,
                    termino=item.termino,
                    cumple=item.cumple,
                    dimension=item.dimension,
                    puntaje=item.puntaje,
                    evidencia_cv=item.evidencia_cv,
                )
            )
        for item in comparison.brechas:
            repo.add(
                m.Brecha(
                    adaptacion_id=adaptation.id,
                    requisito_faltante=item.requisito_faltante,
                    seccion_sugerida=item.seccion_sugerida,
                    prioridad=item.prioridad,
                )
            )
        for question in comparison.preguntas_aclaratorias:
            repo.add(m.Pregunta(adaptacion_id=adaptation.id, texto=question))
    adaptation.resultado_json = serialized
    repo.session.flush()
    return adaptation, serialized


def _adaptation_response(
    repo: SQLRepository,
    adaptation: m.Adaptacion,
    cipher: Fernet,
    masker: MaskerPort,
) -> dict:
    cv = repo.get(m.CV, adaptation.cv_id)
    offer = repo.get(m.Oferta, adaptation.oferta_id)
    if cv is None or offer is None or adaptation.resultado_json is None:
        raise HTTPException(404, "Adaptación no encontrada.")

    result = copy.deepcopy(adaptation.resultado_json)
    changes = {change.id: change for change in repo.list(m.Cambio, adaptacion_id=adaptation.id)}
    for item in result.get("cambios", []):
        persisted = changes.get(item.get("id"))
        if persisted is not None:
            item["estado"] = persisted.estado

    result = _restaurar_valores(result, masker, _mapa_cv(cv, cipher))
    _ocultar_puntajes(result)
    return {
        "adaptacion_id": adaptation.id,
        "estado": adaptation.estado,
        "oferta": {
            "id": offer.id,
            "puesto": offer.puesto,
            "empresa": offer.empresa,
            "texto": offer.texto,
        },
        "cv": {
            "id": cv.id,
            "nombre_archivo": cv.nombre_archivo,
            "analisis": result.get("cv"),
        },
        "resultado": result,
    }


def _restaurar_cv_para_exportacion(
    repo: SQLRepository,
    adaptacion_id: str,
    texto: str,
    cipher: Fernet,
    masker: MaskerPort,
) -> str:
    adaptation = repo.get(m.Adaptacion, adaptacion_id)
    if adaptation is None:
        raise LookupError("Recurso no encontrado.")
    cv = repo.get(m.CV, adaptation.cv_id)
    if cv is None:
        raise LookupError("Recurso no encontrado.")
    return masker.restore(texto, _mapa_cv(cv, cipher))


@router.post("")
async def crear_adaptacion(
    cv_archivo: UploadFile = File(...),
    oferta_texto: str = Form(..., min_length=1, max_length=100_000),
    rigor: Literal["moderado", "estricto"] = Form("moderado"),
    idioma: Literal["es", "en"] = Form("es"),
    _: None = Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    masker: MaskerPort = Depends(get_masker),
    cipher: Fernet = Depends(get_cipher),
    pipeline: AdaptationPipelineService = Depends(get_pipeline),
) -> StreamingResponse:
    offer_text = oferta_texto.strip()
    if not offer_text:
        raise HTTPException(422, "La oferta no puede estar vacía.")
    filename = cv_archivo.filename or ""
    if os.path.splitext(filename.replace("\\", "/"))[1].lower() not in {".pdf", ".docx"}:
        await cv_archivo.close()
        raise HTTPException(415, "Solo se admiten archivos PDF o DOCX.")
    try:
        file_data = await cv_archivo.read(MAX_BYTES + 1)
    finally:
        await cv_archivo.close()
    if len(file_data) > MAX_BYTES:
        raise HTTPException(413, "El CV no puede superar 5 MB.")

    try:
        parser = DocumentParser()
        cv = MasterCVService(repo, parser, masker, cipher).create(file_data, filename)
    except InvalidCV as exc:
        raise HTTPException(400, str(exc)) from None
    except (RuntimeError, TypeError, ValueError, SQLAlchemyError) as exc:
        logger.error("No se pudo preparar el CV para adaptación: %s", type(exc).__name__)
        repo.session.rollback()
        raise HTTPException(503, "No se pudo proteger o guardar el perfil.") from None

    async def stream() -> AsyncGenerator[str, None]:
        queue: asyncio.Queue[dict | None] = asyncio.Queue()

        async def progress(stage: str, message: str) -> None:
            await queue.put({"status": stage, "message": message})

        async def run_pipeline() -> None:
            try:
                result = await pipeline.run(
                    cv_texto=cv.texto_enmascarado,
                    oferta_texto=offer_text,
                    rigor=rigor,
                    idioma=idioma,
                    on_progress=progress,
                )
                adaptation, serialized = _save_result(
                    repo, cv, offer_text, rigor, idioma, result
                )
                response_data = _restaurar_valores(
                    copy.deepcopy(serialized),
                    masker,
                    _mapa_cv(cv, cipher),
                )
                _ocultar_puntajes(response_data)
                repo.session.commit()
                await queue.put(
                    {
                        "status": "completado",
                        "adaptacion_id": adaptation.id,
                        "resultado": response_data,
                    }
                )
            except asyncio.CancelledError:
                repo.session.rollback()
                raise
            except Exception as exc:
                logger.error(
                    "No se pudo completar una adaptación persistida: %s",
                    type(exc).__name__,
                )
                repo.session.rollback()
                await queue.put(
                    {
                        "status": "error",
                        "code": "adaptacion_fallida",
                        "message": "No se pudo completar la adaptación del CV.",
                    }
                )
            finally:
                await queue.put(None)

        task = asyncio.create_task(run_pipeline())
        try:
            yield _sse_event({"status": "iniciando", "message": "Recibiendo solicitud..."})
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield _sse_event(item)
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.get("/{adaptacion_id}")
def consultar_adaptacion(
    adaptacion_id: str,
    _: None = Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    cipher: Fernet = Depends(get_cipher),
    masker: MaskerPort = Depends(get_masker),
) -> dict:
    adaptation = repo.get(m.Adaptacion, adaptacion_id)
    if adaptation is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    return _adaptation_response(repo, adaptation, cipher, masker)


@router.patch("/{adaptacion_id}/cambios/{cambio_id}")
def decidir_cambio(
    adaptacion_id: str,
    cambio_id: str,
    decision: DecisionCambio,
    _: None = Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    cipher: Fernet = Depends(get_cipher),
    masker: MaskerPort = Depends(get_masker),
) -> dict:
    adaptation = repo.get(m.Adaptacion, adaptacion_id)
    change = repo.get(m.Cambio, cambio_id)
    if adaptation is None or change is None or change.adaptacion_id != adaptacion_id:
        raise HTTPException(404, "Cambio no encontrado.")
    cv = repo.get(m.CV, adaptation.cv_id)
    if cv is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    mapa = _mapa_cv(cv, cipher)
    if change.estado == "bloqueado" and decision.estado == "aprobado":
        raise HTTPException(409, "No se puede aprobar un cambio bloqueado.")
    if change.estado not in {"propuesto", "aprobado", "rechazado", "bloqueado"}:
        raise HTTPException(409, "El cambio no admite una decisión.")
    if decision.estado == "aprobado":
        rigor = (adaptation.opciones or {}).get("rigor", "moderado")
        max_fidelity = 0 if rigor == "estricto" else 1
        if change.nivel_fidelidad > max_fidelity or not change.fuente.strip():
            raise HTTPException(409, "El cambio no cumple el rigor configurado.")

    change.estado = decision.estado
    changes = repo.list(m.Cambio, adaptacion_id=adaptacion_id)
    if all(item.estado in {"aprobado", "rechazado", "bloqueado"} for item in changes):
        adaptation.estado = "lista"
    try:
        repo.session.commit()
    except SQLAlchemyError as exc:
        logger.error("No se pudo guardar la decisión: %s", type(exc).__name__)
        repo.session.rollback()
        raise HTTPException(503, "No se pudo guardar la decisión.") from None
    return {
        "id": change.id,
        "adaptacion_id": adaptation.id,
        "seccion": change.seccion,
        "texto_original": masker.restore(change.texto_original, mapa),
        "texto_propuesto": masker.restore(change.texto_propuesto, mapa),
        "fuente": masker.restore(change.fuente, mapa),
        "motivo": masker.restore(change.motivo, mapa),
        "nivel_fidelidad": change.nivel_fidelidad,
        "reintentos": change.reintentos,
        "estado": change.estado,
        "razon_verificacion": masker.restore(change.razon_verificacion, mapa),
    }


@router.post("/{adaptacion_id}/exportar")
def exportar_adaptacion(
    adaptacion_id: str,
    request: SolicitudExportacion,
    _: None = Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    cipher: Fernet = Depends(get_cipher),
    masker: MaskerPort = Depends(get_masker),
) -> Response:
    service = ExportService(repo, DocumentExporter())
    try:
        result = service.export(
            adaptacion_id,
            request.formato,
            restaurar=lambda text: _restaurar_cv_para_exportacion(
                repo,
                adaptacion_id,
                text,
                cipher,
                masker,
            ),
            plantilla=request.plantilla,
            idioma=request.idioma,
            longitud=request.longitud,
        )
        repo.session.commit()
    except LookupError:
        repo.session.rollback()
        raise HTTPException(404, "Adaptación o plantilla no encontrada.") from None
    except ValueError as exc:
        repo.session.rollback()
        raise HTTPException(409, str(exc)) from None
    except (RuntimeError, TypeError, InvalidToken, SQLAlchemyError) as exc:
        logger.error("No se pudo exportar la adaptación: %s", type(exc).__name__)
        repo.session.rollback()
        raise HTTPException(503, "No se pudo generar el archivo.") from None

    return Response(
        content=result.contenido,
        media_type=result.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{result.nombre_archivo}"',
            "Cache-Control": "no-store",
        },
    )
