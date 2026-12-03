"""Persistir el resultado estructurado y metadatos de cambios."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "adaptaciones",
        sa.Column("resultado_json", sa.JSON(), nullable=True),
    )
    op.add_column(
        "cambios",
        sa.Column("motivo", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "cambios",
        sa.Column(
            "razon_verificacion",
            sa.Text(),
            nullable=False,
            server_default="",
        ),
    )
    with op.batch_alter_table("requisitos") as batch_op:
        batch_op.alter_column(
            "cumple",
            existing_type=sa.Boolean(),
            nullable=True,
        )
        batch_op.add_column(
            sa.Column(
                "dimension",
                sa.String(length=30),
                nullable=False,
                server_default="requisito",
            )
        )
        batch_op.add_column(sa.Column("puntaje", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("evidencia_cv", sa.Text(), nullable=True))
        batch_op.create_check_constraint(
            "ck_requisito_puntaje",
            "puntaje BETWEEN 0 AND 100",
        )
    op.add_column(
        "brechas",
        sa.Column(
            "prioridad",
            sa.String(length=10),
            nullable=False,
            server_default="media",
        ),
    )


def downgrade() -> None:
    bind = op.get_bind()
    indeterminate = bind.execute(
        sa.text("SELECT COUNT(*) FROM requisitos WHERE cumple IS NULL")
    ).scalar_one()
    if indeterminate:
        raise RuntimeError(
            "No se puede revertir 0005 mientras existan requisitos indeterminados."
        )
    op.drop_column("brechas", "prioridad")
    with op.batch_alter_table("requisitos") as batch_op:
        batch_op.drop_constraint("ck_requisito_puntaje", type_="check")
        batch_op.drop_column("evidencia_cv")
        batch_op.drop_column("puntaje")
        batch_op.drop_column("dimension")
        batch_op.alter_column(
            "cumple",
            existing_type=sa.Boolean(),
            nullable=False,
        )
    op.drop_column("cambios", "razon_verificacion")
    op.drop_column("cambios", "motivo")
    op.drop_column("adaptaciones", "resultado_json")
