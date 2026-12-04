"""Guía del reescritor a partir del catálogo y de ejemplos aprobados (RF29, RF30).

Al prompt solo llegan términos que escribió un administrador y nombres de
sección de un vocabulario fijo. El texto de los ejemplos nunca se envía.
"""
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from agente_cv.adapters.parser import detect_sections
from agente_cv.db import models as m


def construir_guia(session: Session, carrera: m.Carrera) -> str:
    lineas = [f"Carrera: {carrera.nombre}"]
    if carrera.palabras_clave:
        lineas.append("Palabras clave habituales: " + ", ".join(carrera.palabras_clave))
    if carrera.competencias:
        lineas.append("Competencias habituales: " + ", ".join(carrera.competencias))
    textos = session.scalars(
        select(m.EjemploBiblioteca.texto_anonimizado).where(
            m.EjemploBiblioteca.carrera == carrera.nombre
        )
    ).all()
    if textos:
        conteo = Counter(seccion for texto in textos for seccion in detect_sections(texto))
        frecuentes = [nombre for nombre, veces in conteo.most_common() if veces * 2 >= len(textos)]
        if frecuentes:
            lineas.append(
                f"Secciones frecuentes en {len(textos)} ejemplo(s) aprobado(s): "
                + ", ".join(frecuentes)
            )
    return "\n".join(lineas)
