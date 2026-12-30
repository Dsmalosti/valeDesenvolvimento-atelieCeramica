from ..extensions import db
from .base import AtelieMixin, TimestampMixin


class Professor(AtelieMixin, TimestampMixin, db.Model):
    __tablename__ = "professores"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    telefone = db.Column(db.String(30))
    especialidade = db.Column(db.String(120))  # torno, modelagem, esmaltação...
    valor_hora = db.Column(db.Numeric(10, 2))
    ativo = db.Column(db.Boolean, default=True, nullable=False)

    alunos = db.relationship("Aluno", back_populates="professor", lazy="dynamic")

    def __repr__(self):
        return f"<Professor {self.nome}>"


class Aluno(AtelieMixin, TimestampMixin, db.Model):
    __tablename__ = "alunos"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    telefone = db.Column(db.String(30))
    data_nascimento = db.Column(db.Date)
    professor_id = db.Column(db.Integer, db.ForeignKey("professores.id"))
    turma = db.Column(db.String(60))  # ex.: "Terça 19h"
    mensalidade = db.Column(db.Numeric(10, 2), default=0)
    dia_vencimento = db.Column(db.Integer)  # 1 a 31
    data_matricula = db.Column(db.Date)
    observacoes = db.Column(db.Text)
    ativo = db.Column(db.Boolean, default=True, nullable=False)

    professor = db.relationship("Professor", back_populates="alunos")
    mensalidades = db.relationship(
        "Mensalidade", back_populates="aluno", lazy="dynamic", order_by="Mensalidade.competencia.desc()"
    )
    presencas = db.relationship("Presenca", back_populates="aluno", lazy="dynamic", order_by="Presenca.data.desc()")
    consumos = db.relationship("Consumo", back_populates="aluno", lazy="dynamic", order_by="Consumo.data.desc()")

    @property
    def mensalidades_atrasadas(self):
        from datetime import date

        from .mensalidade import Mensalidade

        return self.mensalidades.filter(
            Mensalidade.data_pagamento.is_(None), Mensalidade.vencimento < date.today()
        ).count()

    def __repr__(self):
        return f"<Aluno {self.nome}>"
