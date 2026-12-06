"""Plazos (RN10), cupo diario (RN11), trazas (RN16), privacidad y versiones."""
import asyncio
import json
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

from agente_cv.adapters.masker import RegexMasker
from agente_cv.api import adaptations, routes
from agente_cv.db import models as m
from agente_cv.db.session import make_engine, session_factory
from agente_cv.ports.llm import LLMPort, ProveedoresNoDisponibles
from agente_cv.services import ejecuciones, traza
from agente_cv.services.aportes import AporteConDatosPersonales, preparar_aporte
from agente_cv.services.explicacion import explicar
from agente_cv.services.orchestrator import LimitesEjecucion, OrchestratorService, TiempoAgotado
from agente_cv.services.pipeline import AdaptationPipelineService
from main import app

from test_adaptations_t14 import FakePipeline, api_setup, final_sse_event, start_adaptation  # noqa: F401


def coordinar(**limites):
    return OrchestratorService(LimitesEjecucion(**limites)).iniciar()


def test_subagente_lento_se_reintenta_una_vez_y_se_recupera():
    llamadas = []

    def tarea():
        llamadas.append(1)
        if len(llamadas) == 1:
            time.sleep(0.2)
        return "ok"

    coordinacion = coordinar(timeout_subagente=0.05, timeout_total=2)
    assert asyncio.run(coordinacion.ejecutar("a", tarea)) == "ok"
    assert len(llamadas) == 2


def test_reintento_no_se_solapa_con_el_hilo_que_agoto_el_plazo():
    activas = 0
    maximo = 0
    llamadas = 0
    bloqueo = threading.Lock()

    def tarea():
        nonlocal activas, maximo, llamadas
        with bloqueo:
            activas += 1
            maximo = max(maximo, activas)
            llamadas += 1
            llamada = llamadas
        try:
            if llamada == 1:
                time.sleep(0.05)
        finally:
            with bloqueo:
                activas -= 1
        return "ok"

    coordinacion = coordinar(timeout_subagente=0.01, timeout_total=1)
    assert asyncio.run(coordinacion.ejecutar("a", tarea)) == "ok"
    assert llamadas == 2 and maximo == 1


def test_plazo_por_subagente_y_total_son_errores_distintos():
    with pytest.raises(TiempoAgotado) as por_agente:
        asyncio.run(
            coordinar(timeout_subagente=0.03, timeout_total=2).ejecutar("a", lambda: time.sleep(0.1))
        )
    assert not por_agente.value.total
    with pytest.raises(TiempoAgotado) as total:
        asyncio.run(
            coordinar(timeout_subagente=1, timeout_total=0.03).ejecutar("a", lambda: time.sleep(0.1))
        )
    assert total.value.total


def test_otro_error_no_se_reintenta_y_el_paralelo_falla_completo():
    llamadas = []

    def falla():
        llamadas.append(1)
        raise ProveedoresNoDisponibles("x")

    with pytest.raises(ProveedoresNoDisponibles):
        asyncio.run(coordinar().en_paralelo({"a": falla, "b": lambda: 1}))
    assert len(llamadas) == 1


def test_limites_por_defecto_son_los_del_documento():
    limites = LimitesEjecucion()
    assert (limites.timeout_subagente, limites.timeout_total) == (30.0, 180.0)


def test_oferta_se_envia_enmascarada_con_marcadores_propios():
    prompts = []

    class LLM(LLMPort):
        def generar(self, prompt, esquema, system_instruction=None):
            prompts.append(prompt)
            if esquema.__name__ == "OfertaAnalizada":
                return {"puesto": "Dev", "empresa": "[OFERTA_EMAIL_1]"}
            if esquema.__name__ == "CVAnalizado":
                return {}
            return {"cambios": []}

    resultado = asyncio.run(
        AdaptationPipelineService(LLM()).run(
            cv_texto="Experiencia\n[EMAIL_1]", oferta_texto="Escribe a reclutador@example.test"
        )
    )
    assert not any("reclutador@example.test" in prompt for prompt in prompts)
    assert resultado.empresa_detectada == "reclutador@example.test"


@pytest.mark.parametrize(
    "texto,secreto",
    [
        ("correo: ana.prueba+cv@example.test", "ana.prueba+cv@example.test"),
        ("Cel: 987 654 321", "987 654 321"),
        ("Tel.: (01) 234-5678", "234-5678"),
        ("DNI: 12.345.678", "12.345.678"),
        ("Documento de identidad 12345678", "12345678"),
        ("Pasaporte: AB1234567", "AB1234567"),
        ("Dirección: Av. Ficticia 123", "Av. Ficticia 123"),
        ("https://www.linkedin.com/in/persona-ficticia", "persona-ficticia"),
        ("github.com/usuario-ficticio", "usuario-ficticio"),
    ],
)
def test_variantes_sinteticas_se_enmascaran_y_restauran(texto, secreto):
    masker = RegexMasker()
    resultado = masker.mask(texto)
    assert secreto not in resultado.texto_enmascarado
    assert masker.restore(resultado.texto_enmascarado, resultado.mapa) == texto


def test_nombre_sin_etiqueta_no_se_detecta():
    """Límite conocido: no hay reconocimiento de nombres."""
    assert "Persona Ficticia" in RegexMasker().mask("Persona Ficticia").texto_enmascarado


def test_marcadores_nuevos_no_chocan_con_los_existentes():
    resultado = RegexMasker().mask("[EMAIL_1] otro@example.test")
    assert list(resultado.mapa) == ["[EMAIL_2]"]


@pytest.fixture
def usuario(api_setup):
    _, factory, _, owner_id, other_id, _ = api_setup
    return factory, owner_id, other_id


def test_cupo_diario_aisla_usuarios_persiste_y_renueva_a_medianoche_de_lima(usuario):
    factory, owner_id, other_id = usuario
    ahora = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
    with factory() as session:
        for _ in range(ejecuciones.LIMITE_DIARIO):
            ejecuciones.reservar(session, owner_id, "adaptacion", ahora)
        with pytest.raises(ejecuciones.LimiteDiarioAlcanzado) as error:
            ejecuciones.reservar(session, owner_id, "adaptacion", ahora)
        assert error.value.renueva.astimezone(timezone.utc) == datetime(2026, 12, 4, 5, tzinfo=timezone.utc)
        ejecuciones.reservar(session, other_id, "adaptacion", ahora)
        url = session.get_bind().url
    # Un motor nuevo equivale a reiniciar el proceso.
    engine = make_engine(url)
    with session_factory(engine)() as session:
        assert ejecuciones.usadas_hoy(session, owner_id, ahora) == ejecuciones.LIMITE_DIARIO
        antes = datetime(2026, 12, 4, 4, 59, tzinfo=timezone.utc)
        with pytest.raises(ejecuciones.LimiteDiarioAlcanzado):
            ejecuciones.reservar(session, owner_id, "adaptacion", antes)
        ejecuciones.reservar(session, owner_id, "adaptacion", antes + timedelta(minutes=1))
    engine.dispose()


def test_api_devuelve_429_con_codigo_y_sin_guardar_cv(api_setup):
    client, factory, _, owner_id, _, _ = api_setup
    with factory() as session:
        for _ in range(ejecuciones.LIMITE_DIARIO):
            ejecuciones.reservar(session, owner_id, "adaptacion", ejecuciones.ahora_utc())
    response = start_adaptation(client)
    assert response.status_code == 429
    assert response.json()["error"]["codigo"] == "LIMITE_DIARIO"
    assert client.get("/api/v1/cvs").json() == []


class PipelineConTraza(FakePipeline):
    async def run(self, **kwargs):
        with traza.como_agente("reescritor"):
            traza.registrar_llamada(
                proveedor="gemini", modelo="modelo-falso", estado="success",
                duracion_ms=5, intento=1, tokens=7,
            )
        return await super().run(**kwargs)


def test_traza_reconstruible_y_sin_texto_del_cv(api_setup):
    client, factory, *_ = api_setup
    app.dependency_overrides[adaptations.get_pipeline] = PipelineConTraza
    completado = final_sse_event(start_adaptation(client))
    with factory() as session:
        ejecucion = session.query(m.Ejecucion).one()
        registro = session.query(m.RegistroEjecucion).one()
        assert ejecucion.trace_id == completado["trace_id"] == registro.trace_id
        assert (ejecucion.estado, ejecucion.llamadas) == ("completada", 1)
        assert (registro.agente, registro.proveedor) == ("reescritor", "gemini")
        volcado = json.dumps([registro.salida, registro.entrada_resumida])
        assert "persona@example.test" not in volcado and "Python" not in volcado


def test_fallo_de_proveedores_deja_traza_y_codigo_seguro(api_setup):
    client, factory, *_ = api_setup

    class Caido:
        async def run(self, **_):
            raise ProveedoresNoDisponibles("detalle interno")

    app.dependency_overrides[adaptations.get_pipeline] = Caido
    response = start_adaptation(client)
    evento = final_sse_event(response)
    assert evento["code"] == "proveedores_no_disponibles"
    assert "detalle interno" not in response.text
    with factory() as session:
        assert session.query(m.Ejecucion).one().estado == "fallida"
        assert session.query(m.Adaptacion).count() == 0


def test_decidir_crea_version_sin_tocar_el_original_y_cambiar_crea_otra(api_setup):
    client, factory, *_ = api_setup
    completado = final_sse_event(start_adaptation(client))
    base = f"/api/v1/adaptaciones/{completado['adaptacion_id']}"
    cambio = completado["resultado"]["cambios"][0]["id"]
    for estado in ("aprobado", "aprobado", "rechazado"):
        assert client.patch(f"{base}/cambios/{cambio}", json={"estado": estado}).status_code == 200
    with factory() as session:
        versiones = session.query(m.VersionCV).order_by(m.VersionCV.numero).all()
        assert [v.numero for v in versiones] == [1, 2]
        assert "escalables" in versiones[0].contenido and "escalables" not in versiones[1].contenido
        assert "escalables" not in session.query(m.CV).one().texto_enmascarado
    detalle = client.get(base).json()
    assert detalle["puntaje"]["visible"] is False
    assert detalle["explicacion"]["final"] is not None


def test_aporte_reutiliza_marcadores_y_rechaza_datos_nuevos():
    mapa = {"[PERSONA_1]": "Persona Ficticia"}
    assert preparar_aporte("Persona Ficticia usó cloud", mapa, RegexMasker()) == "[PERSONA_1] usó cloud"
    with pytest.raises(AporteConDatosPersonales):
        preparar_aporte("Llama al 987654321", mapa, RegexMasker())


def test_responder_pregunta_crea_adaptacion_nueva_y_aisla_por_usuario(api_setup):
    client, factory, current, _, other_id, _ = api_setup
    completado = final_sse_event(start_adaptation(client))
    base = f"/api/v1/adaptaciones/{completado['adaptacion_id']}"
    pregunta = client.get(base).json()["preguntas"][0]["id"]
    valida = {"respuestas": [{"pregunta_id": pregunta, "texto": "Usé cloud en un curso"}]}
    nueva = final_sse_event(client.post(f"{base}/respuestas", json=valida))
    assert nueva["status"] == "completado" and nueva["adaptacion_id"] != completado["adaptacion_id"]
    with factory() as session:
        assert session.query(m.Oferta).count() == 1 and session.query(m.CV).count() == 1
    current[0] = other_id
    assert client.post(f"{base}/respuestas", json=valida).status_code == 404


def test_peticion_invalida_no_consume_cupo(api_setup):
    client, factory, *_ = api_setup
    assert client.post("/api/v1/adaptaciones", data={"oferta_texto": "x"}).status_code == 422
    with factory() as session:
        assert session.query(m.Ejecucion).count() == 0


def test_borrar_cuenta_elimina_trazas_y_conserva_la_biblioteca(api_setup):
    client, factory, _, owner_id, _, _ = api_setup
    app.dependency_overrides[adaptations.get_pipeline] = PipelineConTraza
    final_sse_event(start_adaptation(client))
    with factory.begin() as session:
        session.add(m.EjemploBiblioteca(carrera="Sintética", texto_anonimizado="Experiencia"))
    with factory.begin() as session:
        session.delete(session.get(m.Usuario, owner_id))
    with factory() as session:
        for modelo in (m.CV, m.Oferta, m.Adaptacion, m.Cambio, m.VersionCV, m.Ejecucion, m.RegistroEjecucion):
            assert session.query(modelo).count() == 0, modelo.__name__
        assert session.query(m.EjemploBiblioteca).count() == 1


def test_explicacion_distingue_falta_de_evidencia_de_indeterminado():
    base = {"tipo": "obligatorio", "termino": "SQL"}
    detalle = explicar(
        [
            {**base, "cumple": True, "puntaje": 100, "evidencia_cv": "SQL"},
            {**base, "cumple": False, "puntaje": 0, "evidencia_cv": None},
            {**base, "cumple": None, "puntaje": None},
            {**base, "cumple": False, "puntaje": 50, "evidencia_cv": "junior"},
        ]
    )
    assert [r["estado"] for r in detalle["requisitos"]] == ["cumple", "sin_evidencia", "indeterminado", "parcial"]


def test_rutas_de_compatibilidad_no_publican_puntaje():
    assert routes._sin_puntajes(
        {"puntaje_inicial": 90, "comparacion_inicial": {"puntaje_inicial": 90, "requisitos_evaluados": [{"puntaje": 1}]}}
    ) == {"comparacion_inicial": {"requisitos_evaluados": [{}]}}
