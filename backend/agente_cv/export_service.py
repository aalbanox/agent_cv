"""Caso de uso de exportación: la API entrega una identidad ya autenticada.
La restauración reversible pertenece a MaskerPort (Cruz), no al exportador.
"""
from collections.abc import Callable

from agente_cv.db import models as m
from agente_cv.export_text import apply_approved, reordenar_secciones
from agente_cv.ports.documents import ExportedCV, ExporterPort, Formato
from agente_cv.ports.repository import RepositoryPort
from agente_cv.services.versions import sincronizar_version

__all__ = ['ExportService', 'apply_approved']


class ExportService:
    def __init__(self, repo: RepositoryPort, exporter: ExporterPort):
        self.repo = repo
        self.exporter = exporter

    def export(self, adaptacion_id: str, formato: Formato, *, restaurar: Callable[[str], str], plantilla: str = 'clasica', plantilla_id: str | None = None, idioma: str | None = None, longitud: str | None = None) -> ExportedCV:
        adaptation = self.repo.get(m.Adaptacion, adaptacion_id)
        if adaptation is None:
            raise LookupError('Recurso no encontrado.')
        # Contrato provisional de estados: coordinar con Centeno y Cruz.
        if adaptation.estado not in {'lista', 'aprobada', 'completada'}:
            raise ValueError('La adaptación todavía no está lista para exportar.')
        cv = self.repo.get(m.CV, adaptation.cv_id)
        if cv is None:
            raise LookupError('Recurso no encontrado.')
        orden: list[str] = []
        if plantilla_id is not None:
            template = self.repo.get_template(plantilla_id)
            if template is None:
                raise LookupError('Plantilla no encontrada o no compatible con ATS.')
            plantilla = template.clave_exportador
            orden = list(template.orden_secciones or [])
        opciones = adaptation.opciones or {}
        idioma_guardado = opciones.get('idioma', 'es')
        longitud_guardada = opciones.get('longitud', 'original')
        if (idioma or idioma_guardado) != idioma_guardado or (longitud or longitud_guardada) != longitud_guardada:
            raise ValueError('Idioma o longitud requieren una adaptación verificada previamente.')
        version = sincronizar_version(self.repo, adaptation, plantilla_clave=plantilla, plantilla_id=plantilla_id)
        if version is None:
            raise ValueError('Todavía hay cambios sin decidir (RN08).')
        # La versión guardada permanece enmascarada; solo el archivo restaura datos.
        texto = reordenar_secciones(version.contenido, orden)
        return self.exporter.export(restaurar(texto), formato, plantilla=plantilla, idioma=idioma_guardado)
