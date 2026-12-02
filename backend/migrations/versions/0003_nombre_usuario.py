"""Añadir nombre de usuario para registro y perfil T05."""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'usuarios',
        sa.Column('nombre', sa.String(length=255), nullable=False, server_default=''),
    )


def downgrade():
    op.drop_column('usuarios', 'nombre')
