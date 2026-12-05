"""Cada línea declarada va donde corresponde dentro del CV."""
from types import SimpleNamespace

from agente_cv.adapters.maquetado import estructurar, ubicaciones
from agente_cv.export_text import FUENTE_DECLARADA, SECCION_DECLARADA, apply_approved
from agente_cv.services.redaccion import _ubicar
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
