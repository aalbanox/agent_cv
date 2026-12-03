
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
    }

    PATRON_NOMBRE = re.compile(
        r"(?im)^(\s*(?:nombres?\s+y\s+apellidos?|nombre\s+completo|"
        r"nombre)\s*:\s*)([^\r\n,;|]+)"
    )

    def mask(self, texto: str) -> MaskedText:
        if not isinstance(texto, str):
            raise TypeError("El texto que se desea enmascarar debe ser string.")

        mapa: dict[str, str] = {}
        contadores: dict[str, int] = {}

        def reemplazar(tipo: str, valor: str) -> str:

            for marcador, original in mapa.items():
                if marcador.startswith(f"[{tipo}_") and original == valor:
                    return marcador

            contadores[tipo] = contadores.get(tipo, 0) + 1
            marcador = f"[{tipo}_{contadores[tipo]}]"
            mapa[marcador] = valor
            return marcador

        resultado = texto

        for tipo, patron in self.PATRONES.items():
            resultado = patron.sub(
                lambda coincidencia, t=tipo: reemplazar(t, coincidencia.group(0)),
                resultado,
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
