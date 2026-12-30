"""turmas dos cursos

Cria a tabela de turmas e uma turma para cada nome de turma que já estava escrito nos alunos
(os alunos continuam com o mesmo texto em Aluno.turma, agora ligado a uma turma de verdade).

Revision ID: 9b3f2c1d7a55
Revises: 47e0ba15bb10
Create Date: 2026-12-30 20:30:00

"""
from datetime import datetime

from alembic import op
import sqlalchemy as sa


revision = '9b3f2c1d7a55'
down_revision = '47e0ba15bb10'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('turmas',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=60), nullable=False),
    sa.Column('curso', sa.String(length=80), nullable=True),
    sa.Column('professor_id', sa.Integer(), nullable=True),
    sa.Column('dia_semana', sa.String(length=20), nullable=True),
    sa.Column('hora_inicio', sa.Time(), nullable=True),
    sa.Column('hora_fim', sa.Time(), nullable=True),
    sa.Column('vagas', sa.Integer(), nullable=True),
    sa.Column('mensalidade', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.Column('ativa', sa.Boolean(), nullable=False),
    sa.Column('atelie_id', sa.Integer(), nullable=False),
    sa.Column('criado_em', sa.DateTime(), nullable=False),
    sa.Column('atualizado_em', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['atelie_id'], ['atelies.id'], ),
    sa.ForeignKeyConstraint(['professor_id'], ['professores.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('atelie_id', 'nome', name='uq_turma_atelie_nome')
    )
    with op.batch_alter_table('turmas', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_turmas_atelie_id'), ['atelie_id'], unique=False)

    # uma turma para cada nome que já existia nos alunos
    conexao = op.get_bind()
    linhas = conexao.execute(sa.text(
        "SELECT DISTINCT atelie_id, turma FROM alunos WHERE turma IS NOT NULL AND TRIM(turma) <> ''"
    )).fetchall()
    turmas = sa.table('turmas', sa.column('nome'), sa.column('atelie_id'), sa.column('ativa'),
                      sa.column('criado_em'), sa.column('atualizado_em'))
    agora = datetime.utcnow()
    if linhas:
        op.bulk_insert(turmas, [{"nome": t[:60], "atelie_id": a, "ativa": True, "criado_em": agora,
                                 "atualizado_em": agora} for a, t in linhas])


def downgrade():
    with op.batch_alter_table('turmas', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_turmas_atelie_id'))
    op.drop_table('turmas')
