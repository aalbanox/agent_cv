"""Trazas y cuota diaria, catálogo, previas de biblioteca, plantillas y versiones."""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ejecuciones",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("usuario_id", sa.String(36), sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("trace_id", sa.String(64), nullable=False, unique=True),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("codigo_error", sa.String(40)),
        sa.Column("adaptacion_id", sa.String(36), sa.ForeignKey("adaptaciones.id", ondelete="SET NULL")),
        sa.Column("duracion_ms", sa.Integer()),
        sa.Column("llamadas", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("tipo IN ('adaptacion','carta','entrevista')", name="ck_ejecucion_tipo"),
        sa.CheckConstraint("estado IN ('en_curso','completada','fallida')", name="ck_ejecucion_estado"),
    )
    op.create_index("ix_ejecuciones_usuario_id", "ejecuciones", ["usuario_id"])
    op.create_index("ix_ejecuciones_adaptacion_id", "ejecuciones", ["adaptacion_id"])
    op.create_index("ix_ejecuciones_cuota", "ejecuciones", ["usuario_id", "tipo", "fecha"])
    with op.batch_alter_table("registros_ejecucion") as batch:
        batch.alter_column("adaptacion_id", existing_type=sa.String(36), nullable=True)
        batch.add_column(sa.Column("ejecucion_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("modelo", sa.String(100), nullable=True))
        batch.create_foreign_key(
            "fk_registro_ejecucion", "ejecuciones", ["ejecucion_id"], ["id"], ondelete="CASCADE"
        )
        batch.create_index("ix_registros_ejecucion_ejecucion_id", ["ejecucion_id"])
    op.add_column("plantillas", sa.Column("nivel", sa.String(30), nullable=False, server_default="sin_especificar"))
    op.add_column("plantillas", sa.Column("orden_secciones", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("versiones_cv", sa.Column("plantilla_clave", sa.String(30), nullable=False, server_default="clasica"))
    op.add_column("versiones_cv", sa.Column("requisitos_json", sa.JSON(), nullable=True))
    op.create_table(
        "carreras",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("nombre", sa.String(255), nullable=False, unique=True),
        sa.Column("palabras_clave", sa.JSON(), nullable=False),
        sa.Column("competencias", sa.JSON(), nullable=False),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "previas_biblioteca",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("usuario_id", sa.String(36), sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("carrera", sa.String(255), nullable=False),
        sa.Column("texto_anonimizado", sa.Text(), nullable=False),
        sa.Column("vence", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_previas_biblioteca_usuario_id", "previas_biblioteca", ["usuario_id"])


def downgrade() -> None:
    bind = op.get_bind()
    sin_adaptacion = bind.execute(
        sa.text("SELECT COUNT(*) FROM registros_ejecucion WHERE adaptacion_id IS NULL")
    ).scalar_one()
    if sin_adaptacion:
        # Son metadatos de ejecuciones fallidas que el esquema anterior no admite.
        bind.execute(sa.text("DELETE FROM registros_ejecucion WHERE adaptacion_id IS NULL"))
    op.drop_table("previas_biblioteca")
    op.drop_table("carreras")
    with op.batch_alter_table("versiones_cv") as batch:
        batch.drop_column("requisitos_json")
        batch.drop_column("plantilla_clave")
    with op.batch_alter_table("plantillas") as batch:
        batch.drop_column("orden_secciones")
        batch.drop_column("nivel")
    with op.batch_alter_table("registros_ejecucion") as batch:
        batch.drop_index("ix_registros_ejecucion_ejecucion_id")
        batch.drop_constraint("fk_registro_ejecucion", type_="foreignkey")
        batch.drop_column("modelo")
        batch.drop_column("ejecucion_id")
        batch.alter_column("adaptacion_id", existing_type=sa.String(36), nullable=False)
    op.drop_table("ejecuciones")
