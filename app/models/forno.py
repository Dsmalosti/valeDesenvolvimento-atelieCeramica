from decimal import Decimal

from ..extensions import db
from .base import AtelieMixin, TimestampMixin

TIPOS_FORNO = ["Elétrico", "Gás", "Lenha", "Outro"]
TIPOS_QUEIMA = ["Biscoito", "Esmalte", "Raku", "Terceira queima", "Outra"]
STATUS_FORNADA = ["Planejada", "Em andamento", "Concluída", "Cancelada"]


class Forno(AtelieMixin, TimestampMixin, db.Model):
    __tablename__ = "fornos"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(80), nullable=False)
    tipo = db.Column(db.String(20), nullable=False, default="Elétrico")
    volume_m3 = db.Column(db.Numeric(8, 4))  # volume útil interno
    potencia_kw = db.Column(db.Numeric(8, 2))
    temperatura_max = db.Column(db.Integer)
    observacoes = db.Column(db.Text)
    ativo = db.Column(db.Boolean, default=True, nullable=False)

    fornadas = db.relationship("Fornada", back_populates="forno", lazy="dynamic")

    def __repr__(self):
        return f"<Forno {self.nome}>"


class Fornada(AtelieMixin, TimestampMixin, db.Model):
    """Uma queima. Os custos por kg e por m³ saem daqui."""

    __tablename__ = "fornadas"

    id = db.Column(db.Integer, primary_key=True)
    forno_id = db.Column(db.Integer, db.ForeignKey("fornos.id"), nullable=False)
    data = db.Column(db.Date, nullable=False)
    tipo_queima = db.Column(db.String(30), nullable=False, default="Biscoito")
    temperatura = db.Column(db.Integer)  # °C atingida
    status = db.Column(db.String(20), nullable=False, default="Planejada")

    peso_total_kg = db.Column(db.Numeric(10, 3))  # peso das peças no forno
    volume_ocupado_m3 = db.Column(db.Numeric(8, 4))

    # custos da queima
    consumo_kwh = db.Column(db.Numeric(10, 2))
    preco_kwh = db.Column(db.Numeric(8, 4))
    outros_custos = db.Column(db.Numeric(10, 2), default=0)  # gás, lenha, placas...

    observacoes = db.Column(db.Text)

    forno = db.relationship("Forno", back_populates="fornadas")
    queimas_terceiros = db.relationship("QueimaTerceiro", back_populates="fornada", lazy="select")

    @property
    def receita_terceiros(self):
        return sum((q.valor for q in self.queimas_terceiros), Decimal("0"))

    @property
    def custo_energia(self):
        if self.consumo_kwh is None or self.preco_kwh is None:
            return Decimal("0")
        return Decimal(self.consumo_kwh) * Decimal(self.preco_kwh)

    @property
    def custo_total(self):
        return self.custo_energia + Decimal(self.outros_custos or 0)

    @property
    def custo_por_kg(self):
        if not self.peso_total_kg:
            return None
        return self.custo_total / Decimal(self.peso_total_kg)

    @property
    def custo_por_m3(self):
        if not self.volume_ocupado_m3:
            return None
        return self.custo_total / Decimal(self.volume_ocupado_m3)

    @property
    def ocupacao_percentual(self):
        if not self.volume_ocupado_m3 or not self.forno or not self.forno.volume_m3:
            return None
        return Decimal(self.volume_ocupado_m3) / Decimal(self.forno.volume_m3) * 100

    def __repr__(self):
        return f"<Fornada {self.id} {self.data}>"
