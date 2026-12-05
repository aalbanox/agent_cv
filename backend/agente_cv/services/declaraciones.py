"""Respuestas que la persona declara sobre requisitos, sin intervención de un modelo.

Una declaración no es evidencia del CV: se muestra como declarada y solo entra en
el archivo descargado si la persona lo pide. El texto se guarda enmascarado.
"""
from agente_cv.db import models as m
from agente_cv.ports.repository import RepositoryPort
from agente_cv.services.comparator import RuleComparator

_MAX_CADENA = 20
_ENCABEZADOS = {"es": "INFORMACIÓN ADICIONAL", "en": "ADDITIONAL INFORMATION"}


def declaradas(repo: RepositoryPort, adaptacion: m.Adaptacion) -> dict[str, str]:
    """Respuestas vigentes por texto de pregunta, incluidas las de adaptaciones base.

    Una respuesta vacía en una adaptación posterior retira la heredada.
    """
    cadena = [adaptacion]
    vistas = {adaptacion.id}
    while len(cadena) < _MAX_CADENA:
        base_id = (cadena[-1].opciones or {}).get("adaptacion_base")
        base = repo.get(m.Adaptacion, base_id) if base_id and base_id not in vistas else None
        if base is None:
            break
        cadena.append(base)
        vistas.add(base.id)
    respuestas: dict[str, str] = {}
    for fila in reversed(cadena):
        for pregunta in repo.list(m.Pregunta, adaptacion_id=fila.id):
            if pregunta.respuesta is not None:
                respuestas[pregunta.texto] = pregunta.respuesta
    return {texto: valor for texto, valor in respuestas.items() if valor}


def declaracion_de(requisito: dict, respuestas: dict[str, str]) -> str | None:
    """Respuesta dada a la pregunta que corresponde a un requisito evaluado."""
    if requisito.get("cumple") is True:
        return None
    termino = requisito["termino"]
    if requisito.get("dimension", "requisito") == "requisito":
        propia = RuleComparator._preguntar_por(
            termino,
            requisito.get("terminos_hallados") or [],
            requisito.get("terminos_sin_mencion") or [],
        )
        return respuestas.get(propia) if propia else None
    return next(
        (valor for texto, valor in respuestas.items() if f"«{termino}»" in texto), None
    )


def anexo(repo: RepositoryPort, adaptacion: m.Adaptacion) -> str:
    """Sección que se añade al CV cuando la persona pide incluir lo declarado."""
    opciones = adaptacion.opciones or {}
    comparacion = (adaptacion.resultado_json or {}).get("comparacion_inicial") or {}
    if not opciones.get("declaraciones_en_cv"):
        return ""
    respuestas = declaradas(repo, adaptacion)
    lineas = []
    for requisito in comparacion.get("requisitos_evaluados") or []:
        texto = declaracion_de(requisito, respuestas)
        if texto:
            asunto = ", ".join(requisito.get("terminos_sin_mencion") or []) or requisito["termino"]
            lineas.append(f"- {asunto.rstrip('.')}: {' '.join(texto.split())}")
    if not lineas:
        return ""
    encabezado = _ENCABEZADOS.get(opciones.get("idioma", "es"), _ENCABEZADOS["es"])
    return "\n".join(["", "", encabezado, *lineas])
