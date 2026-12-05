"""Versiones del CV adaptado (RF24, RN05) y recálculo determinista (RF16)."""
from collections.abc import Sequence

from agente_cv.db import models as m
from agente_cv.export_text import apply_approved, es_declarado
from agente_cv.ports.repository import RepositoryPort
from agente_cv.schemas.analysis import CVAnalizado, OfertaAnalizada, SeccionCV
from agente_cv.schemas.comparison import ComparacionInput, ResultadoComparacion
from agente_cv.services.comparator import RuleComparator

ESTADOS_FINALES = {"aprobado", "rechazado", "bloqueado"}


def todos_decididos(cambios: Sequence) -> bool:
    return all(cambio.estado in ESTADOS_FINALES for cambio in cambios)


def cv_con_cambios(cv: CVAnalizado, cambios: Sequence) -> CVAnalizado:
    """Aplica los cambios aprobados al análisis, sin tocar las evidencias de nivel."""
    # Lo declarado no cuenta como evidencia del CV: se informa aparte.
    aprobados = [c for c in cambios if c.estado == "aprobado" and not es_declarado(c)]

    def aplicar(texto: str) -> str:
        for cambio in aprobados:
            texto = texto.replace(cambio.texto_original, cambio.texto_propuesto)
        return texto

    nuevo = cv.model_copy(deep=True)
    nuevo.perfil_resumido = aplicar(nuevo.perfil_resumido)
    nuevo.habilidades_detectadas = [aplicar(t) for t in nuevo.habilidades_detectadas]
    nuevo.experiencias_clave = [aplicar(t) for t in nuevo.experiencias_clave]
    for seccion in nuevo.secciones:
        seccion.contenido = aplicar(seccion.contenido)
        seccion.elementos = [aplicar(t) for t in seccion.elementos]
    if aprobados:
        nuevo.secciones.append(
            SeccionCV(
                nombre="cambios_aprobados",
                contenido="\n".join(c.texto_propuesto for c in aprobados),
            )
        )
    return nuevo


def comparacion_final(resultado: dict | None, cambios: Sequence) -> ResultadoComparacion | None:
    if not resultado or "cv" not in resultado or "oferta" not in resultado:
        return None
    return RuleComparator().compare(
        ComparacionInput(
            cv=cv_con_cambios(CVAnalizado.model_validate(resultado["cv"]), cambios),
            oferta=OfertaAnalizada.model_validate(resultado["oferta"]),
        )
    )


def sincronizar_version(
    repo: RepositoryPort,
    adaptacion: m.Adaptacion,
    *,
    plantilla_clave: str | None = None,
    plantilla_id: str | None = None,
) -> m.VersionCV | None:
    """Crea una versión nueva si todo está decidido y algo cambió.

    El texto del CV original nunca se modifica; la versión se guarda enmascarada.
    """
    cambios = repo.list(m.Cambio, adaptacion_id=adaptacion.id)
    if not todos_decididos(cambios):
        return None
    cv = repo.get(m.CV, adaptacion.cv_id)
    if cv is None:
        raise LookupError("Recurso no encontrado.")
    opciones = adaptacion.opciones or {}
    contenido = apply_approved(
        cv.texto_enmascarado,
        cambios,
        rigor=opciones.get("rigor", "moderado"),
        idioma=opciones.get("idioma", "es"),
    )
    versiones = sorted(
        repo.list(m.VersionCV, adaptacion_id=adaptacion.id), key=lambda v: v.numero
    )
    ultima = versiones[-1] if versiones else None
    if plantilla_clave is None:
        # Una decisión no cambia la plantilla elegida en la última exportación.
        plantilla_clave = ultima.plantilla_clave if ultima else "clasica"
        plantilla_id = ultima.plantilla_id if ultima else None
    if (
        ultima is not None
        and ultima.contenido == contenido
        and ultima.plantilla_clave == plantilla_clave
        and ultima.plantilla_id == plantilla_id
    ):
        return ultima
    comparacion = comparacion_final(adaptacion.resultado_json, cambios)
    return repo.add(
        m.VersionCV(
            adaptacion_id=adaptacion.id,
            numero=(ultima.numero + 1) if ultima else 1,
            contenido=contenido,
            plantilla_id=plantilla_id,
            plantilla_clave=plantilla_clave,
            idioma=opciones.get("idioma", "es"),
            longitud=opciones.get("longitud", "original"),
            requisitos_json=(
                [r.model_dump(mode="json") for r in comparacion.requisitos_evaluados]
                if comparacion is not None
                else None
            ),
        )
    )
