"""Cada línea declarada va donde corresponde dentro del CV."""
from types import SimpleNamespace

from agente_cv.adapters.maquetado import estructurar, ubicaciones
from agente_cv.api.routes import get_llm
from agente_cv.export_text import FUENTE_DECLARADA, SECCION_DECLARADA, apply_approved
from agente_cv.ports.llm import LLMPort
from agente_cv.services.redaccion import _ubicar
from main import app
from test_adaptations_t14 import api_setup  # noqa: F401
from test_declaraciones import con_redactor, preparar, responder

CV = "\n".join([
    "PERSONA SINTÉTICA",
    "EXPERIENCIA",
    "Practicante de TI — ENTIDADX (Autoridad Ficticia) | Junio 2026",
    "- Desarrollé un portal.",
    "PROYECTOS",
    "Zafiro — editor de ejemplo | Privado",
    "- Efectos en tiempo real.",
    "HABILIDADES TÉCNICAS",
    "- Lenguajes: Python",
    "IDIOMAS",
    "Español: Nativo | Inglés: B1",
])
CARGO = "Practicante de TI — ENTIDADX (Autoridad Ficticia)"
PROYECTO = "Zafiro — editor de ejemplo"


def declarado(lugar, texto):
    return SimpleNamespace(estado="aprobado", nivel_fidelidad=1, fuente=FUENTE_DECLARADA,
                           seccion=lugar, texto_original="x", texto_propuesto=texto)


def test_los_lugares_son_cargos_proyectos_y_habilidades():
    assert list(ubicaciones(CV)) == [CARGO, PROYECTO, "Habilidades"]
    assert ("texto", "Español: Nativo | Inglés: B1") in [(b.tipo, b.texto) for b in estructurar(CV)]


def test_cada_linea_se_inserta_al_final_de_su_lugar():
    texto = apply_approved(CV, [
        declarado(CARGO, "Sistema de tickets."),
        declarado("Habilidades", "MSSQL."),
        declarado(SECCION_DECLARADA, "Otro dato."),
    ]).split("\n")
    assert texto[texto.index("- Desarrollé un portal.") + 1] == "- Sistema de tickets."
    assert texto[texto.index("- Lenguajes: Python") + 1] == "- MSSQL."
    assert texto[-2:] == ["INFORMACIÓN ADICIONAL", "- Otro dato."]


def test_lo_que_la_persona_nombra_manda_sobre_el_modelo():
    lugares = list(ubicaciones(CV))
    assert _ubicar("lo usé en entidadx", 1, lugares) == CARGO
    assert _ubicar("lo apliqué en zafiro", None, lugares) == PROYECTO
    assert _ubicar("lo vi en un curso", 2, lugares) == "Habilidades"
    assert _ubicar("lo vi en un curso", 9, lugares) == SECCION_DECLARADA


def test_solo_se_mueven_lineas_declaradas_a_lugares_existentes(api_setup):
    client, *_ = api_setup
    url, pregunta = preparar(client)
    con_redactor("Línea redactada.")
    detalle = responder(client, url, pregunta, "lo vi en clase").json()
    original, nuevo = detalle["resultado"]["cambios"][0], detalle["resultado"]["cambios"][-1]
    assert nuevo["seccion"] == SECCION_DECLARADA and SECCION_DECLARADA in detalle["ubicaciones"]

    destino = {"ubicacion": SECCION_DECLARADA}
    assert client.put(f"{url}/cambios/{nuevo['id']}/ubicacion", json=destino).status_code == 200
    assert client.put(f"{url}/cambios/{original['id']}/ubicacion", json=destino).status_code == 409
    inexistente = {"ubicacion": "Cargo inventado"}
    assert client.put(f"{url}/cambios/{nuevo['id']}/ubicacion", json=inexistente).status_code == 422


def con_dos_lineas():
    primera, segunda = "Entorno X: estudiado en un curso.", "Construyó un inventario."

    class Redactor(LLMPort):
        def generar(self, prompt, esquema, system_instruction=None):
            if esquema.__name__ == "Redacciones":
                return {"redacciones": [{"id": 0, "texto": t} for t in (primera, segunda, segunda)]}
            return {"nivel_fidelidad": 1, "es_fiel": True, "razon": "Revisado."}

    app.dependency_overrides[get_llm] = Redactor
    return [primera, segunda]


def test_una_respuesta_dividida_da_dos_lineas_que_se_conservan_juntas(api_setup):
    client, *_ = api_setup
    url, pregunta = preparar(client)
    esperadas = con_dos_lineas()
    texto = "lo estudie en un curso y construi un inventario"
    cambios = responder(client, url, pregunta, texto).json()["resultado"]["cambios"]
    nuevos = [c for c in cambios if c["fuente"] == FUENTE_DECLARADA]
    assert sorted(c["texto_propuesto"] for c in nuevos) == sorted(esperadas)
    ids = {c["id"] for c in nuevos}

    assert client.patch(f"{url}/cambios/{nuevos[0]['id']}", json={"estado": "rechazado"}).status_code == 200
    assert client.patch(f"{url}/cambios/{nuevos[1]['id']}", json={"estado": "aprobado"}).status_code == 200
    detalle = responder(client, url, pregunta, texto).json()
    assert ids <= {c["id"] for c in detalle["resultado"]["cambios"]}
    assert detalle["redacciones_disponibles"] == 2

    detalle = responder(client, url, pregunta, texto + " en equipo").json()
    assert not ids & {c["id"] for c in detalle["resultado"]["cambios"]}


def test_al_dividir_la_habilidad_no_sigue_al_cargo_nombrado():
    lugares = list(ubicaciones(CV))
    respuesta = "lo estudie en clase y lo use en entidadx"
    assert _ubicar(respuesta, 2, lugares, "Entorno X: estudiado en clase.") == "Habilidades"
    assert _ubicar(respuesta, None, lugares, "Construyó un inventario.") == CARGO
    assert _ubicar(respuesta, 1, lugares, "Construyó un inventario.") == PROYECTO
