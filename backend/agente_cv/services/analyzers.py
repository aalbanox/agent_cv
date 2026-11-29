import json
from typing import Sequence
from agente_cv.ports.llm import LLMPort
from agente_cv.schemas.analysis import (
    CVAnalisisInput,
    CVAnalizado,
    OfertaAnalizada,
    OfertaInput,
    RequisitoExtraido,
)
from agente_cv.services._llm_helpers import (
    dedupe_strings,
    invoke_structured,
    load_system_prompt,
)

OFFER_SYSTEM_INSTRUCTION = load_system_prompt("offer.txt")
CV_SYSTEM_INSTRUCTION = load_system_prompt("cv.txt")


class OfferAnalyzer:
    """Analizador de ofertas laborales (T07)."""

    def __init__(self, llm: LLMPort):
        self.llm = llm

    def analyze(self, oferta: OfertaInput | str) -> OfertaAnalizada:
        entrada = OfertaInput(texto=oferta) if isinstance(oferta, str) else oferta
        prompt = (
            "Analiza la siguiente oferta laboral y devuelve el resultado en el esquema solicitado.\n"
            f"Origen: {entrada.origen}\n"
            f"Texto de la oferta:\n{entrada.texto}"
        )
        parsed = invoke_structured(
            self.llm,
            prompt=prompt,
            esquema=OfertaAnalizada,
            system_instruction=OFFER_SYSTEM_INSTRUCTION,
        )
        return OfertaAnalizada(
            puesto=parsed.puesto,
            empresa=parsed.empresa,
            idioma_oferta=parsed.idioma_oferta,
            requisitos=_dedupe_requisitos(parsed.requisitos),
            palabras_clave_ats=dedupe_strings(parsed.palabras_clave_ats),
            responsabilidades_clave=dedupe_strings(parsed.responsabilidades_clave),
        )


class CVAnalyzer:
    """Analizador estructurado de CV enmascarado (T07)."""

    def __init__(self, llm: LLMPort):
        self.llm = llm

    def analyze(
        self,
        cv: CVAnalisisInput | str,
        secciones_detectadas: Sequence[str] = (),
    ) -> CVAnalizado:
        if isinstance(cv, str):
            entrada = CVAnalisisInput(
                texto_enmascarado=cv,
                secciones_detectadas=list(secciones_detectadas),
            )
        else:
            entrada = cv
        pistas = json.dumps(entrada.secciones_detectadas, ensure_ascii=False)
        prompt = (
            "Analiza el siguiente CV ya enmascarado y extrae su estructura y evidencias.\n"
            f"Secciones sugeridas por el parser: {pistas}\n"
            f"Texto del CV:\n{entrada.texto_enmascarado}"
        )
        parsed = invoke_structured(
            self.llm,
            prompt=prompt,
            esquema=CVAnalizado,
            system_instruction=CV_SYSTEM_INSTRUCTION,
        )
        return CVAnalizado(
            perfil_resumido=parsed.perfil_resumido.strip(),
            secciones=parsed.secciones,
            habilidades_detectadas=dedupe_strings(parsed.habilidades_detectadas),
            experiencias_clave=dedupe_strings(parsed.experiencias_clave),
            idiomas_detectados=dedupe_strings(parsed.idiomas_detectados),
            evidencias_verificables=dedupe_strings(parsed.evidencias_verificables),
        )


def _dedupe_requisitos(requisitos: list[RequisitoExtraido]) -> list[RequisitoExtraido]:
    seen: set[tuple[str, str]] = set()
    unique: list[RequisitoExtraido] = []
    for req in requisitos:
        key = (req.tipo, req.termino.casefold())
        if key not in seen:
            seen.add(key)
            unique.append(req)
    return unique
