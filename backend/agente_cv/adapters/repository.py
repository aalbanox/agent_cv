from sqlalchemy import select
from sqlalchemy.orm import Session
from agente_cv.db import models as m

OWNED = {m.CV, m.Oferta, m.Adaptacion, m.Ejecucion, m.PreviaBiblioteca}
CHILDREN = {m.Requisito, m.Brecha, m.Cambio, m.Pregunta, m.VersionCV, m.CartaPresentacion, m.Entrevista, m.RegistroEjecucion}

class SQLRepository:
    def __init__(self, session: Session, usuario_id: str):
        if not usuario_id:
            raise ValueError('Se requiere un usuario autenticado.')
        self.session = session
        self.usuario_id = usuario_id

    def _query(self, model):
        if model in OWNED:
            return select(model).where(model.usuario_id == self.usuario_id)
        if model in CHILDREN:
            return select(model).join(m.Adaptacion, model.adaptacion_id == m.Adaptacion.id).where(m.Adaptacion.usuario_id == self.usuario_id)
        raise ValueError('Entidad no disponible en el repositorio de postulante.')

    def get(self, model, entity_id):
        return self.session.scalar(self._query(model).where(model.id == entity_id))

    def list(self, model, *, adaptacion_id=None):
        q = self._query(model)
        if adaptacion_id is not None:
            if model not in CHILDREN:
                raise ValueError('Filtro solo disponible para entidades de una adaptación.')
            q = q.where(model.adaptacion_id == adaptacion_id)
        return list(self.session.scalars(q))

    def add(self, entity):
        model = type(entity)
        if model in OWNED:
            if entity.usuario_id not in (None, self.usuario_id):
                raise LookupError('Recurso no encontrado.')
            entity.usuario_id = self.usuario_id
            if model is m.Adaptacion and (not self.get(m.CV, entity.cv_id) or not self.get(m.Oferta, entity.oferta_id)):
                raise LookupError('Recurso no encontrado.')
        elif model in CHILDREN:
            parent = self.get(m.Adaptacion, entity.adaptacion_id)
            if parent is None:
                raise LookupError('Recurso no encontrado.')
            if model is m.RegistroEjecucion:
                entity.trace_id = parent.trace_id
                # Metadatos estructurados, no prompts, CV ni salida libre.
                for payload in (entity.entrada_resumida or {}, entity.salida or {}):
                    if not isinstance(payload, dict) or any(k not in {'cantidad','tokens','intento','puntaje','nivel'} or type(v) not in (int, float, bool) for k,v in payload.items()):
                        raise ValueError('Registro: solo métricas numéricas permitidas.')
        else:
            raise ValueError('Entidad no disponible en el repositorio de postulante.')
        self.session.add(entity)
        self.session.flush()
        return entity

    def delete(self, model, entity_id):
        entity = self.get(model, entity_id)
        if entity is None:
            return False
        self.session.delete(entity)
        self.session.flush()
        return True

    def delete_account(self):
        account = self.session.get(m.Usuario, self.usuario_id)
        if account is None:
            return False
        self.session.delete(account)
        self.session.flush()
        return True

    def get_template(self, plantilla_id):
        return self.session.scalar(select(m.Plantilla).where(m.Plantilla.id == plantilla_id, m.Plantilla.compatible_ats.is_(True)))

    def list_templates(self, carrera=None):
        q = select(m.Plantilla).where(m.Plantilla.compatible_ats.is_(True))
        if carrera is not None:
            q = q.where(m.Plantilla.carrera == carrera)
        return list(self.session.scalars(q.order_by(m.Plantilla.nombre)))

    def list_examples(self, carrera):
        return list(self.session.scalars(select(m.EjemploBiblioteca).where(m.EjemploBiblioteca.carrera == carrera)))
