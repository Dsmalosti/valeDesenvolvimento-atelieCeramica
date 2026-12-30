"""Presença nas aulas e consumo de materiais pelos alunos."""
from decimal import Decimal

from ..extensions import db
from .base import AtelieMixin, TimestampMixin


class Presenca(AtelieMixin, db.Model):
    __tablename__ = "presencas"
    __table_args__ = (db.UniqueConstraint("aluno_id", "data", name="uq_presenca_aluno_data"),)

    id = db.Column(db.Integer, primary_key=True)
    aluno_id = db.Column(db.Integer, db.ForeignKey("alunos.id"), nullable=False, index=True)
    data = db.Column(db.Date, nullable=False, index=True)

    aluno = db.relationship("Aluno", back_populates="presencas")


class Consumo(AtelieMixin, TimestampMixin, db.Model):
    """O que o aluno usou e paga à parte: argila, esmalte, queima de peças..."""

    __tablename__ = "consumos"

    id = db.Column(db.Integer, primary_key=True)
    aluno_id = db.Column(db.Integer, db.ForeignKey("alunos.id"), nullable=False, index=True)
    data = db.Column(db.Date, nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("materiais.id"))  # vazio = serviço (ex.: queima)
    descricao = db.Column(db.String(120), nullable=False)
    quantidade = db.Column(db.Numeric(12, 3), nullable=False, default=1)
    unidade = db.Column(db.String(10), nullable=False, default="un")
    valor_unitario = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    baixou_estoque = db.Column(db.Boolean, nullable=False, default=False)
    data_pagamento = db.Column(db.Date)
    forma_pagamento = db.Column(db.String(30))
    observacoes = db.Column(db.Text)

    aluno = db.relationship("Aluno", back_populates="consumos")
    material = db.relationship("Material")

    @property
    def total(self):
        return Decimal(self.quantidade or 0) * Decimal(self.valor_unitario or 0)

    @property
    def pago(self):
        return self.data_pagamento is not None

    @property
    def status(self):
        return "Pago" if self.pago else "A receber"
