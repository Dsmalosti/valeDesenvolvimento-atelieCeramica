from datetime import date
from decimal import Decimal

from ..extensions import db
from .base import AtelieMixin, TimestampMixin

STATUS_ORCAMENTO = ["Aberto", "Aprovado", "Recusado", "Convertido"]


class Orcamento(AtelieMixin, TimestampMixin, db.Model):
    """Proposta para um cliente (encomendas, peças personalizadas...). Aprovado, vira uma venda."""

    __tablename__ = "orcamentos"

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"))
    nome_cliente = db.Column(db.String(120))   # quando o cliente ainda não tem cadastro
    contato = db.Column(db.String(120))        # telefone/e-mail de quem pediu
    data = db.Column(db.Date, nullable=False, default=date.today)
    validade = db.Column(db.Date)
    prazo_entrega = db.Column(db.String(80))   # ex.: "30 dias após aprovação"
    status = db.Column(db.String(20), nullable=False, default="Aberto", index=True)
    desconto = db.Column(db.Numeric(10, 2), default=0)
    condicoes = db.Column(db.Text)             # pagamento, frete... (aparece para o cliente)
    observacoes = db.Column(db.Text)           # anotações internas
    venda_id = db.Column(db.Integer, db.ForeignKey("vendas.id"))

    cliente = db.relationship("Cliente")
    venda = db.relationship("Venda")
    itens = db.relationship("ItemOrcamento", back_populates="orcamento", cascade="all, delete-orphan",
                            order_by="ItemOrcamento.id")

    @property
    def subtotal(self):
        return sum((i.total for i in self.itens), Decimal("0"))

    @property
    def total(self):
        return self.subtotal - Decimal(self.desconto or 0)

    @property
    def para_quem(self):
        return self.cliente.nome if self.cliente else (self.nome_cliente or "-")

    @property
    def vencido(self):
        return self.status == "Aberto" and self.validade is not None and self.validade < date.today()

    def __repr__(self):
        return f"<Orcamento {self.id}>"


class ItemOrcamento(AtelieMixin, db.Model):
    __tablename__ = "itens_orcamento"

    id = db.Column(db.Integer, primary_key=True)
    orcamento_id = db.Column(db.Integer, db.ForeignKey("orcamentos.id"), nullable=False)
    produto_id = db.Column(db.Integer, db.ForeignKey("produtos.id"))  # opcional: peça do catálogo
    descricao = db.Column(db.String(200), nullable=False)
    quantidade = db.Column(db.Integer, nullable=False, default=1)
    preco_unitario = db.Column(db.Numeric(10, 2), nullable=False, default=0)

    orcamento = db.relationship("Orcamento", back_populates="itens")
    produto = db.relationship("Produto")

    @property
    def total(self):
        return Decimal(self.preco_unitario or 0) * (self.quantidade or 0)
