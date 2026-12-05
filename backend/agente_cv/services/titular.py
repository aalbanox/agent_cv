"""Oculta el nombre y el correo de la cuenta dentro de un CV (RN04)."""
import re

from agente_cv.ports.masker import MaskedText

PARTICULAS = {"del", "las", "los", "van", "von"}
MARCADOR = r"\[[A-Z0-9_]+\]"


def ocultar_titular(enmascarado: MaskedText, nombre: str, correo: str) -> MaskedText:
    """Sustituye cada forma escrita por un marcador propio, para poder restaurarla."""
    nombre = " ".join(nombre.split())
    partes = [p for p in nombre.split() if len(p) >= 3 and p.casefold() not in PARTICULAS]
    buscados = [("EMAIL", correo.strip())] if correo.strip() else []
    buscados += [("PERSONA", valor) for valor in ([nombre] if len(partes) > 1 else []) + partes]
    texto, mapa = enmascarado.texto_enmascarado, dict(enmascarado.mapa)
    for tipo, valor in buscados:
        patron = r"\s+".join(re.escape(p) for p in valor.split())
        busqueda = re.compile(rf"({MARCADOR})|(?<!\w){patron}(?!\w)", re.IGNORECASE)

        def reemplazar(hallazgo: re.Match, tipo: str = tipo) -> str:
            if hallazgo.group(1):
                return hallazgo.group(1)
            original = hallazgo.group(0)
            for marcador, guardado in mapa.items():
                if marcador.startswith(f"[{tipo}_") and guardado == original:
                    return marcador
            usados = [int(n) for n in re.findall(rf"\[{tipo}_(\d+)\]", " ".join(mapa) + texto)]
            marcador = f"[{tipo}_{max(usados, default=0) + 1}]"
            mapa[marcador] = original
            return marcador

        texto = busqueda.sub(reemplazar, texto)
    return MaskedText(texto_enmascarado=texto, mapa=mapa)
