"""Explicación requisito por requisito (RF18).

La falta de una mención en el CV se informa como falta de evidencia, no como
una afirmación sobre lo que la persona sabe o no sabe.
"""
from collections import Counter

TEXTOS = {
    "cumple": "Hay evidencia en el CV que cubre este requisito.",
    "parcial": "La evidencia del CV está un escalón por debajo de lo pedido.",
    "por_debajo": "La evidencia del CV está varios escalones por debajo de lo pedido.",
    "sin_evidencia": (
        "No se encontró una mención literal en el CV. No significa que no lo tengas."
    ),
    "indeterminado": "No hay datos suficientes para decidir.",
    "con_menciones": "Tu CV menciona parte de lo pedido. No basta para darlo por cumplido.",
    "declarado": "Lo declaraste tú. No está comprobado con el texto del CV.",
}


def estado_de(requisito: dict) -> str:
    puntaje = requisito.get("puntaje")
    if requisito.get("cumple") is None or puntaje is None:
        return "con_menciones" if requisito.get("terminos_hallados") else "indeterminado"
    if requisito["cumple"]:
        return "cumple"
    if not requisito.get("evidencia_cv"):
        return "sin_evidencia"
    return "parcial" if puntaje >= 50 else "por_debajo"


def explicar(
    requisitos: list[dict] | None,
    declaraciones: list[str | None] | None = None,
    *,
    aplicar: bool = False,
) -> dict | None:
    if requisitos is None:
        return None
    detalle = []
    for indice, requisito in enumerate(requisitos):
        estado = estado_de(requisito)
        declaracion = declaraciones[indice] if declaraciones else None
        if aplicar and declaracion and estado in {"indeterminado", "con_menciones"}:
            estado = "declarado"
        detalle.append(
            {
                "tipo": requisito.get("tipo"),
                "termino": requisito.get("termino"),
                "dimension": requisito.get("dimension", "requisito"),
                "estado": estado,
                "evidencia": requisito.get("evidencia_cv"),
                "explicacion": TEXTOS[estado],
                "declaracion": declaracion,
                "terminos_hallados": requisito.get("terminos_hallados", []),
                "terminos_sin_mencion": requisito.get("terminos_sin_mencion", []),
            }
        )
    conteo = Counter(item["estado"] for item in detalle)
    return {"requisitos": detalle, "resumen": {clave: conteo.get(clave, 0) for clave in TEXTOS}}


ESTADO_PUNTAJE = {
    "visible": False,
    "estado": "preliminar",
    "motivo": "El puntaje se mantiene oculto hasta validar las reglas de RN09.",
}
