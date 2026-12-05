"""Adaptaciones persistidas, decisiones y exportación del CV."""
import asyncio
import copy
import json
import logging
import os
import time
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Any, Literal

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from agente_cv.adapters.exporter import DocumentExporter
from agente_cv.adapters.maquetado import ubicaciones
from agente_cv.adapters.parser import DocumentParser, InvalidCV, MAX_BYTES
from agente_cv.adapters.repository import SQLRepository
from agente_cv.api.master_cv_routes import datos_del_titular, get_cipher, get_masker, get_repo
from agente_cv.api.errors import ErrorApi
from agente_cv.api.routes import _sse_event, get_ahora, get_llm, get_pipeline, verify_rate_limit, verify_read_rate_limit
from agente_cv.db import models as m
from agente_cv.export_service import ExportService
from agente_cv.export_text import FUENTE_DECLARADA, SECCION_DECLARADA, es_declarado
from agente_cv.ports.llm import LLMPort
from agente_cv.ports.masker import MaskerPort
from agente_cv.schemas.analysis import CVAnalizado, OfertaAnalizada
from agente_cv.schemas.options import EnfasisCV, NivelPuesto, OpcionesAdaptacion, TonoCV
from agente_cv.schemas.rewriting import LongitudCV, RespuestaAclaratoria
from agente_cv.services import ejecuciones, traza
from agente_cv.services.aportes import AporteConDatosPersonales, preparar_aporte
from agente_cv.services.declaraciones import asunto_de, declaracion_de, declaradas
from agente_cv.services.explicacion import ESTADO_PUNTAJE, explicar
from agente_cv.services.generacion import ESTADOS_HTTP, reservar_o_rechazar
from agente_cv.services.guia_carrera import construir_guia
from agente_cv.services.master_cv import MasterCVService
from agente_cv.services.orchestrator import OrchestratorService
from agente_cv.services.pipeline import AdaptationPipelineService, ResultadoPipelineAdaptacion
from agente_cv.services.redaccion import Respuesta, redactar
from agente_cv.services.versions import comparacion_final, sincronizar_version, todos_decididos

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/adaptaciones", tags=["Adaptaciones"])

MENSAJE_FALLO = "No se pudo completar la adaptación del CV."


class DecisionCambio(BaseModel):
    estado: Literal["aprobado", "rechazado"]


class SolicitudExportacion(BaseModel):
    formato: Literal["pdf", "docx"]
    plantilla: Literal["clasica", "moderna", "compacta"] = "clasica"
    plantilla_id: str | None = None
    idioma: Literal["es", "en"] | None = None
    longitud: LongitudCV | None = None


class RespuestaPregunta(BaseModel):
    pregunta_id: str
    texto: str = Field(..., min_length=1, max_length=2000)


class SolicitudRespuestas(BaseModel):
    respuestas: list[RespuestaPregunta] = Field(..., min_length=1, max_length=20)


class Declaracion(BaseModel):
    pregunta_id: str
    # Vacío retira la respuesta.
    texto: str = Field("", max_length=2000)


class SolicitudUbicacion(BaseModel):
    ubicacion: str = Field(..., min_length=1, max_length=600)


class SolicitudDeclaraciones(BaseModel):
    respuestas: list[Declaracion] = Field(..., max_length=100)


# Redacciones de respuestas incluidas en el cupo de la propia adaptación.
MAX_REDACCIONES = 3
MAX_RESPUESTAS_POR_REDACCION = 20


def _restaurar_valores(value: Any, masker: MaskerPort, mapa: dict[str, str]) -> Any:
    if isinstance(value, str):
        return masker.restore(value, mapa)
    if isinstance(value, list):
        return [_restaurar_valores(item, masker, mapa) for item in value]
    if isinstance(value, dict):
        return {key: _restaurar_valores(item, masker, mapa) for key, item in value.items()}
    return value


def _ocultar_puntajes(result: dict) -> dict:
    result.pop("puntaje_inicial", None)
    result.pop("analisis_enmascarado", None)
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
        not isinstance(key, str) or not isinstance(item, str) for key, item in value.items()
    ):
        logger.error("El mapa cifrado de un CV tiene un formato inválido.")
        raise HTTPException(503, "No se pudo proteger o restaurar el perfil.")
    return value


def _analisis_previo(repo: SQLRepository, cv_id: str, oferta_texto: str):
    """Reutiliza el análisis del mismo CV y oferta para repetir el resultado (D3)."""
    filas = repo.session.scalars(
        select(m.Adaptacion)
        .join(m.Oferta, m.Oferta.id == m.Adaptacion.oferta_id)
        .where(m.Adaptacion.usuario_id == repo.usuario_id, m.Adaptacion.cv_id == cv_id,
               m.Oferta.texto == oferta_texto)
        .order_by(m.Adaptacion.fecha.desc())
    )
    for fila in filas:
        guardado = (fila.resultado_json or {}).get("analisis_enmascarado")
        if not guardado:
            continue
        try:
            return (OfertaAnalizada.model_validate(guardado["oferta"]),
                    CVAnalizado.model_validate(guardado["cv"]))
        except (KeyError, ValidationError):
            continue
    return None


def _oferta_del_usuario(repo: SQLRepository, texto: str, result: ResultadoPipelineAdaptacion) -> m.Oferta:
    """Reutiliza la misma oferta para que su historial quede agrupado (RF24)."""
    offer = repo.session.scalar(
        select(m.Oferta)
        .where(m.Oferta.usuario_id == repo.usuario_id, m.Oferta.texto == texto)
        .order_by(m.Oferta.fecha)
        .limit(1)
    )
    if offer is None:
        return repo.add(
            m.Oferta(
                origen="texto",
                texto=texto,
                puesto=result.oferta.puesto,
                empresa=result.oferta.empresa,
            )
        )
    offer.puesto = offer.puesto or result.oferta.puesto
    offer.empresa = offer.empresa or result.oferta.empresa
    return offer


def _save_result(
    repo: SQLRepository,
    cv: m.CV,
    offer: m.Oferta | None,
    offer_text: str,
    opciones: dict,
    trace_id: str,
    result: ResultadoPipelineAdaptacion,
) -> tuple[m.Adaptacion, dict]:
    if offer is None:
        offer = _oferta_del_usuario(repo, offer_text, result)
    else:
        offer.puesto = offer.puesto or result.oferta.puesto
        offer.empresa = offer.empresa or result.oferta.empresa
    decided = all(item.estado in {"aprobado", "rechazado", "bloqueado"} for item in result.cambios)
    adaptation = repo.add(
        m.Adaptacion(
            cv_id=cv.id,
            oferta_id=offer.id,
            estado="lista" if decided else "pendiente",
            puntaje_inicial=result.puntaje_inicial,
            opciones=opciones,
            trace_id=trace_id,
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

    questions = list(result.preguntas_verificacion)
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
        questions = [*comparison.preguntas_aclaratorias, *questions]
    for question in questions:
        repo.add(m.Pregunta(adaptacion_id=adaptation.id, texto=question))
    adaptation.resultado_json = serialized
    repo.session.flush()
    if decided:
        sincronizar_version(repo, adaptation)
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
    persisted = repo.list(m.Cambio, adaptacion_id=adaptation.id)
    changes = {change.id: change for change in persisted}
    for item in result.get("cambios", []):
        stored = changes.get(item.get("id"))
        if stored is not None:
            item["estado"] = stored.estado
            item["seccion"] = stored.seccion

    comparison = result.get("comparacion_inicial") or {}
    initial = comparison.get("requisitos_evaluados")
    final = None
    if todos_decididos(persisted):
        recalculated = comparacion_final(adaptation.resultado_json, persisted)
        if recalculated is not None:
            final = [r.model_dump(mode="json") for r in recalculated.requisitos_evaluados]
    mapa = _mapa_cv(cv, cipher)
    respuestas = declaradas(repo, adaptation)

    def con_declaraciones(requisitos, *, aplicar):
        # La evaluación inicial es la referencia: sus preguntas son las respondidas.
        if requisitos is None:
            return None
        por_termino = {r["termino"]: declaracion_de(r, respuestas) for r in initial or []}
        return explicar(
            requisitos, [por_termino.get(r["termino"]) for r in requisitos], aplicar=aplicar
        )

    explanation = {
        "inicial": con_declaraciones(initial, aplicar=False),
        "final": con_declaraciones(final, aplicar=True),
    }
    questions = [
        {"id": q.id, "texto": q.texto, "respuesta": respuestas.get(q.texto)}
        for q in repo.list(m.Pregunta, adaptacion_id=adaptation.id)
    ]

    result = _restaurar_valores(result, masker, mapa)
    _ocultar_puntajes(result)
    return {
        "adaptacion_id": adaptation.id,
        "estado": adaptation.estado,
        "trace_id": adaptation.trace_id,
        "opciones": OpcionesAdaptacion.model_validate(adaptation.opciones or {}).model_dump(),
        "oferta": {
            "id": offer.id,
            "puesto": offer.puesto,
            "empresa": offer.empresa,
            "texto": offer.texto,
        },
        "cv": {"id": cv.id, "nombre_archivo": cv.nombre_archivo, "analisis": result.get("cv")},
        "resultado": result,
        "explicacion": _restaurar_valores(explanation, masker, mapa),
        "preguntas": _restaurar_valores(questions, masker, mapa),
        "ubicaciones": _restaurar_valores(
            [SECCION_DECLARADA, *ubicaciones(cv.texto_enmascarado)], masker, mapa
        ),
        "redacciones_disponibles": max(
            0, MAX_REDACCIONES - (adaptation.opciones or {}).get("redacciones", 0)
        ),
        "puntaje": ESTADO_PUNTAJE,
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


def _transmitir(
    *,
    repo: SQLRepository,
    cv: m.CV,
    cv_es_nuevo: bool,
    offer: m.Oferta | None,
    offer_text: str,
    opciones: OpcionesAdaptacion,
    extras: dict,
    respuestas: list[RespuestaAclaratoria],
    guia: str,
    ejecucion: m.Ejecucion,
    masker: MaskerPort,
    cipher: Fernet,
    pipeline: AdaptationPipelineService,
) -> StreamingResponse:
    execution_id, trace_id = ejecucion.id, ejecucion.trace_id
    mapa = _mapa_cv(cv, cipher)
    cv_text = cv.texto_enmascarado
    previo = None if cv_es_nuevo else _analisis_previo(repo, cv.id, offer_text)
    # Cierra la transacción de lectura: el flujo puede durar minutos.
    repo.session.commit()

    async def stream() -> AsyncGenerator[str, None]:
        queue: asyncio.Queue[dict | None] = asyncio.Queue()
        loop = asyncio.get_running_loop()
        collector = traza.RecolectorTraza(
            lambda aviso: loop.call_soon_threadsafe(
                queue.put_nowait, {**aviso, "trace_id": trace_id}
            )
        )
        started = time.monotonic()

        async def progress(stage: str, message: str) -> None:
            await queue.put({"status": stage, "message": message, "trace_id": trace_id})

        def registrar_fallo(code: str) -> None:
            try:
                repo.session.rollback()
                ejecuciones.finalizar(
                    repo.session, execution_id, collector,
                    inicio=started, estado="fallida", codigo_error=code,
                )
                repo.session.commit()
            except SQLAlchemyError as exc:
                logger.error("No se pudo registrar el fallo %s: %s", trace_id, type(exc).__name__)
                repo.session.rollback()

        async def run_pipeline() -> None:
            try:
                with traza.recolectar(collector):
                    result = await asyncio.wait_for(
                        pipeline.run(
                            cv_texto=cv_text,
                            oferta_texto=offer_text,
                            rigor=opciones.rigor,
                            idioma=opciones.idioma,
                            on_progress=progress,
                            opciones=opciones,
                            respuestas=respuestas,
                            guia_carrera=guia,
                            **({"analisis_previo": previo} if previo else {}),
                        ),
                        timeout=_tope_total(pipeline),
                    )
                if cv_es_nuevo:
                    repo.add(cv)
                adaptation, serialized = _save_result(
                    repo, cv, offer, offer_text,
                    {**opciones.model_dump(), **extras}, trace_id, result,
                )
                response_data = _restaurar_valores(copy.deepcopy(serialized), masker, mapa)
                _ocultar_puntajes(response_data)
                ejecuciones.finalizar(
                    repo.session, execution_id, collector,
                    inicio=started, estado="completada", adaptacion_id=adaptation.id,
                )
                repo.session.commit()
                await queue.put(
                    {
                        "status": "completado",
                        "adaptacion_id": adaptation.id,
                        "trace_id": trace_id,
                        "resultado": response_data,
                    }
                )
            except asyncio.CancelledError:
                registrar_fallo("cancelada")
                raise
            except TimeoutError:
                registrar_fallo("tiempo_agotado")
                await queue.put(_evento_error("tiempo_agotado", "Se superó el tiempo máximo de la adaptación completa. Inténtalo de nuevo.", trace_id))
            except Exception as exc:
                code, message = ejecuciones.clasificar_error(exc, MENSAJE_FALLO)
                logger.error("Adaptación %s fallida (%s): %s", trace_id, code, type(exc).__name__)
                registrar_fallo(code)
                await queue.put(_evento_error(code, message, trace_id))
            finally:
                await queue.put(None)

        task = asyncio.create_task(run_pipeline())
        try:
            yield _sse_event({"status": "iniciando", "message": "Recibiendo solicitud...", "trace_id": trace_id})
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


def _tope_total(pipeline) -> float | None:
    orchestrator = getattr(pipeline, "orchestrator", None)
    # Margen sobre el tope del orquestador, que es quien informa el error normal.
    return orchestrator.limites.timeout_total + 1 if orchestrator else 180.0


def _evento_error(code: str, message: str, trace_id: str) -> dict:
    return {"status": "error", "code": code, "message": message, "trace_id": trace_id}


@router.post("")
async def crear_adaptacion(
    cv_archivo: UploadFile | None = File(None),
    cv_id: str | None = Form(None),
    oferta_texto: str | None = Form(None, max_length=100_000),
    oferta_id: str | None = Form(None),
    rigor: Literal["moderado", "estricto"] = Form("moderado"),
    idioma: Literal["es", "en"] = Form("es"),
    longitud: LongitudCV = Form("original"),
    tono: TonoCV = Form("neutro"),
    enfasis: EnfasisCV = Form("equilibrado"),
    nivel_puesto: NivelPuesto = Form("sin_especificar"),
    carrera_id: str | None = Form(None),
    _: None = Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    masker: MaskerPort = Depends(get_masker),
    cipher: Fernet = Depends(get_cipher),
    pipeline: AdaptationPipelineService = Depends(get_pipeline),
    ahora: datetime = Depends(get_ahora),
) -> StreamingResponse:
    if (cv_archivo is None) == (not cv_id):
        raise HTTPException(422, "Envía un archivo de CV o el identificador de un CV guardado.")
    if (not oferta_id) == (oferta_texto is None):
        raise HTTPException(422, "Envía el texto de la oferta o el identificador de una oferta guardada.")

    offer = None
    if oferta_id:
        offer = repo.get(m.Oferta, oferta_id)
        if offer is None:
            raise HTTPException(404, "Oferta no encontrada.")
        offer_text = offer.texto
    else:
        offer_text = oferta_texto.strip()
    if not offer_text:
        raise HTTPException(422, "La oferta no puede estar vacía.")

    extras: dict = {}
    guide = ""
    if carrera_id:
        career = repo.session.get(m.Carrera, carrera_id)
        if career is None or not career.activa:
            raise HTTPException(404, "Carrera no encontrada.")
        guide = construir_guia(repo.session, career)
        extras["carrera"] = career.nombre

    if cv_id:
        cv = repo.get(m.CV, cv_id)
        if cv is None:
            raise HTTPException(404, "CV no encontrado.")
        _mapa_cv(cv, cipher)
        is_new = False
    else:
        cv = await _preparar_cv(cv_archivo, repo, masker, cipher)
        is_new = True

    options = OpcionesAdaptacion(
        rigor=rigor, idioma=idioma, longitud=longitud,
        tono=tono, enfasis=enfasis, nivel_puesto=nivel_puesto,
    )
    execution = reservar_o_rechazar(repo, "adaptacion", ahora)
    return _transmitir(
        repo=repo, cv=cv, cv_es_nuevo=is_new, offer=offer, offer_text=offer_text,
        opciones=options, extras=extras, respuestas=[], guia=guide,
        ejecucion=execution, masker=masker, cipher=cipher, pipeline=pipeline,
    )


async def _preparar_cv(upload: UploadFile, repo, masker, cipher) -> m.CV:
    """Valida, parsea y enmascara sin escribir todavía en la base."""
    filename = upload.filename or ""
    if os.path.splitext(filename.replace("\\", "/"))[1].lower() not in {".pdf", ".docx"}:
        await upload.close()
        raise HTTPException(415, "Solo se admiten archivos PDF o DOCX.")
    titular = datos_del_titular(repo)
    try:
        data = await upload.read(MAX_BYTES + 1)
    finally:
        await upload.close()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "El CV no puede superar 5 MB.")
    try:
        # El parseo es bloqueante: fuera del bucle de eventos no frena a los demás.
        servicio = MasterCVService(repo, DocumentParser(), masker, cipher)
        return await run_in_threadpool(servicio.prepare, data, filename, titular)
    except InvalidCV as exc:
        raise HTTPException(400, str(exc)) from None
    except (RuntimeError, TypeError, ValueError) as exc:
        logger.error("No se pudo preparar el CV para adaptación: %s", type(exc).__name__)
        raise HTTPException(503, "No se pudo proteger o guardar el perfil.") from None


@router.post("/{adaptacion_id}/respuestas")
async def responder_preguntas(
    adaptacion_id: str,
    request: SolicitudRespuestas,
    _: None = Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    masker: MaskerPort = Depends(get_masker),
    cipher: Fernet = Depends(get_cipher),
    pipeline: AdaptationPipelineService = Depends(get_pipeline),
    ahora: datetime = Depends(get_ahora),
) -> StreamingResponse:
    """CU05: usa las respuestas como evidencia en una adaptación nueva."""
    base = repo.get(m.Adaptacion, adaptacion_id)
    if base is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    cv = repo.get(m.CV, base.cv_id)
    offer = repo.get(m.Oferta, base.oferta_id)
    if cv is None or offer is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    questions = {q.id: q for q in repo.list(m.Pregunta, adaptacion_id=base.id)}
    mapa = _mapa_cv(cv, cipher)
    answers: list[RespuestaAclaratoria] = []
    for item in request.respuestas:
        question = questions.get(item.pregunta_id)
        if question is None:
            raise HTTPException(404, "Pregunta no encontrada.")
        try:
            text = preparar_aporte(item.texto, mapa, masker)
        except AporteConDatosPersonales:
            raise HTTPException(422, "Quita los datos de contacto o identificación de la respuesta.") from None
        question.respuesta = text
        answers.append(RespuestaAclaratoria(pregunta=question.texto, respuesta=text))
    options = OpcionesAdaptacion.model_validate(base.opciones or {})
    extras = {"adaptacion_base": base.id}
    guide = ""
    career_name = (base.opciones or {}).get("carrera")
    if career_name:
        career = repo.session.scalar(select(m.Carrera).where(m.Carrera.nombre == career_name, m.Carrera.activa.is_(True)))
        if career is not None:
            guide = construir_guia(repo.session, career)
            extras["carrera"] = career.nombre
    # La reserva confirma también las respuestas guardadas.
    execution = reservar_o_rechazar(repo, "adaptacion", ahora)
    return _transmitir(
        repo=repo, cv=cv, cv_es_nuevo=False, offer=offer, offer_text=offer.texto,
        opciones=options, extras=extras, respuestas=answers, guia=guide,
        ejecucion=execution, masker=masker, cipher=cipher, pipeline=pipeline,
    )


@router.put("/{adaptacion_id}/cambios/{cambio_id}/ubicacion")
def ubicar_declaracion(
    adaptacion_id: str,
    cambio_id: str,
    request: SolicitudUbicacion,
    _: None = Depends(verify_read_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    cipher: Fernet = Depends(get_cipher),
    masker: MaskerPort = Depends(get_masker),
) -> dict:
    """La persona elige en qué parte del CV va una línea nacida de su respuesta."""
    adaptation = repo.get(m.Adaptacion, adaptacion_id)
    change = repo.get(m.Cambio, cambio_id)
    if adaptation is None or change is None or change.adaptacion_id != adaptacion_id:
        raise HTTPException(404, "Cambio no encontrado.")
    cv = repo.get(m.CV, adaptation.cv_id)
    if cv is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    if not es_declarado(change):
        raise HTTPException(409, "Solo se pueden mover las líneas creadas con tus respuestas.")
    mapa = _mapa_cv(cv, cipher)
    validas = {
        masker.restore(lugar, mapa): lugar
        for lugar in [SECCION_DECLARADA, *ubicaciones(cv.texto_enmascarado)]
    }
    if request.ubicacion not in validas:
        raise HTTPException(422, "Esa ubicación no existe en tu CV.")
    try:
        change.seccion = validas[request.ubicacion]
        repo.session.flush()
        _actualizar_estado(repo, adaptation)
        repo.session.commit()
    except ValueError as exc:
        repo.session.rollback()
        raise HTTPException(409, str(exc)) from None
    except SQLAlchemyError as exc:
        logger.error("No se pudo mover la línea: %s", type(exc).__name__)
        repo.session.rollback()
        raise HTTPException(503, "No se pudo guardar la ubicación.") from None
    return _adaptation_response(repo, adaptation, cipher, masker)


@router.post("/{adaptacion_id}/redactar")
async def redactar_respuestas(
    adaptacion_id: str,
    request: SolicitudDeclaraciones,
    _: None = Depends(verify_rate_limit),
    repo: SQLRepository = Depends(get_repo),
    cipher: Fernet = Depends(get_cipher),
    masker: MaskerPort = Depends(get_masker),
    llm: LLMPort = Depends(get_llm),
) -> dict:
    """Guarda las respuestas y las propone como cambios de esta misma adaptación."""
    adaptation = repo.get(m.Adaptacion, adaptacion_id)
    if adaptation is None or adaptation.resultado_json is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    cv = repo.get(m.CV, adaptation.cv_id)
    if cv is None:
        raise HTTPException(404, "Adaptación no encontrada.")
    mapa = _mapa_cv(cv, cipher)
    try:
        pendientes = _guardar_respuestas(repo, adaptation, request, mapa, masker)
        usadas = (adaptation.opciones or {}).get("redacciones", 0)
        if pendientes:
            if len(pendientes) > MAX_RESPUESTAS_POR_REDACCION:
                raise ErrorApi(422, "DEMASIADAS_RESPUESTAS", "Redacta como máximo 20 respuestas a la vez.")
            if usadas >= MAX_REDACCIONES:
                raise ErrorApi(
                    429, "LIMITE_REDACCIONES",
                    f"Esta adaptación ya usó sus {MAX_REDACCIONES} redacciones. Crea una adaptación nueva.",
                )
            # El intento se cuenta antes de llamar: cortar la conexión no lo devuelve.
            adaptation.opciones = {**(adaptation.opciones or {}), "redacciones": usadas + 1}
        _actualizar_estado(repo, adaptation)
        repo.session.commit()
    except SQLAlchemyError as exc:
        logger.error("No se pudieron guardar las respuestas: %s", type(exc).__name__)
        repo.session.rollback()
        raise HTTPException(503, "No se pudieron guardar las respuestas.") from None
    if not pendientes:
        return _adaptation_response(repo, adaptation, cipher, masker)

    resultado = adaptation.resultado_json
    opciones = adaptation.opciones or {}
    trace_id = adaptation.trace_id
    recolector = traza.RecolectorTraza()

    def registrar() -> None:
        ejecuciones.sumar_a_la_traza(repo.session, trace_id, recolector, adaptacion_id)

    try:
        with traza.recolectar(recolector):
            propuestas = await redactar(
                llm,
                OrchestratorService().iniciar(),
                pendientes,
                cv=CVAnalizado.model_validate(resultado.get("cv") or {}),
                palabras_clave=(resultado.get("oferta") or {}).get("palabras_clave_ats") or [],
                idioma=opciones.get("idioma", "es"),
                rigor=opciones.get("rigor", "moderado"),
                lugares=list(ubicaciones(cv.texto_enmascarado)),
            )
        _proponer(repo, adaptation, propuestas)
        registrar()
        repo.session.commit()
    except asyncio.CancelledError:
        repo.session.rollback()
        registrar()
        repo.session.commit()
        raise
    except Exception as exc:
        codigo, mensaje = ejecuciones.clasificar_error(exc, "No se pudieron redactar las respuestas.")
        logger.error("Redacción fallida %s (%s): %s", trace_id, codigo, type(exc).__name__)
        try:
            repo.session.rollback()
            registrar()
            repo.session.commit()
        except SQLAlchemyError as registro:
            repo.session.rollback()
            logger.error("No se pudo registrar el fallo %s: %s", trace_id, type(registro).__name__)
        raise ErrorApi(
            ESTADOS_HTTP.get(codigo, 500), codigo,
            f"{mensaje} Tus respuestas quedaron guardadas.", trace_id=trace_id,
        ) from None
    return _adaptation_response(repo, adaptation, cipher, masker)


def _guardar_respuestas(
    repo: SQLRepository,
    adaptation: m.Adaptacion,
    request: SolicitudDeclaraciones,
    mapa: dict[str, str],
    masker: MaskerPort,
) -> list[Respuesta]:
    """Guarda lo escrito, retira redacciones obsoletas y devuelve lo que falta redactar."""
    questions = {q.id: q for q in repo.list(m.Pregunta, adaptacion_id=adaptation.id)}
    textos: list[tuple[m.Pregunta, str]] = []
    for item in request.respuestas:
        question = questions.get(item.pregunta_id)
        if question is None:
            raise HTTPException(404, "Pregunta no encontrada.")
        try:
            text = preparar_aporte(item.texto, mapa, masker) if item.texto.strip() else ""
        except AporteConDatosPersonales:
            raise HTTPException(422, "Quita los datos de contacto o identificación de la respuesta.") from None
        textos.append((question, text))
    for question, text in textos:
        question.respuesta = text
    repo.session.flush()

    comparison = (adaptation.resultado_json or {}).get("comparacion_inicial") or {}
    requisitos = comparison.get("requisitos_evaluados") or []
    vigentes: dict[str, Respuesta] = {}
    # Una misma respuesta a varias preguntas se redacta una sola vez.
    por_texto: dict[str, list[tuple[str, str]]] = {}
    for pregunta, texto in declaradas(repo, adaptation).items():
        por_texto.setdefault(texto, []).append((pregunta, asunto_de(pregunta, requisitos)))
    for texto, preguntas in por_texto.items():
        asunto = " / ".join(dict.fromkeys(asunto for _, asunto in preguntas))
        vigentes[_motivo(asunto)] = Respuesta(preguntas[0][0], asunto, texto)

    # Una respuesta puede haber dado varias líneas: se conservan o se rehacen juntas.
    grupos: dict[str, list[m.Cambio]] = {}
    for cambio in repo.list(m.Cambio, adaptacion_id=adaptation.id):
        if es_declarado(cambio):
            grupos.setdefault(cambio.motivo, []).append(cambio)
    retirados = set()
    for motivo, cambios in grupos.items():
        respuesta = vigentes.get(motivo)
        sigue = (
            respuesta is not None
            and all(c.texto_original == respuesta.texto for c in cambios)
            and any(c.estado in {"propuesto", "aprobado"} for c in cambios)
        )
        if sigue:
            del vigentes[motivo]
            continue
        for cambio in cambios:
            retirados.add(cambio.id)
            repo.session.delete(cambio)
    if retirados:
        resultado = adaptation.resultado_json
        adaptation.resultado_json = {
            **resultado,
            "cambios": [c for c in resultado.get("cambios", []) if c.get("id") not in retirados],
        }
    repo.session.flush()
    return list(vigentes.values())


def _motivo(asunto: str) -> str:
    return f"Redacción de tu respuesta sobre «{asunto}»."


def _proponer(repo: SQLRepository, adaptation: m.Adaptacion, propuestas) -> None:
    nuevos = []
    for propuesta in propuestas:
        datos = {
            "seccion": propuesta.ubicacion,
            "texto_original": propuesta.respuesta.texto,
            "texto_propuesto": propuesta.texto,
            "fuente": FUENTE_DECLARADA,
            "motivo": _motivo(propuesta.respuesta.asunto),
            "nivel_fidelidad": propuesta.nivel,
            "reintentos": 0,
            "estado": "propuesto" if propuesta.aprobable else "bloqueado",
            "razon_verificacion": propuesta.razon,
        }
        cambio = repo.add(m.Cambio(adaptacion_id=adaptation.id, **datos))
        nuevos.append({**datos, "id": cambio.id})
    resultado = adaptation.resultado_json
    adaptation.resultado_json = {**resultado, "cambios": [*resultado.get("cambios", []), *nuevos]}
    repo.session.flush()
    _actualizar_estado(repo, adaptation)


def _actualizar_estado(repo: SQLRepository, adaptation: m.Adaptacion) -> None:
    decidida = todos_decididos(repo.list(m.Cambio, adaptacion_id=adaptation.id))
    adaptation.estado = "lista" if decidida else "pendiente"
    if decidida:
        sincronizar_version(repo, adaptation)


@router.get("/{adaptacion_id}")
def consultar_adaptacion(
    adaptacion_id: str,
    _: None = Depends(verify_read_rate_limit),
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
    _: None = Depends(verify_read_rate_limit),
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
    # El bloqueo es un veredicto del sistema: ninguna decisión lo sustituye.
    if change.estado == "bloqueado":
        raise HTTPException(409, "El cambio está bloqueado y no admite decisiones.")
    if change.estado not in {"propuesto", "aprobado", "rechazado"}:
        raise HTTPException(409, "El cambio no admite una decisión.")
    # Dos decisiones simultáneas sobre la misma propuesta se atienden en orden.
    repo.session.scalar(
        select(m.Adaptacion.id).where(m.Adaptacion.id == adaptacion_id).with_for_update()
    )
    if decision.estado == "aprobado":
        rigor = (adaptation.opciones or {}).get("rigor", "moderado")
        max_fidelity = 0 if rigor == "estricto" else 1
        if change.nivel_fidelidad > max_fidelity or not change.fuente.strip():
            raise HTTPException(409, "El cambio no cumple el rigor configurado.")

    change.estado = decision.estado
    try:
        repo.session.flush()
        if todos_decididos(repo.list(m.Cambio, adaptacion_id=adaptacion_id)):
            adaptation.estado = "lista"
            sincronizar_version(repo, adaptation)
        repo.session.commit()
    except ValueError as exc:
        repo.session.rollback()
        raise HTTPException(409, str(exc)) from None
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
    _: None = Depends(verify_read_rate_limit),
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
                repo, adaptacion_id, text, cipher, masker
            ),
            plantilla=request.plantilla,
            plantilla_id=request.plantilla_id,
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
