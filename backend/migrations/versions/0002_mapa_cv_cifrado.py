"""T08: mapa reversible cifrado del CV; conserva los registros anteriores."""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('cvs', sa.Column('mapa_enmascarado_cifrado', sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column('cvs', 'mapa_enmascarado_cifrado')
