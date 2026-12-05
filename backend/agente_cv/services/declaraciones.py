"""Respuestas que la persona declara sobre requisitos, sobre lo que su CV no muestra.

Una declaración no es evidencia del CV: se muestra como declarada y solo entra en
el archivo como una redacción aprobada. El texto se guarda enmascarado.
"""
import re

from agente_cv.db import models as m
from agente_cv.ports.repository import RepositoryPort
from agente_cv.services.comparator import RuleComparator

_MAX_CADENA = 20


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


def asunto_de(pregunta: str, requisitos: list[dict]) -> str:
    """Tema de una pregunta: lo que falta del requisito, o lo citado entre comillas."""
    for requisito in requisitos:
        if declaracion_de(requisito, {pregunta: pregunta}):
            return (", ".join(requisito.get("terminos_sin_mencion") or []) or requisito["termino"]).rstrip(".")
    citas = re.findall(r"«([^»]+)»", pregunta)
    return (citas[-1] if citas else pregunta).rstrip(".")
