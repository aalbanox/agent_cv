"""Material verificable de una adaptación para generar texto nuevo (RN19)."""
import json
import re
from dataclasses import dataclass

from agente_cv.db import models as m
from agente_cv.export_text import apply_approved
from agente_cv.ports.masker import MaskerPort
from agente_cv.ports.repository import RepositoryPort
from agente_cv.schemas.analysis import CVAnalizado
from agente_cv.services.pipeline import enmascarar_oferta
from agente_cv.services.versions import todos_decididos

MARCADOR = re.compile(r"\[[A-Z0-9_]{2,}\]")
CITA_MINIMA = 8


@dataclass(frozen=True)
class Fuentes:
    """Todo el texto está enmascarado; ``mapa_oferta`` permite restaurar la oferta."""

    cv_texto: str
    cv: CVAnalizado
    puesto: str
    empresa: str
    requisitos: list[str]
    brechas: list[str]
    mapa_oferta: dict[str, str]
    idioma: str
    rigor: str
    decidida: bool

    @property
    def nivel_maximo(self) -> int:
        return 0 if self.rigor == "estricto" else 1


def reunir(repo: RepositoryPort, adaptacion: m.Adaptacion, masker: MaskerPort) -> Fuentes:
    cv = repo.get(m.CV, adaptacion.cv_id)
    resultado = adaptacion.resultado_json
    if cv is None or resultado is None:
        raise LookupError("Recurso no encontrado.")
    opciones = adaptacion.opciones or {}
    rigor = opciones.get("rigor", "moderado")
    cambios = repo.list(m.Cambio, adaptacion_id=adaptacion.id)
    decidida = todos_decididos(cambios)
    texto = (
        apply_approved(cv.texto_enmascarado, cambios, rigor=rigor)
        if decidida
        else cv.texto_enmascarado
    )
    oferta = resultado.get("oferta") or {}
    # El resultado guarda la oferta restaurada: se vuelve a enmascarar (RN04).
    contexto = {
        "puesto": oferta.get("puesto", ""),
        "empresa": oferta.get("empresa", ""),
        "requisitos": [r.get("termino", "") for r in oferta.get("requisitos", [])],
        "brechas": [b.requisito_faltante for b in repo.list(m.Brecha, adaptacion_id=adaptacion.id)],
    }
    enmascarado, mapa_oferta = enmascarar_oferta(masker, json.dumps(contexto, ensure_ascii=False))
    contexto = json.loads(enmascarado)
    return Fuentes(
        cv_texto=texto,
        cv=CVAnalizado.model_validate(resultado.get("cv") or {}),
        puesto=contexto["puesto"],
        empresa=contexto["empresa"],
        requisitos=contexto["requisitos"],
        brechas=contexto["brechas"],
        mapa_oferta=mapa_oferta,
        idioma=opciones.get("idioma", "es"),
        rigor=rigor,
        decidida=decidida,
    )


def cita_literal(cita: str, texto: str) -> bool:
    limpia = " ".join(cita.split())
    sin_marcadores = MARCADOR.sub("", limpia).strip()
    return len(sin_marcadores) >= CITA_MINIMA and limpia in " ".join(texto.split())


def marcadores_conocidos(generado: str, fuentes: Fuentes) -> bool:
    """Un marcador que no viene del CV ni de la oferta no se podría restaurar."""
    return all(
        marca in fuentes.cv_texto or marca in fuentes.mapa_oferta
        for marca in MARCADOR.findall(generado)
    )
