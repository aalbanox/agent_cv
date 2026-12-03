"""Texto que la persona añade después de cargar el CV y que irá a un LLM (RN04)."""
from agente_cv.ports.masker import MaskerPort


class AporteConDatosPersonales(ValueError):
    """El texto contiene datos que el enmascarador reconoce y no se pueden mapear."""


def preparar_aporte(texto: str, mapa_cv: dict[str, str], masker: MaskerPort) -> str:
    """Sustituye datos ya conocidos del CV y rechaza datos personales nuevos."""
    limpio = texto.strip()
    for marcador, original in sorted(mapa_cv.items(), key=lambda par: len(par[1]), reverse=True):
        if original:
            limpio = limpio.replace(original, marcador)
    if masker.mask(limpio).texto_enmascarado != limpio:
        raise AporteConDatosPersonales("El texto incluye datos personales.")
    return limpio
