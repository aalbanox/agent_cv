"""Reconoce la estructura del texto de un CV para darle formato, sin cambiar palabras."""
import re
from dataclasses import dataclass

from agente_cv.adapters.parser import detect_sections

# Los PDF suelen entregar la viñeta como un carácter de control o de fuente privada.
_VINETA = re.compile(r"^\s*(?:[\x7f\x95•●▪■□◦‣⁃∙·]|[-*–](?=\s))\s*")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_UNE_AL_FINAL = re.compile(
    r"(?:[,|(/–—-]|\b(?:a|al|con|de|del|el|en|la|las|los|o|para|por|un|una|y|and|of|the|to|with))$",
    re.IGNORECASE,
)
# Por encima de este ancho el origen no cortaba renglones: cada línea es un párrafo.
_ANCHO_MAXIMO_CORTADO = 125
_ANCHO_MINIMO_CORTADO = 60


@dataclass(frozen=True)
class Bloque:
    tipo: str  # nombre | contacto | titulo | entrada | vineta | texto | espacio
    texto: str = ""
    inicio: int = 0  # líneas del texto de origen que ocupa el bloque
    fin: int = 0


def _es_titulo(linea: str) -> bool:
    if detect_sections(linea):
        return True
    letras = [c for c in linea if c.isalpha()]
    return len(letras) >= 4 and len(linea) <= 45 and all(c.isupper() for c in letras)


def _limpiar(linea: str) -> tuple[bool, str]:
    """Indica si la línea era una viñeta y devuelve su texto sin la marca."""
    marca = _VINETA.match(linea)
    texto = linea[marca.end():] if marca else linea
    return bool(marca), " ".join(_CONTROL.sub(" ", texto).split())


def _seccion(titulo: str) -> str:
    detectadas = detect_sections(titulo)
    return detectadas[0] if detectadas else ""


def ubicaciones(texto: str) -> dict[str, int]:
    """Lugares del CV donde cabe una línea nueva: etiqueta y última línea que ocupa.

    Son cada cargo o proyecto y la sección de habilidades.
    """
    lugares: dict[str, int] = {}
    seccion, abierto = "", ""
    for bloque in estructurar(texto):
        if bloque.tipo == "titulo":
            seccion = _seccion(bloque.texto)
            abierto = "Habilidades" if seccion == "habilidades" else ""
        elif bloque.tipo == "entrada" and seccion in {"experiencia", "proyectos"}:
            abierto = bloque.texto.split(" | ")[0].strip()[:255]
        if abierto and bloque.tipo != "espacio":
            lugares[abierto] = bloque.fin
    return lugares


def estructurar(texto: str) -> list[Bloque]:
    lineas = texto.splitlines()
    # Ancho habitual y no máximo: una línea suelta muy larga no cambia el origen.
    anchos = sorted(len(linea) for linea in lineas if linea.strip())
    largo = anchos[int(0.9 * (len(anchos) - 1))] if anchos else 0
    cortado = _ANCHO_MINIMO_CORTADO <= largo <= _ANCHO_MAXIMO_CORTADO
    bloques: list[Bloque] = []
    anterior = ""  # último renglón físico del bloque abierto
    hay_titulo = False
    seccion = ""
    for indice, linea in enumerate(lineas):
        es_vineta, limpia = _limpiar(linea)
        if not limpia:
            bloques.append(Bloque("espacio", "", indice, indice))
            anterior = ""
            continue
        primero = not any(b.tipo != "espacio" for b in bloques)
        titulo = not primero and not es_vineta and _es_titulo(limpia)
        if anterior and not es_vineta and not titulo and bloques[-1].tipo != "nombre":
            lleno = cortado and hay_titulo and len(anterior) >= largo * 0.75
            sigue = (
                _UNE_AL_FINAL.search(anterior)
                or (hay_titulo and limpia[0].islower())
                or (lleno and not anterior.endswith((".", ":")))
            )
            if sigue:
                ultimo = bloques[-1]
                bloques[-1] = Bloque(ultimo.tipo, f"{ultimo.texto} {limpia}", ultimo.inicio, indice)
                anterior = limpia
                continue
        if titulo:
            bloques.append(Bloque("titulo", limpia, indice, indice))
            hay_titulo, anterior = True, ""
            seccion = _seccion(limpia)
            continue
        if primero:
            tipo = "nombre" if len(limpia) <= 60 else "texto"
        elif es_vineta:
            tipo = "vineta"
        elif not hay_titulo:
            tipo = "contacto"
        elif seccion not in {"idiomas", "habilidades", "perfil"} and ("—" in limpia or " | " in limpia):
            tipo = "entrada"
        else:
            tipo = "texto"
        bloques.append(Bloque(tipo, limpia, indice, indice))
        anterior = limpia
    return bloques
