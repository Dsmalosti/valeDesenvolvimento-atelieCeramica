"""orçamentos, fornecedores e precificação de peças

Só cria tabelas novas: nada do que já existe é alterado.

Revision ID: 47e0ba15bb10
Revises: 5d1e8c4a9b27
Create Date: 2026-12-05 16:24:06.637564

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '47e0ba15bb10'
down_revision = '5d1e8c4a9b27'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('fornecedores',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('categoria', sa.String(length=40), nullable=True),
    sa.Column('contato', sa.String(length=120), nullable=True),
    sa.Column('telefone', sa.String(length=30), nullable=True),
    sa.Column('email', sa.String(length=120), nullable=True),
    sa.Column('documento', sa.String(length=20), nullable=True),
    sa.Column('site', sa.String(length=150), nullable=True),
    sa.Column('endereco', sa.String(length=255), nullable=True),
    sa.Column('prazo_entrega', sa.String(length=60), nullable=True),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('atelie_id', sa.Integer(), nullable=False),
    sa.Column('criado_em', sa.DateTime(), nullable=False),
    sa.Column('atualizado_em', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['atelie_id'], ['atelies.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('fornecedores', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_fornecedores_atelie_id'), ['atelie_id'], unique=False)

    op.create_table('precificacoes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('produto_id', sa.Integer(), nullable=True),
    sa.Column('peso_kg', sa.Numeric(precision=8, scale=3), nullable=True),
    sa.Column('custo_queima_kg', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('queimas', sa.Integer(), nullable=True),
    sa.Column('horas', sa.Numeric(precision=6, scale=2), nullable=True),
    sa.Column('valor_hora', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('outros_custos', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('custo_fixo', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('perda_pct', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('margem_pct', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('taxa_pct', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('preco_final', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.Column('atelie_id', sa.Integer(), nullable=False),
    sa.Column('criado_em', sa.DateTime(), nullable=False),
    sa.Column('atualizado_em', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['atelie_id'], ['atelies.id'], ),
    sa.ForeignKeyConstraint(['produto_id'], ['produtos.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('precificacoes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_precificacoes_atelie_id'), ['atelie_id'], unique=False)

    op.create_table('itens_precificacao',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('precificacao_id', sa.Integer(), nullable=False),
    sa.Column('material_id', sa.Integer(), nullable=True),
    sa.Column('descricao', sa.String(length=120), nullable=False),
    sa.Column('unidade', sa.String(length=10), nullable=True),
    sa.Column('quantidade', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('custo_unitario', sa.Numeric(precision=10, scale=4), nullable=False),
    sa.Column('atelie_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['atelie_id'], ['atelies.id'], ),
    sa.ForeignKeyConstraint(['material_id'], ['materiais.id'], ),
    sa.ForeignKeyConstraint(['precificacao_id'], ['precificacoes.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('itens_precificacao', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_itens_precificacao_atelie_id'), ['atelie_id'], unique=False)

    op.create_table('orcamentos',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('cliente_id', sa.Integer(), nullable=True),
    sa.Column('nome_cliente', sa.String(length=120), nullable=True),
    sa.Column('contato', sa.String(length=120), nullable=True),
    sa.Column('data', sa.Date(), nullable=False),
    sa.Column('validade', sa.Date(), nullable=True),
    sa.Column('prazo_entrega', sa.String(length=80), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('desconto', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('condicoes', sa.Text(), nullable=True),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.Column('venda_id', sa.Integer(), nullable=True),
    sa.Column('atelie_id', sa.Integer(), nullable=False),
    sa.Column('criado_em', sa.DateTime(), nullable=False),
    sa.Column('atualizado_em', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['atelie_id'], ['atelies.id'], ),
    sa.ForeignKeyConstraint(['cliente_id'], ['clientes.id'], ),
    sa.ForeignKeyConstraint(['venda_id'], ['vendas.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('orcamentos', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_orcamentos_atelie_id'), ['atelie_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_orcamentos_status'), ['status'], unique=False)

    op.create_table('itens_orcamento',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('orcamento_id', sa.Integer(), nullable=False),
    sa.Column('produto_id', sa.Integer(), nullable=True),
    sa.Column('descricao', sa.String(length=200), nullable=False),
    sa.Column('quantidade', sa.Integer(), nullable=False),
    sa.Column('preco_unitario', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('atelie_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['atelie_id'], ['atelies.id'], ),
    sa.ForeignKeyConstraint(['orcamento_id'], ['orcamentos.id'], ),
    sa.ForeignKeyConstraint(['produto_id'], ['produtos.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('itens_orcamento', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_itens_orcamento_atelie_id'), ['atelie_id'], unique=False)



def downgrade():
    with op.batch_alter_table('itens_orcamento', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_itens_orcamento_atelie_id'))

    op.drop_table('itens_orcamento')
    with op.batch_alter_table('orcamentos', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_orcamentos_status'))
        batch_op.drop_index(batch_op.f('ix_orcamentos_atelie_id'))

    op.drop_table('orcamentos')
    with op.batch_alter_table('itens_precificacao', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_itens_precificacao_atelie_id'))

    op.drop_table('itens_precificacao')
    with op.batch_alter_table('precificacoes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_precificacoes_atelie_id'))

    op.drop_table('precificacoes')
    with op.batch_alter_table('fornecedores', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_fornecedores_atelie_id'))

    op.drop_table('fornecedores')
