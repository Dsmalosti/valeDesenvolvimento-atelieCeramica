import calendar
from datetime import date

from ..extensions import db
from .base import AtelieMixin, TimestampMixin

DIA_VENCIMENTO_PADRAO = 10


def vencimento_no_mes(competencia, dia):
    """Data de vencimento dentro do mês; dia 31 em fevereiro vira o último dia do mês."""
    ultimo_dia = calendar.monthrange(competencia.year, competencia.month)[1]
    return competencia.replace(day=min(dia or DIA_VENCIMENTO_PADRAO, ultimo_dia))


class Mensalidade(AtelieMixin, TimestampMixin, db.Model):
    __tablename__ = "mensalidades"
    __table_args__ = (db.UniqueConstraint("aluno_id", "competencia", name="uq_mensalidade_aluno_mes"),)

    id = db.Column(db.Integer, primary_key=True)
    aluno_id = db.Column(db.Integer, db.ForeignKey("alunos.id"), nullable=False, index=True)
    competencia = db.Column(db.Date, nullable=False, index=True)  # sempre o dia 1 do mês de referência
    valor = db.Column(db.Numeric(10, 2), nullable=False)
    vencimento = db.Column(db.Date, nullable=False)
    data_pagamento = db.Column(db.Date)
    valor_pago = db.Column(db.Numeric(10, 2))
    forma_pagamento = db.Column(db.String(30))
    observacoes = db.Column(db.Text)

    aluno = db.relationship("Aluno", back_populates="mensalidades")

    @property
    def paga(self):
        return self.data_pagamento is not None

    @property
    def atrasada(self):
        return not self.paga and self.vencimento < date.today()

    @property
    def status(self):
        if self.paga:
            return "Paga"
        return "Atrasada" if self.atrasada else "Em aberto"

    @property
    def dias_atraso(self):
        return (date.today() - self.vencimento).days if self.atrasada else 0

    def __repr__(self):
        return f"<Mensalidade aluno={self.aluno_id} {self.competencia:%m/%Y}>"
