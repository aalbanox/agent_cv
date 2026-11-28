"""Caso de uso de exportación: la API entrega una identidad ya autenticada.
La restauración reversible pertenece a MaskerPort (Cruz), no al exportador.
"""
from collections.abc import Callable
from agente_cv.db import models as m
from agente_cv.ports.repository import RepositoryPort
from agente_cv.ports.documents import ExporterPort, Formato, ExportedCV


def apply_approved(texto: str, cambios, *, rigor: str = 'moderado') -> str:
    if rigor not in {'moderado', 'estricto'}:
        raise ValueError('Rigor desconocido.')
    limit = 0 if rigor == 'estricto' else 1
    spans = []
    for c in cambios:
        if c.estado not in {'aprobado', 'rechazado', 'bloqueado'}:
            raise ValueError('Todavía hay cambios sin decidir (RN08).')
        if c.estado != 'aprobado':
            continue
        if c.nivel_fidelidad not in range(limit+1) or not c.fuente.strip():
            raise ValueError('El cambio aprobado no cumple las reglas de fidelidad.')
        old = c.texto_original
        if not old or texto.count(old) != 1:
            raise ValueError('El fragmento original no existe o es ambiguo; revisar la propuesta.')
        start = texto.index(old)
        spans.append((start, start+len(old), c.texto_propuesto))
    spans.sort()
    if any(a[1] > b[0] for a,b in zip(spans, spans[1:])):
        raise ValueError('Hay cambios aprobados que se superponen.')
    for start, end, new in reversed(spans):
        texto = texto[:start] + new + texto[end:]
    return texto

class ExportService:
    def __init__(self, repo: RepositoryPort, exporter: ExporterPort):
        self.repo = repo
        self.exporter = exporter

    def export(self, adaptacion_id: str, formato: Formato, *, restaurar: Callable[[str], str], plantilla: str = 'clasica', plantilla_id: str | None = None, idioma: str = 'es', longitud: str = 'original') -> ExportedCV:
        adaptation = self.repo.get(m.Adaptacion, adaptacion_id)
        if adaptation is None:
            raise LookupError('Recurso no encontrado.')
        # Contrato provisional de estados: coordinar con Centeno y Cruz.
        if adaptation.estado not in {'lista', 'aprobada', 'completada'}:
            raise ValueError('La adaptación todavía no está lista para exportar.')
        cv = self.repo.get(m.CV, adaptation.cv_id)
        if cv is None:
            raise LookupError('Recurso no encontrado.')
        if plantilla_id is not None:
            template = self.repo.get_template(plantilla_id)
            if template is None:
                raise LookupError('Plantilla no encontrada o no compatible con ATS.')
            plantilla = template.clave_exportador
        opciones = adaptation.opciones or {}
        if idioma != opciones.get('idioma', 'es') or longitud != opciones.get('longitud', 'original'):
            raise ValueError('Idioma o longitud requieren una adaptación verificada previamente.')
        texto = apply_approved(cv.texto_enmascarado, self.repo.list(m.Cambio, adaptacion_id=adaptacion_id), rigor=opciones.get('rigor', 'moderado'))
        # Guardar únicamente la versión enmascarada, nunca los datos restaurados en registros.
        result = self.exporter.export(restaurar(texto), formato, plantilla=plantilla, idioma=idioma)
        versions = self.repo.list(m.VersionCV, adaptacion_id=adaptacion_id)
        self.repo.add(m.VersionCV(adaptacion_id=adaptacion_id, numero=max((v.numero for v in versions), default=0)+1, contenido=texto, plantilla_id=plantilla_id, idioma=idioma, longitud=longitud))
        return result
