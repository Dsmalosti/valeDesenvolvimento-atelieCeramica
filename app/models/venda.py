from datetime import date
from decimal import Decimal

from ..extensions import db
from .base import AtelieMixin, TimestampMixin

FORMAS_PAGAMENTO = ["Pix", "Dinheiro", "Cartão de crédito", "Cartão de débito", "Transferência", "Outro"]
STATUS_VENDA = ["Paga", "Pendente", "Cancelada"]


class Venda(AtelieMixin, TimestampMixin, db.Model):
    __tablename__ = "vendas"

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"))
    data = db.Column(db.Date, nullable=False, default=date.today)
    forma_pagamento = db.Column(db.String(30))
    status = db.Column(db.String(20), nullable=False, default="Paga")
    desconto = db.Column(db.Numeric(10, 2), default=0)
    observacoes = db.Column(db.Text)

    cliente = db.relationship("Cliente", back_populates="vendas")
    itens = db.relationship("ItemVenda", back_populates="venda", cascade="all, delete-orphan")

    @property
    def subtotal(self):
        return sum((i.total for i in self.itens), Decimal("0"))

    @property
    def total(self):
        return self.subtotal - Decimal(self.desconto or 0)

    def __repr__(self):
        return f"<Venda {self.id}>"


class ItemVenda(AtelieMixin, db.Model):
    __tablename__ = "itens_venda"

    id = db.Column(db.Integer, primary_key=True)
    venda_id = db.Column(db.Integer, db.ForeignKey("vendas.id"), nullable=False)
    produto_id = db.Column(db.Integer, db.ForeignKey("produtos.id"), nullable=False)
    quantidade = db.Column(db.Integer, nullable=False, default=1)
    preco_unitario = db.Column(db.Numeric(10, 2), nullable=False)  # preço no momento da venda

    venda = db.relationship("Venda", back_populates="itens")
    produto = db.relationship("Produto")

    @property
    def total(self):
        return Decimal(self.preco_unitario or 0) * (self.quantidade or 0)
