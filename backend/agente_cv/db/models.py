"""Las 15 entidades de la tabla 9 y tres de apoyo. IDs UUID en texto para portabilidad."""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import (String, Text, Integer, Boolean, DateTime, ForeignKey, ForeignKeyConstraint,
                        UniqueConstraint, CheckConstraint, LargeBinary, JSON, Index, false, true)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

def now():
    return datetime.now(timezone.utc)

class IdMixin:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))

class FechaMixin:
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class Usuario(IdMixin, Base):
    __tablename__ = 'usuarios'
    nombre: Mapped[str] = mapped_column(String(255), default='', server_default='')
    correo: Mapped[str] = mapped_column(String(320), unique=True)
    hash_contrasena: Mapped[str] = mapped_column(String(512))
    rol: Mapped[str] = mapped_column(String(20), default='postulante')
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    codigo_invitacion: Mapped[str | None] = mapped_column(ForeignKey('codigos_invitacion.codigo', ondelete='SET NULL'))
    __table_args__ = (CheckConstraint("rol IN ('postulante','administrador')", name='ck_usuario_rol'),)

class CodigoInvitacion(Base):
    __tablename__ = 'codigos_invitacion'
    codigo: Mapped[str] = mapped_column(String(128), primary_key=True)
    usos_maximos: Mapped[int]
    usos_hechos: Mapped[int] = mapped_column(default=0)
    vencimiento: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revocada: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    __table_args__ = (CheckConstraint('usos_maximos > 0 AND usos_hechos >= 0 AND usos_hechos <= usos_maximos', name='ck_codigo_usos'),)

class OwnerMixin:
    usuario_id: Mapped[str] = mapped_column(ForeignKey('usuarios.id', ondelete='CASCADE'), index=True)

class CV(IdMixin, OwnerMixin, FechaMixin, Base):
    __tablename__ = 'cvs'
    nombre_archivo: Mapped[str] = mapped_column(String(255))
    archivo: Mapped[bytes] = mapped_column(LargeBinary)
    texto_enmascarado: Mapped[str] = mapped_column(Text)
    mapa_enmascarado_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    secciones_detectadas: Mapped[list] = mapped_column(JSON, default=list)
    __table_args__ = (UniqueConstraint('id','usuario_id', name='uq_cv_propietario'),)

class Oferta(IdMixin, OwnerMixin, FechaMixin, Base):
    __tablename__ = 'ofertas'
    origen: Mapped[str] = mapped_column(String(10))
    texto: Mapped[str] = mapped_column(Text)
    enlace: Mapped[str | None] = mapped_column(Text)
    puesto: Mapped[str] = mapped_column(String(255), default='')
    empresa: Mapped[str] = mapped_column(String(255), default='')
    __table_args__ = (UniqueConstraint('id','usuario_id', name='uq_oferta_propietario'), CheckConstraint("origen IN ('texto','enlace')", name='ck_oferta_origen'))

class Adaptacion(IdMixin, OwnerMixin, FechaMixin, Base):
    __tablename__ = 'adaptaciones'
    cv_id: Mapped[str] = mapped_column(String(36))
    oferta_id: Mapped[str] = mapped_column(String(36))
    estado: Mapped[str] = mapped_column(String(30), default='pendiente')
    puntaje_inicial: Mapped[int | None]
    puntaje_final: Mapped[int | None]
    trace_id: Mapped[str] = mapped_column(String(64), unique=True, default=lambda: str(uuid4()))
    opciones: Mapped[dict] = mapped_column(JSON, default=dict)
    resultado_json: Mapped[dict | None] = mapped_column(JSON)
    __table_args__ = (
        ForeignKeyConstraint(['cv_id','usuario_id'], ['cvs.id','cvs.usuario_id'], ondelete='CASCADE', name='fk_adaptacion_cv_owner'),
        ForeignKeyConstraint(['oferta_id','usuario_id'], ['ofertas.id','ofertas.usuario_id'], ondelete='CASCADE', name='fk_adaptacion_oferta_owner'),
        CheckConstraint('puntaje_inicial BETWEEN 0 AND 100', name='ck_adaptacion_inicial'),
        CheckConstraint('puntaje_final BETWEEN 0 AND 100', name='ck_adaptacion_final'),
        Index('ix_adaptaciones_cv_owner', 'cv_id','usuario_id'), Index('ix_adaptaciones_oferta_owner', 'oferta_id','usuario_id'),
    )

class AdaptacionMixin:
    adaptacion_id: Mapped[str] = mapped_column(ForeignKey('adaptaciones.id', ondelete='CASCADE'), index=True)

class Requisito(IdMixin, AdaptacionMixin, Base):
    __tablename__ = 'requisitos'
    tipo: Mapped[str] = mapped_column(String(20))
    termino: Mapped[str] = mapped_column(Text)
    cumple: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    dimension: Mapped[str] = mapped_column(String(30), default='requisito', server_default='requisito')
    puntaje: Mapped[int | None] = mapped_column(Integer)
    evidencia_cv: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (
        CheckConstraint("tipo IN ('obligatorio','deseable')", name='ck_requisito_tipo'),
        CheckConstraint('puntaje BETWEEN 0 AND 100', name='ck_requisito_puntaje'),
    )

class Brecha(IdMixin, AdaptacionMixin, Base):
    __tablename__ = 'brechas'
    requisito_faltante: Mapped[str] = mapped_column(Text)
    seccion_sugerida: Mapped[str] = mapped_column(String(255))
    prioridad: Mapped[str] = mapped_column(String(10), default='media', server_default='media')

class Cambio(IdMixin, AdaptacionMixin, Base):
    __tablename__ = 'cambios'
    seccion: Mapped[str] = mapped_column(String(255))
    texto_original: Mapped[str] = mapped_column(Text)
    texto_propuesto: Mapped[str] = mapped_column(Text)
    fuente: Mapped[str] = mapped_column(Text)
    motivo: Mapped[str] = mapped_column(Text, default='', server_default='')
    nivel_fidelidad: Mapped[int]
    reintentos: Mapped[int] = mapped_column(default=0)
    estado: Mapped[str] = mapped_column(String(20), default='propuesto')
    razon_verificacion: Mapped[str] = mapped_column(Text, default='', server_default='')
    __table_args__ = (
        CheckConstraint('nivel_fidelidad BETWEEN 0 AND 3', name='ck_cambio_fidelidad'),
        CheckConstraint('reintentos BETWEEN 0 AND 2', name='ck_cambio_reintentos'),
        CheckConstraint("estado IN ('propuesto','aprobado','rechazado','bloqueado')", name='ck_cambio_estado'),
        CheckConstraint("estado != 'aprobado' OR nivel_fidelidad <= 1", name='ck_cambio_aprobado'),
    )

class Pregunta(IdMixin, AdaptacionMixin, Base):
    __tablename__ = 'preguntas'
    texto: Mapped[str] = mapped_column(Text)
    respuesta: Mapped[str | None] = mapped_column(Text)

class Plantilla(IdMixin, Base):
    __tablename__ = 'plantillas'
    nombre: Mapped[str] = mapped_column(String(255))
    carrera: Mapped[str] = mapped_column(String(255))
    compatible_ats: Mapped[bool] = mapped_column(Boolean, default=True)
    clave_exportador: Mapped[str] = mapped_column(String(30), default='clasica')
    nivel: Mapped[str] = mapped_column(String(30), default='sin_especificar', server_default='sin_especificar')
    orden_secciones: Mapped[list] = mapped_column(JSON, default=list, server_default='[]')

class VersionCV(IdMixin, AdaptacionMixin, FechaMixin, Base):
    __tablename__ = 'versiones_cv'
    numero: Mapped[int]
    contenido: Mapped[str] = mapped_column(Text)
    plantilla_id: Mapped[str | None] = mapped_column(ForeignKey('plantillas.id', ondelete='SET NULL'))
    idioma: Mapped[str] = mapped_column(String(12), default='es')
    longitud: Mapped[str] = mapped_column(String(30), default='original')
    puntaje: Mapped[int | None]
    plantilla_clave: Mapped[str] = mapped_column(String(30), default='clasica', server_default='clasica')
    requisitos_json: Mapped[list | None] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint('adaptacion_id','numero', name='uq_version_numero'), CheckConstraint('numero > 0', name='ck_version_numero'), CheckConstraint('puntaje BETWEEN 0 AND 100', name='ck_version_puntaje'))

class EjemploBiblioteca(IdMixin, Base):
    __tablename__ = 'ejemplos_biblioteca'
    carrera: Mapped[str] = mapped_column(String(255))
    texto_anonimizado: Mapped[str] = mapped_column(Text)
    fecha_aprobacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class CartaPresentacion(IdMixin, Base):
    __tablename__ = 'cartas_presentacion'
    adaptacion_id: Mapped[str] = mapped_column(ForeignKey('adaptaciones.id', ondelete='CASCADE'), unique=True)
    texto: Mapped[str] = mapped_column(Text)
    idioma: Mapped[str] = mapped_column(String(12), default='es')

class Entrevista(IdMixin, AdaptacionMixin, Base):
    __tablename__ = 'entrevistas'
    preguntas: Mapped[list] = mapped_column(JSON, default=list)
    respuestas: Mapped[list] = mapped_column(JSON, default=list)
    retroalimentacion: Mapped[dict] = mapped_column(JSON, default=dict)

class RegistroEjecucion(IdMixin, FechaMixin, Base):
    __tablename__ = 'registros_ejecucion'
    # Una ejecución fallida no llega a crear adaptación, pero sí deja traza.
    adaptacion_id: Mapped[str | None] = mapped_column(ForeignKey('adaptaciones.id', ondelete='CASCADE'), index=True)
    ejecucion_id: Mapped[str | None] = mapped_column(ForeignKey('ejecuciones.id', ondelete='CASCADE'), index=True)
    modelo: Mapped[str | None] = mapped_column(String(100))
    trace_id: Mapped[str] = mapped_column(String(64), index=True)
    agente: Mapped[str] = mapped_column(String(100))
    entrada_resumida: Mapped[dict] = mapped_column(JSON, default=dict)
    salida: Mapped[dict] = mapped_column(JSON, default=dict)
    duracion_ms: Mapped[int]
    proveedor: Mapped[str | None] = mapped_column(String(100))
    estado: Mapped[str] = mapped_column(String(30))
    __table_args__ = (CheckConstraint('duracion_ms >= 0', name='ck_registro_duracion'),)

class Ejecucion(IdMixin, OwnerMixin, FechaMixin, Base):
    """Una ejecución con LLM: traza (RN16) y contador diario (RN11).

    Sobrevive al borrado de un CV para que borrar no reinicie el límite; se
    elimina con la cuenta.
    """
    __tablename__ = 'ejecuciones'
    trace_id: Mapped[str] = mapped_column(String(64), unique=True, default=lambda: str(uuid4()))
    tipo: Mapped[str] = mapped_column(String(20))
    estado: Mapped[str] = mapped_column(String(20), default='en_curso')
    codigo_error: Mapped[str | None] = mapped_column(String(40))
    adaptacion_id: Mapped[str | None] = mapped_column(ForeignKey('adaptaciones.id', ondelete='SET NULL'), index=True)
    duracion_ms: Mapped[int | None]
    llamadas: Mapped[int] = mapped_column(default=0, server_default='0')
    __table_args__ = (
        CheckConstraint("tipo IN ('adaptacion','carta','entrevista')", name='ck_ejecucion_tipo'),
        CheckConstraint("estado IN ('en_curso','completada','fallida')", name='ck_ejecucion_estado'),
        Index('ix_ejecuciones_cuota', 'usuario_id', 'tipo', 'fecha'),
    )

class Carrera(IdMixin, Base):
    __tablename__ = 'carreras'
    nombre: Mapped[str] = mapped_column(String(255), unique=True)
    palabras_clave: Mapped[list] = mapped_column(JSON, default=list)
    competencias: Mapped[list] = mapped_column(JSON, default=list)
    activa: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())

class PreviaBiblioteca(IdMixin, OwnerMixin, FechaMixin, Base):
    """Vista previa ya anonimizada, pendiente de la aprobación de la persona."""
    __tablename__ = 'previas_biblioteca'
    carrera: Mapped[str] = mapped_column(String(255))
    texto_anonimizado: Mapped[str] = mapped_column(Text)
    vence: Mapped[datetime] = mapped_column(DateTime(timezone=True))
