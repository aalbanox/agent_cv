import json
from io import BytesIO
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from docx import Document
from fastapi.testclient import TestClient

from agente_cv.api import adaptations, master_cv_routes, routes
from agente_cv.db.models import Adaptacion, Brecha, Cambio, Requisito, Usuario, VersionCV
from agente_cv.db.session import make_engine, session_factory
from agente_cv.ports.masker import MaskedText
from agente_cv.schemas.analysis import CVAnalizado, OfertaAnalizada, RequisitoExtraido, SeccionCV
from agente_cv.schemas.comparison import BrechaDetectada, RequisitoEvaluado, ResultadoComparacion
from agente_cv.services.pipeline import CambioAdaptacionSalida, ResultadoPipelineAdaptacion
from main import app


class FakeMasker:
    def mask(self, text):
        return MaskedText(
            text.replace("persona@example.test", "[EMAIL]"),
            {"[EMAIL]": "persona@example.test"},
        )

    def restore(self, text, mapping):
        for marker, original in mapping.items():
            text = text.replace(marker, original)
        return text


class FakePipeline:
    async def run(self, *, cv_texto, oferta_texto, rigor, idioma, on_progress=None, **_):
        assert "persona@example.test" not in cv_texto
        assert "[EMAIL]" in cv_texto
        if on_progress:
            await on_progress("analizando", "Analizando oferta y CV...")
            await on_progress("verificando", "Verificando propuestas...")
        return ResultadoPipelineAdaptacion(
            puesto_detectado="Desarrollador backend",
            empresa_detectada="",
            oferta=OfertaAnalizada(
                puesto="Desarrollador backend",
                requisitos=[
                    RequisitoExtraido(tipo="obligatorio", termino="Python")
                ],
            ),
            cv=CVAnalizado(
                perfil_resumido="Contacto [EMAIL]",
                secciones=[
                    SeccionCV(
                        nombre="experiencia",
                        contenido="Desarrollé servicios Python",
                    )
                ],
            ),
            comparacion_inicial=ResultadoComparacion(
                requisitos_evaluados=[
                    RequisitoEvaluado(
                        tipo="obligatorio",
                        termino="Python",
                        dimension="requisito",
                        cumple=None,
                        puntaje=None,
                        evidencia_cv=None,
                    )
                ],
                brechas=[
                    BrechaDetectada(
                        requisito_faltante="Experiencia cloud",
                        seccion_sugerida="experiencia",
                        prioridad="media",
                    )
                ],
                puntaje_inicial=None,
                preguntas_aclaratorias=["¿Has trabajado con cloud?"],
            ),
            puntaje_inicial=None,
            cambios=[
                CambioAdaptacionSalida(
                    id="cambio-1",
                    seccion="experiencia",
                    texto_original="Desarrollé servicios Python",
                    texto_propuesto="Desarrollé servicios Python escalables",
                    fuente="Experiencia del CV",
                    motivo="Precisa el alcance descrito.",
                    nivel_fidelidad=0,
                    reintentos=0,
                    estado="propuesto",
                    razon_verificacion="Respaldado por el texto original.",
                )
            ],
            total_propuestos=1,
        )


class FailingPipeline:
    async def run(self, **_kwargs):
        raise RuntimeError("private text must not be logged")


@pytest.fixture
def api_setup(tmp_path, monkeypatch):
    database = tmp_path / "adaptations.db"
    url = "sqlite:///" + str(database)
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.delenv("API_ACCESS_TOKEN", raising=False)
    command.upgrade(
        Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")),
        "head",
    )
    engine = make_engine(url)
    factory = session_factory(engine)
    with factory.begin() as session:
        owner = Usuario(correo="owner@example.test", hash_contrasena="test")
        other = Usuario(correo="other@example.test", hash_contrasena="test")
        session.add_all([owner, other])
        session.flush()
        owner_id, other_id = owner.id, other.id

    key = Fernet.generate_key()
    monkeypatch.setenv("CV_MASK_KEY", key.decode("ascii"))
    current_owner = [owner_id]

    def session_dependency():
        with factory() as session:
            yield session

    previous = app.dependency_overrides.copy()
    app.dependency_overrides.update(
        {
            master_cv_routes.current_user_id: lambda: current_owner[0],
            master_cv_routes.get_session: session_dependency,
            master_cv_routes.get_masker: FakeMasker,
            routes.verify_rate_limit: lambda: None,
            routes.verify_read_rate_limit: lambda: None,
            adaptations.get_pipeline: lambda: FakePipeline(),
        }
    )
    try:
        with TestClient(app) as client:
            yield client, factory, current_owner, owner_id, other_id, key
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        engine.dispose()


def cv_docx() -> bytes:
    document = Document()
    document.add_paragraph("persona@example.test")
    document.add_paragraph("Experiencia")
    document.add_paragraph("Desarrollé servicios Python")
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


def start_adaptation(client: TestClient):
    return client.post(
        "/api/v1/adaptaciones",
        files={"cv_archivo": ("cv.docx", cv_docx())},
        data={"oferta_texto": "Buscamos desarrollador backend"},
    )


def final_sse_event(response) -> dict:
    events = [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    return next(event for event in events if event["status"] in {"completado", "error"})


def test_persist_decide_and_export_without_storing_personal_data(api_setup):
    client, factory, _, owner_id, _, _ = api_setup
    response = start_adaptation(client)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert any('"status": "analizando"' in line for line in response.text.splitlines())
    completed = final_sse_event(response)
    assert completed["status"] == "completado"
    adaptation_id = completed["adaptacion_id"]
    change_id = completed["resultado"]["cambios"][0]["id"]
    assert completed["resultado"]["cv"]["perfil_resumido"] == "Contacto persona@example.test"
    assert "puntaje_inicial" not in completed["resultado"]
    assert "puntaje" not in completed["resultado"]["comparacion_inicial"]["requisitos_evaluados"][0]

    with factory() as session:
        adaptation = session.get(Adaptacion, adaptation_id)
        change = session.get(Cambio, change_id)
        assert adaptation is not None and adaptation.estado == "pendiente"
        assert "persona@example.test" not in json.dumps(adaptation.resultado_json)
        assert change is not None and "persona@example.test" not in change.texto_original
        requirement = session.query(Requisito).filter_by(adaptacion_id=adaptation_id).one()
        assert requirement.cumple is None and requirement.puntaje is None
        assert session.query(Brecha).filter_by(adaptacion_id=adaptation_id).one().prioridad == "media"

    details = client.get(f"/api/v1/adaptaciones/{adaptation_id}")
    assert details.status_code == 200
    assert details.json()["resultado"]["cv"]["perfil_resumido"] == "Contacto persona@example.test"
    assert (
        client.post(
            f"/api/v1/adaptaciones/{adaptation_id}/exportar",
            json={"formato": "docx"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/adaptaciones/{adaptation_id}/exportar",
            json={"formato": "docx", "longitud": "corta"},
        ).status_code
        == 409
    )
    decision = client.patch(
        f"/api/v1/adaptaciones/{adaptation_id}/cambios/{change_id}",
        json={"estado": "aprobado"},
    )
    assert decision.status_code == 200
    assert decision.json()["texto_original"] == "Desarrollé servicios Python"
    exported = client.post(
        f"/api/v1/adaptaciones/{adaptation_id}/exportar",
        json={"formato": "docx"},
    )
    assert exported.status_code == 200
    document = Document(BytesIO(exported.content))
    assert "persona@example.test" in "\n".join(p.text for p in document.paragraphs)
    with factory() as session:
        version = session.query(VersionCV).filter_by(adaptacion_id=adaptation_id).one()
        assert "persona@example.test" not in version.contenido
        assert owner_id == session.get(Adaptacion, adaptation_id).usuario_id


def test_persisted_adaptation_does_not_require_shared_api_access_token(
    api_setup, monkeypatch
):
    client, *_ = api_setup
    monkeypatch.setenv("API_ACCESS_TOKEN", "shared-token")

    response = start_adaptation(client)

    assert response.status_code == 200
    assert final_sse_event(response)["status"] == "completado"


def test_adaptation_resources_are_owner_scoped(api_setup):
    client, _, current_owner, _, other_id, _ = api_setup
    completed = final_sse_event(start_adaptation(client))
    adaptation_id = completed["adaptacion_id"]
    change_id = completed["resultado"]["cambios"][0]["id"]
    current_owner[0] = other_id
    assert client.get(f"/api/v1/adaptaciones/{adaptation_id}").status_code == 404
    assert (
        client.patch(
            f"/api/v1/adaptaciones/{adaptation_id}/cambios/{change_id}",
            json={"estado": "aprobado"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/adaptaciones/{adaptation_id}/exportar",
            json={"formato": "docx"},
        ).status_code
        == 404
    )


def test_blocked_change_cannot_be_approved(api_setup):
    client, factory, _, _, _, _ = api_setup
    completed = final_sse_event(start_adaptation(client))
    adaptation_id = completed["adaptacion_id"]
    change_id = completed["resultado"]["cambios"][0]["id"]
    with factory.begin() as session:
        session.get(Cambio, change_id).estado = "bloqueado"
    response = client.patch(
        f"/api/v1/adaptaciones/{adaptation_id}/cambios/{change_id}",
        json={"estado": "aprobado"},
    )
    assert response.status_code == 409


def test_migration_downgrade_preserves_indeterminate_requirements(api_setup):
    client, factory, _, _, _, _ = api_setup
    completed = final_sse_event(start_adaptation(client))
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with pytest.raises(RuntimeError, match="requisitos indeterminados"):
        command.downgrade(config, "0004")
    assert completed["status"] == "completado"
    with factory() as session:
        adaptation = session.get(Adaptacion, completed["adaptacion_id"])
        requirement = session.query(Requisito).filter_by(
            adaptacion_id=completed["adaptacion_id"]
        ).one()
        assert adaptation is not None and adaptation.resultado_json is not None
        assert requirement.cumple is None


def test_pipeline_failure_returns_sse_error_without_persisting_cv(api_setup, caplog):
    client, factory, _, _, _, _ = api_setup
    app.dependency_overrides[adaptations.get_pipeline] = lambda: FailingPipeline()
    response = start_adaptation(client)
    assert response.status_code == 200
    error = final_sse_event(response)
    assert error["status"] == "error"
    assert error["code"] == "adaptacion_fallida"
    assert "private text must not be logged" not in caplog.text
    assert client.get("/api/v1/cvs").json() == []
    with factory() as session:
        assert session.query(Adaptacion).count() == 0


def test_creation_and_reading_have_separate_rate_limits(api_setup):
    client, _, _, _, _, _ = api_setup
    completed = final_sse_event(start_adaptation(client))
    url = f"/api/v1/adaptaciones/{completed['adaptacion_id']}"
    app.dependency_overrides.pop(routes.verify_rate_limit)
    app.dependency_overrides.pop(routes.verify_read_rate_limit)
    routes.rate_limiter._hits.clear()
    routes.read_rate_limiter._hits.clear()
    try:
        # Revisar más de diez cambios en un minuto debe ser posible.
        responses = [client.get(url) for _ in range(routes.READ_RATE_LIMIT_MAX_REQUESTS)]
        assert all(response.status_code == 200 for response in responses)
        assert client.get(url).status_code == 429
        for _ in range(routes.RATE_LIMIT_MAX_REQUESTS):
            routes.rate_limiter.check("ip:testclient")
        assert start_adaptation(client).status_code == 429
    finally:
        routes.rate_limiter._hits.clear()
        routes.read_rate_limiter._hits.clear()


@pytest.mark.parametrize(
    "filename,data,expected_status",
    [
        ("cv.txt", b"texto", 415),
        ("cv.docx", b"x" * (5 * 1024 * 1024 + 1), 413),
    ],
)
def test_upload_rejects_unsupported_and_oversized_files(
    api_setup, filename, data, expected_status
):
    client, *_ = api_setup
    response = client.post(
        "/api/v1/adaptaciones",
        files={"cv_archivo": (filename, data)},
        data={"oferta_texto": "Desarrollador"},
    )
    assert response.status_code == expected_status
