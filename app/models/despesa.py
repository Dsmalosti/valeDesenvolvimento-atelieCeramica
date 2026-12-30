from datetime import date
from decimal import Decimal

from ..extensions import db
from .base import AtelieMixin, TimestampMixin

CATEGORIAS_DESPESA = [
    "Material",
    "Aluguel",
    "Energia",
    "Água",
    "Internet/telefone",
    "Professores/salários",
    "Impostos/taxas",
    "Manutenção",
    "Marketing",
    "Embalagens/frete",
    "Outros",
]


class Despesa(AtelieMixin, TimestampMixin, db.Model):
    """Conta do ateliê. Sem data de pagamento = conta a pagar."""

    __tablename__ = "despesas"

    id = db.Column(db.Integer, primary_key=True)
    descricao = db.Column(db.String(150), nullable=False)
    categoria = db.Column(db.String(40), nullable=False, default="Outros", index=True)
    valor = db.Column(db.Numeric(10, 2), nullable=False)
    vencimento = db.Column(db.Date, nullable=False, index=True)
    data_pagamento = db.Column(db.Date, index=True)
    forma_pagamento = db.Column(db.String(30))
    fornecedor = db.Column(db.String(120))
    observacoes = db.Column(db.Text)

    # compra de material: a quantidade entra no estoque
    material_id = db.Column(db.Integer, db.ForeignKey("materiais.id"))
    quantidade = db.Column(db.Numeric(12, 3))
    entrou_estoque = db.Column(db.Boolean, nullable=False, default=False)

    material = db.relationship("Material")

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
        return "Atrasada" if self.atrasada else "A pagar"

    @property
    def custo_unitario(self):
        if not self.quantidade:
            return None
        return Decimal(self.valor) / Decimal(self.quantidade)
