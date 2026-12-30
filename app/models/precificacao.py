"""Precificação de uma peça: quanto ela custa para o ateliê e por quanto vender.

custo direto  = materiais + queima (peso × custo por kg) + mão de obra (horas × valor da hora) + outros
custo com perdas = custo direto × (1 + perda%)
custo total   = custo com perdas + parte dos custos fixos do ateliê (aluguel, energia... por peça)
preço sugerido = custo total ÷ (1 − margem% − taxas%)
"""
from decimal import ROUND_HALF_UP, Decimal

from ..extensions import db
from .base import AtelieMixin, TimestampMixin

CENTAVO = Decimal("0.01")


def _d(valor):
    return Decimal(valor or 0)


class Precificacao(AtelieMixin, TimestampMixin, db.Model):
    __tablename__ = "precificacoes"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    produto_id = db.Column(db.Integer, db.ForeignKey("produtos.id"))  # peça do catálogo (opcional)

    peso_kg = db.Column(db.Numeric(8, 3))              # peso da peça queimada
    custo_queima_kg = db.Column(db.Numeric(10, 2))     # R$ por kg queimado
    queimas = db.Column(db.Integer, default=2)         # biscoito + esmalte
    horas = db.Column(db.Numeric(6, 2))                # tempo de trabalho na peça
    valor_hora = db.Column(db.Numeric(10, 2))
    outros_custos = db.Column(db.Numeric(10, 2), default=0)
    custo_fixo = db.Column(db.Numeric(10, 2), default=0)   # parte dos custos do ateliê por peça
    perda_pct = db.Column(db.Numeric(5, 2), default=0)     # quebras, peças com defeito
    margem_pct = db.Column(db.Numeric(5, 2), default=0)    # lucro desejado, em % do preço
    taxa_pct = db.Column(db.Numeric(5, 2), default=0)      # cartão, marketplace, impostos
    preco_final = db.Column(db.Numeric(10, 2))             # preço escolhido (se vazio, usa o sugerido)
    observacoes = db.Column(db.Text)

    produto = db.relationship("Produto")
    itens = db.relationship("ItemPrecificacao", back_populates="precificacao", cascade="all, delete-orphan",
                            order_by="ItemPrecificacao.id")

    @property
    def custo_materiais(self):
        return sum((i.total for i in self.itens), Decimal("0"))

    @property
    def custo_queima(self):
        return _d(self.peso_kg) * _d(self.custo_queima_kg) * (self.queimas or 0)

    @property
    def custo_mao_obra(self):
        return _d(self.horas) * _d(self.valor_hora)

    @property
    def custo_direto(self):
        return self.custo_materiais + self.custo_queima + self.custo_mao_obra + _d(self.outros_custos)

    @property
    def custo_perdas(self):
        return self.custo_direto * _d(self.perda_pct) / 100

    @property
    def custo_total(self):
        return (self.custo_direto + self.custo_perdas + _d(self.custo_fixo)).quantize(CENTAVO, ROUND_HALF_UP)

    @property
    def preco_sugerido(self):
        divisor = 1 - (_d(self.margem_pct) + _d(self.taxa_pct)) / 100
        if divisor <= 0:
            return None
        return (self.custo_total / divisor).quantize(CENTAVO, ROUND_HALF_UP)

    @property
    def preco(self):
        """Preço que vale: o escolhido ou, se não houver, o sugerido."""
        return _d(self.preco_final) if self.preco_final else self.preco_sugerido

    @property
    def taxas(self):
        return (_d(self.preco) * _d(self.taxa_pct) / 100).quantize(CENTAVO, ROUND_HALF_UP)

    @property
    def lucro(self):
        if self.preco is None:
            return None
        return _d(self.preco) - self.taxas - self.custo_total

    @property
    def margem_real(self):
        if not self.preco or self.lucro is None:
            return None
        return self.lucro / _d(self.preco) * 100

    def __repr__(self):
        return f"<Precificacao {self.nome}>"


class ItemPrecificacao(AtelieMixin, db.Model):
    """Material usado na peça. Guarda nome, unidade e custo do momento (se o material for excluído, fica)."""

    __tablename__ = "itens_precificacao"

    id = db.Column(db.Integer, primary_key=True)
    precificacao_id = db.Column(db.Integer, db.ForeignKey("precificacoes.id"), nullable=False)
    material_id = db.Column(db.Integer, db.ForeignKey("materiais.id"))
    descricao = db.Column(db.String(120), nullable=False)
    unidade = db.Column(db.String(10))
    quantidade = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    custo_unitario = db.Column(db.Numeric(10, 4), nullable=False, default=0)

    precificacao = db.relationship("Precificacao", back_populates="itens")
    material = db.relationship("Material")

    @property
    def total(self):
        return _d(self.quantidade) * _d(self.custo_unitario)
