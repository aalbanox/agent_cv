"""Regresiones de la auditoría del 04/12/2026."""
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from sqlalchemy import select
from test_adaptations_t14 import (  # noqa: F401
    FakePipeline,
    api_setup,
    final_sse_event,
    start_adaptation,
)

from agente_cv.adapters.llm_adapter import LLMAdapter
from agente_cv.adapters.masker import RegexMasker
from agente_cv.adapters.parser import DocumentParser, InvalidCV
from agente_cv.api import adaptations, auth, routes
from agente_cv.core.security import create_access_token
from agente_cv.db.dependencies import get_db
from agente_cv.db.models import CV, Cambio, CodigoInvitacion, Ejecucion, Usuario
from agente_cv.ports.llm import IntentoAbandonado
from agente_cv.schemas.analysis import OfertaAnalizada
from agente_cv.services import traza, url_segura
from agente_cv.services.aportes import preparar_aporte
from agente_cv.services.fuentes import _enmascarar_campos
from agente_cv.services.titular import ocultar_titular
from main import app


def test_un_cambio_bloqueado_no_se_puede_rechazar_ni_aprobar_despues(api_setup):
    client, factory, *_ = api_setup
    completado = final_sse_event(start_adaptation(client))
    cambio_id = completado["resultado"]["cambios"][0]["id"]
    url = f"/api/v1/adaptaciones/{completado['adaptacion_id']}/cambios/{cambio_id}"
    with factory.begin() as session:
        session.get(Cambio, cambio_id).estado = "bloqueado"

    for decision in ("rechazado", "aprobado"):
        assert client.patch(url, json={"estado": decision}).status_code == 409
    with factory() as session:
        assert session.get(Cambio, cambio_id).estado == "bloqueado"


class ClienteDetenido:
    """Imita un proveedor que todavía no responde."""

    def __init__(self):
        self.models = self
        self.llamado, self.soltar = threading.Event(), threading.Event()
        self.llamadas = 0

    def generate_content(self, **_):
        self.llamadas += 1
        self.llamado.set()
        self.soltar.wait(5)
        raise RuntimeError("sin respuesta")


def test_una_llamada_en_curso_ya_cuenta_para_el_cupo():
    cliente = ClienteDetenido()
    adaptador = LLMAdapter(gemini_api_key="", groq_api_key="", client_gemini=cliente)
    recolector = traza.RecolectorTraza()

    def llamar():
        with traza.recolectar(recolector), pytest.raises(RuntimeError):
            adaptador.generar("x", OfertaAnalizada)

    hilo = threading.Thread(target=llamar)
    hilo.start()
    assert cliente.llamado.wait(5)
    assert recolector.llamadas_a_proveedor == 1
    cliente.soltar.set()
    hilo.join(5)
    assert recolector.llamadas_a_proveedor == 1


def test_un_intento_abandonado_no_llama_a_ningun_proveedor():
    cliente = ClienteDetenido()
    adaptador = LLMAdapter(gemini_api_key="", groq_api_key="", client_gemini=cliente)
    abandonado = threading.Event()
    abandonado.set()

    with traza.como_agente("verificador", abandonado), pytest.raises(IntentoAbandonado):
        adaptador.generar("x", OfertaAnalizada)
    assert cliente.llamadas == 0


def docx_con_celda_combinada(columnas: int, texto: str) -> bytes:
    documento = Document()
    celda = documento.add_table(rows=1, cols=1).cell(0, 0)
    celda.text = texto
    combinada = OxmlElement("w:gridSpan")
    combinada.set(qn("w:val"), str(columnas))
    celda._tc.get_or_add_tcPr().append(combinada)
    salida = BytesIO()
    documento.save(salida)
    return salida.getvalue()


def test_una_celda_combinada_enorme_no_se_repite():
    inicio = time.monotonic()
    leido = DocumentParser().parse(docx_con_celda_combinada(5_000_000, "Experiencia Python"), "cv.docx")
    assert leido.texto == "Experiencia Python"
    assert time.monotonic() - inicio < 5


def test_un_documento_con_demasiado_texto_se_corta():
    documento = Document()
    for _ in range(40):
        documento.add_paragraph("a" * 10_000)
    salida = BytesIO()
    documento.save(salida)
    with pytest.raises(InvalidCV, match="límite de texto"):
        DocumentParser().parse(salida.getvalue(), "cv.docx")


def test_el_flujo_en_vivo_no_retiene_conexiones(api_setup):
    client, factory, *_ = api_setup
    tomadas = []

    class Observador(FakePipeline):
        async def run(self, **argumentos):
            tomadas.append(factory.kw["bind"].pool.checkedout())
            return await super().run(**argumentos)

    app.dependency_overrides[adaptations.get_pipeline] = Observador
    primera = final_sse_event(start_adaptation(client))
    assert primera["status"] == "completado"
    assert tomadas == [0]


def test_un_cv_sin_proteccion_se_rechaza_sin_gastar_cupo(api_setup):
    client, factory, _, propietario, *_ = api_setup
    with factory.begin() as session:
        cv = CV(usuario_id=propietario, nombre_archivo="v.pdf", archivo=b"x",
                texto_enmascarado="Python", secciones_detectadas=[])
        session.add(cv)
        session.flush()
        cv_id = cv.id

    respuesta = client.post("/api/v1/adaptaciones", data={"cv_id": cv_id, "oferta_texto": "Python"})

    assert respuesta.status_code == 409
    with factory() as session:
        assert session.scalars(select(Ejecucion)).all() == []


@pytest.fixture
def registro(api_setup, monkeypatch):
    client, factory, *_ = api_setup
    monkeypatch.setenv("JWT_SECRET_KEY", "clave-de-prueba-" * 4)

    def sesion():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = sesion
    with factory.begin() as session:
        session.add(CodigoInvitacion(codigo="UNICA", usos_maximos=1, usos_hechos=0,
                                     vencimiento=datetime.now(timezone.utc) + timedelta(days=1)))

    def registrar(correo, codigo="UNICA"):
        return client.post("/api/v1/auth/registro", json={
            "nombre": "Persona Prueba", "correo": correo,
            "contrasena": "clave-segura-1", "codigo_invitacion": codigo})

    return client, factory, registrar


def test_una_invitacion_de_un_uso_solo_crea_una_cuenta(registro):
    _, factory, registrar = registro
    with ThreadPoolExecutor(8) as grupo:
        estados = list(grupo.map(lambda i: registrar(f"p{i}@example.com").status_code, range(8)))

    assert sorted(estados) == [201] + [400] * 7
    with factory() as session:
        assert session.get(CodigoInvitacion, "UNICA").usos_hechos == 1
        nuevos = session.scalars(select(Usuario).where(Usuario.codigo_invitacion == "UNICA")).all()
        assert len(nuevos) == 1


def test_sin_invitacion_valida_no_se_revela_si_el_correo_existe(registro):
    _, _, registrar = registro
    assert registrar("existe@example.com").status_code == 201
    assert registrar("existe@example.com", "NO-EXISTE").status_code == 400


def test_los_intentos_de_inicio_de_sesion_estan_limitados(registro):
    client, *_ = registro
    datos = {"correo": "nadie@example.com", "contrasena": "clave-incorrecta"}
    maximo = auth.login_por_cuenta.max_requests
    estados = [client.post("/api/v1/auth/login", json=datos).status_code for _ in range(maximo + 1)]
    assert estados == [401] * maximo + [429]


def test_el_limite_por_minuto_distingue_cuentas(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "clave-de-prueba-" * 4)

    class Peticion:
        client = None

        def __init__(self, autorizacion):
            self.headers = {"authorization": autorizacion}

    assert routes.clave_de_limite(Peticion(f"Bearer {create_access_token('u1')}")) == "cuenta:u1"
    assert routes.clave_de_limite(Peticion("Bearer falsificado")) == "ip:unknown"


def test_una_invitacion_con_barra_se_puede_revocar(registro):
    client, factory, _ = registro
    with factory.begin() as session:
        administrador = Usuario(correo="admin@example.com", hash_contrasena="x", rol="administrador")
        session.add(administrador)
        session.add(CodigoInvitacion(codigo="UTP/2026", usos_maximos=1, usos_hechos=0,
                                     vencimiento=datetime.now(timezone.utc) + timedelta(days=1)))
        session.flush()
        token = create_access_token(administrador.id)

    respuesta = client.delete(
        "/admin/invitaciones/UTP%2F2026", headers={"Authorization": f"Bearer {token}"}
    )

    assert respuesta.status_code == 204
    with factory() as session:
        assert session.get(CodigoInvitacion, "UTP/2026").revocada


def test_el_nombre_de_la_cuenta_se_oculta_sin_etiqueta_y_se_puede_restaurar():
    original = (
        "MARIA FERNANDA QUISPE ROJAS\nmaria@example.test\n"
        "Maria Quispe desarrolló servicios. Python y SQL."
    )
    masker = RegexMasker()

    oculto = ocultar_titular(masker.mask(original), "Maria Fernanda Quispe Rojas", "maria@example.test")

    assert "quispe" not in oculto.texto_enmascarado.casefold()
    assert "maria" not in oculto.texto_enmascarado.casefold()
    assert "Python y SQL." in oculto.texto_enmascarado
    assert masker.restore(oculto.texto_enmascarado, oculto.mapa) == original


def test_las_partes_del_nombre_no_alteran_marcadores_ni_otras_palabras():
    masker = RegexMasker()
    oculto = ocultar_titular(masker.mask("ana@example.test Analista Ana"), "Ana Email", "")
    assert oculto.texto_enmascarado.startswith("[EMAIL_1] Analista [PERSONA_")


def test_una_respuesta_no_parte_palabras_que_contienen_el_nombre():
    texto = preparar_aporte("Analicé datos con Ana", {"[PERSONA_1]": "Ana"}, RegexMasker())
    assert texto == "Analicé datos con [PERSONA_1]"


@pytest.mark.parametrize("dato", [
    "+34 612 345 678",
    "(01) 234-5678",
    "C.E. 001234567",
    "DNI 45.678.912",
    "Lima | Direccion: Av. Los Alamos 123",
    "Fecha de nacimiento: 12/03/2001",
    "www.persona-sintetica.dev",
    "behance.net/persona",
])
def test_formatos_habituales_se_enmascaran_y_se_restauran(dato):
    masker = RegexMasker()
    oculto = masker.mask(f"Contacto: {dato}")
    assert oculto.mapa, dato
    for original in oculto.mapa.values():
        assert original not in oculto.texto_enmascarado
    assert masker.restore(oculto.texto_enmascarado, oculto.mapa) == f"Contacto: {dato}"


@pytest.mark.parametrize("texto", [
    "Experiencia 2019 - 2024 con Python 3.12",
    "Atendí 1 200 000 registros en 2023",
    "CE 2020 certificación de calidad",
])
def test_cifras_corrientes_no_se_confunden_con_datos_personales(texto):
    assert RegexMasker().mask(texto).mapa == {}


def test_una_direccion_web_en_un_requisito_no_rompe_los_campos():
    campos = ["Dev", "", "Portafolio en github.com/usuario", "Python", "Dirección: Av. Uno 1", "SQL"]
    enmascarados, mapa = _enmascarar_campos(RegexMasker(), campos)
    assert len(enmascarados) == len(campos)
    assert enmascarados[3] == "Python" and enmascarados[5] == "SQL"
    assert "github.com/usuario" in mapa.values()


def test_un_servidor_que_gotea_no_supera_el_plazo():
    """Solo usa un servidor local de prueba; no sale a la red."""
    servidor = socket.socket()
    servidor.bind(("127.0.0.1", 0))
    servidor.listen(1)
    puerto = servidor.getsockname()[1]
    parar = threading.Event()

    def gotear():
        cliente, _ = servidor.accept()
        try:
            cliente.recv(4096)
            cliente.sendall(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n"
                b"Transfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
            )
            for _ in range(60):
                if parar.wait(0.2):
                    break
                cliente.sendall(b"0")
        except OSError:
            pass
        finally:
            cliente.close()

    hilo = threading.Thread(target=gotear, daemon=True)
    hilo.start()
    inicio = time.monotonic()
    try:
        _, _, leer, cerrar = url_segura.abrir(
            "127.0.0.1", "http", "localhost", puerto, "/", time.monotonic() + 1
        )
        try:
            leer(65536)
        except Exception:
            pass
        finally:
            cerrar()
        assert time.monotonic() - inicio < 4
    finally:
        parar.set()
        servidor.close()
        hilo.join(2)
