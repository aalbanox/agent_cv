"""T08: cifrar archivos CV existentes y añadir el mapa reversible cifrado."""
import os

from alembic import op
from cryptography.fernet import Fernet
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def _cipher_for_existing_files(rows):
    if not rows:
        return None
    key = os.getenv('CV_MASK_KEY')
    if not key:
        raise RuntimeError(
            'CV_MASK_KEY es necesaria para cifrar los archivos CV existentes.'
        )
    return Fernet(key.encode('ascii'))


def _cv_table():
    return sa.table(
        'cvs',
        sa.column('id', sa.String(36)),
        sa.column('archivo', sa.LargeBinary()),
    )


def upgrade():
    if op.get_context().as_sql:
        raise RuntimeError(
            'La migración 0002 cifra datos y requiere ejecutarse contra la base de datos.'
        )

    bind = op.get_bind()
    cvs = _cv_table()
    result = bind.execute(sa.select(cvs.c.id, cvs.c.archivo))
    rows = result.fetchall()
    cipher = _cipher_for_existing_files(rows)
    if cipher is not None:
        for cv_id, archivo in rows:
            bind.execute(
                sa.update(cvs)
                .where(cvs.c.id == cv_id)
                .values(archivo=cipher.encrypt(bytes(archivo)))
            )

    op.add_column('cvs', sa.Column('mapa_enmascarado_cifrado', sa.LargeBinary(), nullable=True))


def downgrade():
    if op.get_context().as_sql:
        raise RuntimeError(
            'La migración 0002 cifra datos y requiere ejecutarse contra la base de datos.'
        )

    bind = op.get_bind()
    cvs = _cv_table()
    if bind.execute(sa.select(sa.func.count()).select_from(cvs)).scalar_one():
        raise RuntimeError(
            'No se puede revertir 0002 mientras existan CV cifrados; '
            'la reversión expondría sus archivos en texto plano.'
        )
    op.drop_column('cvs', 'mapa_enmascarado_cifrado')
