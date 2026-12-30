"""vários ateliês no mesmo sistema (multi-tenant)

Cria a tabela de ateliês e a coluna atelie_id em todas as tabelas de dados.
Se o banco já tem dados, eles vão para um primeiro ateliê ("Meu ateliê"), e os usuários existentes
passam a ser desse ateliê (o nome pode ser trocado depois em Ateliês).

Revision ID: 5d1e8c4a9b27
Revises: 7c3e9a51b2d4
Create Date: 2026-12-05 14:00:00.000000

"""
from datetime import datetime

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '5d1e8c4a9b27'
down_revision = '7c3e9a51b2d4'
branch_labels = None
depends_on = None

TABELAS = [
    "alunos", "assistente_mensagens", "assistente_pendencias", "clientes", "consumos", "despesas",
    "esmalte_ingredientes", "esmaltes", "fornadas", "fornos", "itens_venda", "materiais", "mensalidades",
    "presencas", "produtos", "professores", "queimas_terceiros", "vendas",
]


def upgrade():
    atelies = op.create_table('atelies',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('responsavel', sa.String(length=120), nullable=True),
    sa.Column('telefone', sa.String(length=30), nullable=True),
    sa.Column('email', sa.String(length=120), nullable=True),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.Column('criado_em', sa.DateTime(), nullable=False),
    sa.Column('atualizado_em', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )

    conexao = op.get_bind()
    tem_dados = any(
        conexao.execute(sa.text(f"SELECT 1 FROM {tabela} LIMIT 1")).first() is not None
        for tabela in TABELAS + ["usuarios"]
    )
    atelie_id = None
    if tem_dados:
        agora = datetime.utcnow()
        resultado = conexao.execute(atelies.insert().values(
            nome="Meu ateliê", ativo=True, criado_em=agora, atualizado_em=agora,
            observacoes="Criado na atualização para vários ateliês, com os dados que já existiam.",
        ))
        atelie_id = resultado.inserted_primary_key[0]

    for tabela in TABELAS:
        with op.batch_alter_table(tabela, schema=None) as batch_op:
            batch_op.add_column(sa.Column('atelie_id', sa.Integer(), nullable=True))
        if atelie_id is not None:
            conexao.execute(sa.text(f"UPDATE {tabela} SET atelie_id = :id"), {"id": atelie_id})
        with op.batch_alter_table(tabela, schema=None) as batch_op:
            batch_op.alter_column('atelie_id', existing_type=sa.Integer(), nullable=False)
            batch_op.create_index(batch_op.f(f'ix_{tabela}_atelie_id'), ['atelie_id'], unique=False)
            batch_op.create_foreign_key(f'fk_{tabela}_atelie_id', 'atelies', ['atelie_id'], ['id'])

    with op.batch_alter_table('usuarios', schema=None) as batch_op:
        batch_op.add_column(sa.Column('atelie_id', sa.Integer(), nullable=True))
    if atelie_id is not None:
        conexao.execute(
            sa.text("UPDATE usuarios SET atelie_id = :id WHERE perfil <> 'superadmin'"), {"id": atelie_id}
        )
    with op.batch_alter_table('usuarios', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_usuarios_atelie_id'), ['atelie_id'], unique=False)
        batch_op.create_foreign_key('fk_usuarios_atelie_id', 'atelies', ['atelie_id'], ['id'])


def downgrade():
    with op.batch_alter_table('usuarios', schema=None) as batch_op:
        batch_op.drop_constraint('fk_usuarios_atelie_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_usuarios_atelie_id'))
        batch_op.drop_column('atelie_id')

    for tabela in reversed(TABELAS):
        with op.batch_alter_table(tabela, schema=None) as batch_op:
            batch_op.drop_constraint(f'fk_{tabela}_atelie_id', type_='foreignkey')
            batch_op.drop_index(batch_op.f(f'ix_{tabela}_atelie_id'))
            batch_op.drop_column('atelie_id')

    op.drop_table('atelies')
