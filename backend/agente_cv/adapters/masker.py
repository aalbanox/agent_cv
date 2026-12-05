
import re
from agente_cv.ports.masker import MaskedText, MaskerPort


class RegexMasker(MaskerPort):

    PATRONES = {
        "EMAIL": re.compile(
            r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
            re.IGNORECASE,
        ),
        "TELEFONO": re.compile(
            r"(?<!\d)(?:\+?51[\s.-]?)?9\d{2}[\s.-]?\d{3}[\s.-]?\d{3}(?!\d)"
        ),
        "DNI": re.compile(r"(?<!\d)\d{8}(?!\d)"),
        "PERFIL": re.compile(
            r"(?i)(?:https?://)?(?:[a-z]{2,3}\.)?"
            r"(?:linkedin\.com/in|github\.com|gitlab\.com|behance\.net|dribbble\.com|"
            r"instagram\.com|facebook\.com|twitter\.com)/"
            r"[^\s,;|()<>\[\]\"]+"
        ),
        "WEB": re.compile(r"(?i)(?:https?://)?\bwww\.[^\s,;|()<>\[\]\"]+"),
    }
    # Teléfonos sin etiqueta, con prefijo internacional o código de ciudad.
    PATRON_TELEFONO_LIBRE = re.compile(
        r"(?<![\w+])\+\d{1,3}[ .-]?(?:\(\d{1,4}\)[ .-]?)?\d{2,4}(?:[ .-]?\d{2,4}){1,3}(?!\d)"
        r"|\(0\d{1,2}\)[ .-]?\d{3}[ .-]?\d{3,4}(?!\d)"
    )

    # Valores que solo se reconocen cuando llevan una etiqueta.
    PATRONES_ETIQUETADOS = (
        (
            "DNI",
            re.compile(
                r"(?i)(\b(?:dni|documento(?:\s+de\s+identidad)?)\b\s*(?:n[°ºo]\.?)?\s*:?\s*)"
                r"(\d{2}[ .]\d{3}[ .]\d{3})(?!\d)"
            ),
        ),
        (
            "DOCUMENTO",
            re.compile(
                r"(?i)(\b(?:carn[eé]t?\s+de\s+extranjer[ií]a|c\.e\.|ce(?=\s*:)|pasaporte|passport)"
                r"\s*(?:n[°ºo]\.?)?\s*:?\s*)((?=[A-Z-]*\d)[A-Z0-9-]{6,15})"
            ),
        ),
        (
            "DIRECCION",
            re.compile(
                r"(?im)((?:^|[|;·•])\s*(?:direcci[oó]n|domicilio|address)\s*:\s*)([^\r\n|;\[\x00]+)"
            ),
        ),
        (
            "NACIMIENTO",
            re.compile(
                r"(?i)(\b(?:fecha\s+de\s+nacimiento|nacimiento|date\s+of\s+birth)\s*:?\s*)"
                r"(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{1,2}\s+de\s+[a-zñ]+\s+(?:de\s+)?\d{4})"
            ),
        ),
    )

    PATRON_NOMBRE = re.compile(
        r"(?im)^(\s*(?:nombres?\s+y\s+apellidos?|apellidos?\s+y\s+nombres?|"
        r"nombre\s+completo|full\s+name|first\s+and\s+last\s+name|"
        r"nombre|name)\s*:\s*)([^\r\n,;|]+)"
    )
    PATRON_TELEFONO_ETIQUETADO = re.compile(
        r"(?im)^(\s*(?:tel[eé]fono|telf?\.?|cel\.?|celular|m[oó]vil|whatsapp|phone|mobile)"
        r"\s*:\s*)((?:\(\d{1,3}\)[\s.-]*)?\+?\d(?:[\s().-]*\d){6,14})(?!\d)"
    )

    def mask(self, texto: str) -> MaskedText:
        if not isinstance(texto, str):
            raise TypeError("El texto que se desea enmascarar debe ser string.")

        mapa: dict[str, str] = {}
        contadores: dict[str, int] = {}
        # Un texto ya enmascarado conserva sus marcadores: la numeración continúa.
        for tipo, numero in re.findall(r"\[([A-Z]+)_(\d+)\]", texto):
            contadores[tipo] = max(contadores.get(tipo, 0), int(numero))

        def reemplazar(tipo: str, valor: str) -> str:

            for marcador, original in mapa.items():
                if marcador.startswith(f"[{tipo}_") and original == valor:
                    return marcador

            contadores[tipo] = contadores.get(tipo, 0) + 1
            marcador = f"[{tipo}_{contadores[tipo]}]"
            mapa[marcador] = valor
            return marcador

        resultado = texto

        for tipo, patron in self.PATRONES_ETIQUETADOS:
            resultado = patron.sub(
                lambda c, t=tipo: c.group(1) + reemplazar(t, c.group(2)),
                resultado,
            )

        for tipo, patron in self.PATRONES.items():
            resultado = patron.sub(
                lambda coincidencia, t=tipo: reemplazar(t, coincidencia.group(0)),
                resultado,
            )

        def ocultar_telefono(coincidencia: re.Match) -> str:
            etiqueta = coincidencia.group(1)
            telefono = coincidencia.group(2).strip()
            return etiqueta + reemplazar("TELEFONO", telefono)

        resultado = self.PATRON_TELEFONO_ETIQUETADO.sub(
            ocultar_telefono,
            resultado,
        )

        resultado = self.PATRON_TELEFONO_LIBRE.sub(
            lambda c: reemplazar("TELEFONO", c.group(0)), resultado
        )

        def ocultar_nombre(coincidencia: re.Match) -> str:
            etiqueta = coincidencia.group(1)
            nombre = coincidencia.group(2).strip()

            if not nombre:
                return coincidencia.group(0)

            return etiqueta + reemplazar("PERSONA", nombre)

        resultado = self.PATRON_NOMBRE.sub(ocultar_nombre, resultado)

        return MaskedText(
            texto_enmascarado=resultado,
            mapa=mapa,
        )

    def restore(self, texto: str, mapa: dict[str, str]) -> str:
        if not isinstance(texto, str):
            raise TypeError("El texto que se desea restaurar debe ser string.")
        for marcador in sorted(mapa, key=len, reverse=True):
            texto = texto.replace(marcador, mapa[marcador])

        return texto
