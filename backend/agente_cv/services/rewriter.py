import json
from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.analysis import SeccionCV
from agente_cv.schemas.rewriting import (
    CambioPropuesto,
    ReescrituraInput,
    ReescrituraSeccionOutput,
    ResultadoReescritura,
)
from agente_cv.services._llm_helpers import (
    invoke_structured,
    load_system_prompt,
    missing_placeholders,
)

REWRITER_SYSTEM_INSTRUCTION = load_system_prompt("rewriter.txt")


class SectionRewriter:
    """Reescritor por sección con trazabilidad de fuente para cada cambio (T12)."""

    def __init__(self, llm: LLMPort):
        self.llm = llm

    def rewrite_section(
        self,
        seccion: SeccionCV,
        data: ReescrituraInput,
    ) -> list[CambioPropuesto]:
        contexto_oferta = {
            "puesto": data.oferta_analizada.puesto,
            "palabras_clave_ats": data.oferta_analizada.palabras_clave_ats,
            "brechas_relevantes": [
                b.model_dump()
                for b in data.brechas
                if b.seccion_sugerida.casefold() == seccion.nombre.casefold()
                or not data.cv_analizado.secciones
            ],
        }
        respuestas = [r.model_dump() for r in data.respuestas_usuario]
        prompt = (
            f"Idioma destino: {data.idioma}\n"
            f"Longitud preferida: {data.longitud}\n"
            f"Modo de rigor: {data.rigor}\n"
            f"Tono: {data.tono}\n"
            f"Énfasis: {data.enfasis}\n"
            f"Nivel del puesto: {data.nivel_puesto}\n"
            f"{_bloque_guia(data.guia_carrera)}"
            f"Sección a reescribir: {seccion.nombre}\n"
            f"Contenido exacto de la sección:\n{seccion.contenido}\n\n"
            f"Evidencias verificables del CV: {json.dumps(data.cv_analizado.evidencias_verificables, ensure_ascii=False)}\n"
            f"Contexto de la oferta: {json.dumps(contexto_oferta, ensure_ascii=False)}\n"
            f"Respuestas aclaratorias del postulante: {json.dumps(respuestas, ensure_ascii=False)}\n\n"
            "Propón cambios concretos y útiles para esta sección."
        )
        salida = invoke_structured(
            self.llm,
            prompt=prompt,
            esquema=ReescrituraSeccionOutput,
            system_instruction=REWRITER_SYSTEM_INSTRUCTION,
        )
        return salida.cambios

    def secciones(self, data: ReescrituraInput) -> list[SeccionCV]:
        return data.cv_analizado.secciones or [
            SeccionCV(
                nombre="general",
                titulo_original="",
                contenido=data.texto_enmascarado,
                elementos=[],
            )
        ]

    def rewrite(self, data: ReescrituraInput) -> ResultadoReescritura:
        return self.consolidar(
            data,
            [(s, self.rewrite_section(s, data)) for s in self.secciones(data)],
        )

    def consolidar(
        self,
        data: ReescrituraInput,
        propuestas_por_seccion: list[tuple[SeccionCV, list[CambioPropuesto]]],
    ) -> ResultadoReescritura:
        """Descarta propuestas sin anclaje único y literal en el CV (RN06)."""
        cambios_validos: list[CambioPropuesto] = []
        advertencias: list[str] = []
        occupied_spans: list[tuple[int, int]] = []

        for seccion, propuestas in propuestas_por_seccion:
            for cambio in propuestas:
                aceptado, advertencia = _validate_against_cv(
                    cambio,
                    data.texto_enmascarado,
                    occupied_spans,
                    default_section=seccion.nombre,
                )
                if advertencia:
                    advertencias.append(advertencia)
                if aceptado is not None:
                    start = data.texto_enmascarado.index(aceptado.texto_original)
                    occupied_spans.append((start, start + len(aceptado.texto_original)))
                    cambios_validos.append(aceptado)

        return ResultadoReescritura(cambios=cambios_validos, advertencias=advertencias)


def _bloque_guia(guia: str) -> str:
    if not guia.strip():
        return ""
    return (
        "Guía de la carrera (orienta el vocabulario; no son datos de la persona y "
        f"no deben afirmarse si el CV no los respalda):\n{guia.strip()}\n"
    )


def _validate_against_cv(
    cambio: CambioPropuesto,
    texto_enmascarado: str,
    occupied_spans: list[tuple[int, int]],
    *,
    default_section: str,
) -> tuple[CambioPropuesto | None, str | None]:
    seccion = cambio.seccion.strip() or default_section
    normalizado = cambio.model_copy(update={"seccion": seccion})

    if normalizado.texto_original == normalizado.texto_propuesto:
        return None, f"[{seccion}] Se descartó un cambio sin modificación real."

    occurrences = texto_enmascarado.count(normalizado.texto_original)
    if occurrences == 0:
        return None, f"[{seccion}] Se descartó un cambio cuyo texto_original no existe literalmente en el CV."
    if occurrences > 1:
        return None, f"[{seccion}] Se descartó un cambio porque texto_original aparece más de una vez (ambiguo)."

    faltantes = missing_placeholders(normalizado.texto_original, normalizado.texto_propuesto)
    if faltantes:
        return None, f"[{seccion}] Se descartó un cambio que eliminaba marcadores de privacidad: {', '.join(faltantes)}."

    start = texto_enmascarado.index(normalizado.texto_original)
    end = start + len(normalizado.texto_original)
    if any(start < occ_end and end > occ_start for occ_start, occ_end in occupied_spans):
        return None, f"[{seccion}] Se descartó un cambio que se superpone con otro ya propuesto."

    return normalizado, None
