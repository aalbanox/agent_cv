"""Administración: registros, métricas, avisos en el SSE y extensibilidad (Z1-Z5)."""
import asyncio
import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from agente_cv.adapters.llm_adapter import TIMEOUT_PROVEEDOR_SEGUNDOS, LLMAdapter
from agente_cv.api import adaptations
from agente_cv.core.auth import get_current_user
from agente_cv.db import models as m
from agente_cv.db.dependencies import get_db
from agente_cv.db.session import make_engine, session_factory
from agente_cv.schemas.analysis import OfertaAnalizada
from agente_cv.services import ejecuciones, traza
from agente_cv.services.orchestrator import (
    TIMEOUT_SUBAGENTE_SEGUNDOS,
    LimitesEjecucion,
    OrchestratorService,
    TiempoAgotado,
)
from main import app

from test_adaptations_t14 import FakePipeline, api_setup, start_adaptation  # noqa: F401

SECRETO = "texto-privado-del-cv"


@pytest.fixture
def panel(tmp_path):
    engine = make_engine("sqlite:///" + str(tmp_path / "panel.db"))
    m.Base.metadata.create_all(engine)
    factory = session_factory(engine)
    with factory.begin() as session:
        session.add_all([
            m.Usuario(id="admin", correo="admin@example.test", hash_contrasena="x", rol="administrador"),
            m.Usuario(id="post", correo="post@example.test", hash_contrasena="x", rol="postulante"),
        ])
    actual = [m.Usuario(id="admin", rol="administrador")]
    post_ref = m.Usuario(id="post", rol="postulante")

    def db():
        with factory() as session:
            yield session

    previo = app.dependency_overrides.copy()
    app.dependency_overrides.update({get_db: db, get_current_user: lambda: actual[0]})
    try:
        with TestClient(app) as client:
            yield client, factory, lambda: actual.__setitem__(0, post_ref)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previo)
        engine.dispose()


def registrar(factory, estado, *, duracion_s=0.0, llamadas=(), fecha=None, codigo=None):
    recolector = traza.RecolectorTraza()
    with traza.recolectar(recolector):
        for agente, proveedor, resultado, intento, tokens in llamadas:
            with traza.como_agente(agente):
                traza.registrar_llamada(
                    proveedor=proveedor, modelo="modelo-prueba", estado=resultado,
                    duracion_ms=5, intento=intento, tokens=tokens,
                )
    with factory() as session:
        ejecucion = m.Ejecucion(
            usuario_id="post", tipo="adaptacion", fecha=fecha or datetime.now(timezone.utc)
        )
        session.add(ejecucion)
        session.flush()
        ejecuciones.finalizar(
            session, ejecucion.id, recolector,
            inicio=time.monotonic() - duracion_s, estado=estado, codigo_error=codigo,
        )
        session.commit()
        return ejecucion.trace_id


def test_registros_reconstruyen_la_ejecucion_sin_datos_personales(panel):
    client, factory, _ = panel
    trace_id = registrar(
        factory, "completada",
        llamadas=[
            ("analizador_cv", "gemini", "error", 1, None),
            ("analizador_cv", "groq", "success", 2, 120),
            ("verificador", "gemini", "success", 1, 80),
        ],
    )
    with factory.begin() as session:
        for registro in session.query(m.RegistroEjecucion):
            registro.entrada_resumida = {"cv": SECRETO}
            registro.salida = {**registro.salida, "respuesta": SECRETO}

    respuesta = client.get("/admin/registros", params={"trace_id": trace_id})
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["ejecucion"]["estado"] == "completada"
    assert cuerpo["ejecucion"]["llamadas"] == 3
    assert [(e["agente"], e["proveedor"], e["intento"], e["estado"]) for e in cuerpo["eventos"]] == [
        ("analizador_cv", "gemini", 1, "error"),
        ("analizador_cv", "groq", 2, "success"),
        ("verificador", "gemini", 1, "success"),
    ]
    for texto in (SECRETO, "post@example.test", "usuario_id"):
        assert texto not in respuesta.text

    lista = client.get("/admin/registros").json()["ejecuciones"]
    assert [e["trace_id"] for e in lista] == [trace_id]
    assert client.get("/admin/registros", params={"trace_id": "no-existe"}).status_code == 404


def test_metricas_con_media_p95_respaldos_tokens_y_costo_desconocido(panel):
    client, factory, _ = panel
    for segundos in range(1, 20):
        registrar(factory, "completada", duracion_s=segundos)
    registrar(
        factory, "fallida", duracion_s=100, codigo="proveedores_no_disponibles",
        llamadas=[("a", "gemini", "error", 1, None), ("a", "groq", "error", 2, None)],
    )
    registrar(factory, "completada", fecha=datetime.now(timezone.utc) - timedelta(days=60))

    datos = client.get("/admin/metricas").json()
    assert datos["ejecuciones"]["total"] == 20
    assert datos["ejecuciones"]["por_estado"] == {"en_curso": 0, "completada": 19, "fallida": 1}
    assert datos["duracion_ms"]["muestras"] == 20
    assert 14_000 < datos["duracion_ms"]["media"] < 15_500
    assert 19_000 <= datos["duracion_ms"]["p95"] < 20_000
    gemini, groq = datos["proveedores"]
    assert (gemini["llamadas"], gemini["como_respaldo"], gemini["tokens"]) == (1, 0, None)
    assert (groq["llamadas"], groq["como_respaldo"], groq["fallidas"]) == (1, 1, 1)
    assert datos["costo"] == "desconocido"
    assert client.get("/admin/metricas", params={"dias": 90}).json()["ejecuciones"]["total"] == 21


def test_metricas_sin_ejecuciones_no_inventan_cifras(panel):
    client, _, _ = panel
    datos = client.get("/admin/metricas").json()
    assert datos["duracion_ms"] == {"muestras": 0, "media": None, "p95": None}
    assert datos["proveedores"] == []


def test_postulante_no_accede_a_registros_metricas_ni_invitaciones(panel):
    client, _, como_postulante = panel
    como_postulante()
    for ruta in ("/admin/registros", "/admin/registros?trace_id=x", "/admin/metricas",
                 "/admin/invitaciones"):
        assert client.get(ruta).status_code == 403, ruta


def test_invitaciones_devuelven_el_vencimiento_con_zona(panel):
    client, _, _ = panel
    creada = client.post("/admin/invitaciones", json={
        "codigo": "PRUEBA-2030", "usos_maximos": 2, "vencimiento": "2030-01-01T10:00:00-05:00",
    })
    assert creada.status_code == 201, creada.text
    vencimiento = client.get("/admin/invitaciones").json()[0]["vencimiento"]
    assert datetime.fromisoformat(vencimiento) == datetime(2030, 1, 1, 15, tzinfo=timezone.utc)


class Gemini:
    """Doble de un proveedor colgado: agota su plazo de red y falla."""

    def __init__(self, espera):
        self.models = self
        self.espera = espera

    def generate_content(self, **_):
        time.sleep(self.espera)
        raise TimeoutError("sin respuesta")


class Groq:
    def __init__(self):
        self.chat = self
        self.completions = self

    def create(self, **_):
        contenido = json.dumps({"puesto": "Dev"})
        mensaje = type("M", (), {"content": contenido})
        return type("R", (), {"choices": [type("C", (), {"message": mensaje})]})


def test_proveedor_colgado_cambia_al_respaldo_dentro_del_plazo_y_avisa():
    # Escala 1:100 de los plazos reales: 14 s por proveedor y 30 s por subagente.
    espera, plazo = TIMEOUT_PROVEEDOR_SEGUNDOS / 100, TIMEOUT_SUBAGENTE_SEGUNDOS / 100
    adaptador = LLMAdapter(
        gemini_api_key="", groq_api_key="", client_gemini=Gemini(espera), client_groq=Groq()
    )
    # La primera llamada de un proceso frío tarda cerca de un segundo; se calienta antes de medir.
    adaptador.generar("x", OfertaAnalizada)
    avisos = []
    recolector = traza.RecolectorTraza(avisos.append)
    coordinacion = OrchestratorService(
        LimitesEjecucion(timeout_subagente=plazo, timeout_total=2)
    ).iniciar()

    async def ejecutar():
        with traza.recolectar(recolector):
            return await coordinacion.ejecutar(
                "analizador_oferta", lambda: adaptador.generar("x", OfertaAnalizada)
            )

    inicio = time.monotonic()
    assert asyncio.run(ejecutar())["puesto"] == "Dev"
    assert espera <= time.monotonic() - inicio < plazo
    assert [(a["status"], a["proveedor"], a["agente"]) for a in avisos] == [
        ("cambio_proveedor", "groq", "analizador_oferta")
    ]


class PipelineConAvisos(FakePipeline):
    async def run(self, **argumentos):
        def lenta(llamadas=[]):
            llamadas.append(1)
            if len(llamadas) == 1:
                time.sleep(4)
            else:
                traza.avisar_cambio_proveedor("groq")

        coordinacion = OrchestratorService(
            LimitesEjecucion(timeout_subagente=1.5, timeout_total=20)
        ).iniciar()
        await coordinacion.ejecutar("analizador_cv", lenta)
        return await super().run(**argumentos)


def test_el_sse_informa_reintento_y_cambio_de_proveedor(api_setup):
    client = api_setup[0]
    app.dependency_overrides[adaptations.get_pipeline] = lambda: PipelineConAvisos()
    respuesta = start_adaptation(client)
    eventos = [
        json.loads(linea[5:]) for linea in respuesta.text.splitlines() if linea.startswith("data:")
    ]
    estados = [evento["status"] for evento in eventos]
    assert estados.index("reintento") < estados.index("cambio_proveedor") < estados.index("completado")
    reintento = eventos[estados.index("reintento")]
    assert reintento["intento"] == 2 and reintento["trace_id"] == eventos[0]["trace_id"]


def test_un_subagente_nuevo_se_coordina_sin_cambiar_el_orquestador():
    recolector = traza.RecolectorTraza()
    coordinacion = OrchestratorService().iniciar()

    async def ejecutar():
        with traza.recolectar(recolector):
            return await coordinacion.en_paralelo({"revisor_ortografico": lambda: "revisado"})

    assert asyncio.run(ejecutar()) == {"revisor_ortografico": "revisado"}
    assert [(e.agente, e.estado) for e in recolector.eventos] == [("revisor_ortografico", "ok")]


def test_un_intento_abandonado_no_llama_al_respaldo_ni_avisa():
    llamadas = []

    class Respaldo(Groq):
        def create(self, **argumentos):
            llamadas.append(1)
            return super().create(**argumentos)

    adaptador = LLMAdapter(
        gemini_api_key="", groq_api_key="", client_gemini=Gemini(0.15), client_groq=Respaldo()
    )
    avisos = []
    recolector = traza.RecolectorTraza(avisos.append)
    coordinacion = OrchestratorService(
        LimitesEjecucion(timeout_subagente=0.05, timeout_total=2, max_intentos=1)
    ).iniciar()

    async def ejecutar():
        with traza.recolectar(recolector):
            with pytest.raises(TiempoAgotado):
                await coordinacion.ejecutar("a", lambda: adaptador.generar("x", OfertaAnalizada))
            await asyncio.sleep(0.3)

    asyncio.run(ejecutar())
    assert llamadas == [] and avisos == []
    # La llamada que sí se hizo queda registrada, porque consume cuota.
    assert [e.proveedor for e in recolector.eventos if e.proveedor] == ["gemini"]
