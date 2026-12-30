from decimal import Decimal

from ..extensions import db
from .base import AtelieMixin, TimestampMixin

ATMOSFERAS = ["Oxidação", "Redução", "Neutra"]


class Esmalte(AtelieMixin, TimestampMixin, db.Model):
    """Receita de esmalte com seus ingredientes em percentual."""

    __tablename__ = "esmaltes"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    cone = db.Column(db.String(10))  # ex.: 06, 6, 10
    temperatura = db.Column(db.Integer)  # °C
    atmosfera = db.Column(db.String(20))
    cor = db.Column(db.String(60))
    acabamento = db.Column(db.String(40))  # brilhante, mate, acetinado
    observacoes = db.Column(db.Text)

    ingredientes = db.relationship(
        "EsmalteIngrediente",
        back_populates="esmalte",
        cascade="all, delete-orphan",
        order_by="EsmalteIngrediente.ordem",
    )

    @property
    def total_percentual(self):
        return sum((Decimal(i.percentual or 0) for i in self.ingredientes), Decimal("0"))

    def __repr__(self):
        return f"<Esmalte {self.nome}>"


class EsmalteIngrediente(AtelieMixin, db.Model):
    __tablename__ = "esmalte_ingredientes"

    id = db.Column(db.Integer, primary_key=True)
    esmalte_id = db.Column(db.Integer, db.ForeignKey("esmaltes.id"), nullable=False)
    nome = db.Column(db.String(120), nullable=False)
    percentual = db.Column(db.Numeric(6, 2), nullable=False)
    adicional = db.Column(db.Boolean, default=False)  # corantes/óxidos somados fora dos 100%
    ordem = db.Column(db.Integer, default=0)

    esmalte = db.relationship("Esmalte", back_populates="ingredientes")
