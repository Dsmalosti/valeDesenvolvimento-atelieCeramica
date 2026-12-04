"""assistente (conversas pelo site/WhatsApp) e WhatsApp do usuário

Revision ID: 7c3e9a51b2d4
Revises: 2237c7665666
Create Date: 2026-12-02 22:40:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '7c3e9a51b2d4'
down_revision = '2237c7665666'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('assistente_mensagens',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('canal', sa.String(length=20), nullable=False),
    sa.Column('autor', sa.String(length=10), nullable=False),
    sa.Column('texto', sa.Text(), nullable=False),
    sa.Column('externo_id', sa.String(length=120), nullable=True),
    sa.Column('criado_em', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('externo_id')
    )
    with op.batch_alter_table('assistente_mensagens', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_assistente_mensagens_criado_em'), ['criado_em'], unique=False)
        batch_op.create_index(batch_op.f('ix_assistente_mensagens_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('assistente_pendencias',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('tipo', sa.String(length=20), nullable=False),
    sa.Column('dados_json', sa.Text(), nullable=False),
    sa.Column('criado_em', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('usuario_id')
    )

    with op.batch_alter_table('usuarios', schema=None) as batch_op:
        batch_op.add_column(sa.Column('whatsapp', sa.String(length=20), nullable=True))
        batch_op.create_index(batch_op.f('ix_usuarios_whatsapp'), ['whatsapp'], unique=True)


def downgrade():
    with op.batch_alter_table('usuarios', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_usuarios_whatsapp'))
        batch_op.drop_column('whatsapp')

    op.drop_table('assistente_pendencias')

    with op.batch_alter_table('assistente_mensagens', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_assistente_mensagens_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_assistente_mensagens_criado_em'))

    op.drop_table('assistente_mensagens')
