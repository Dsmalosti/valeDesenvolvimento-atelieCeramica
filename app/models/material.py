from ..extensions import db
from .base import AtelieMixin, TimestampMixin

TIPOS_MATERIAL = ["Argila", "Esmalte", "Engobe", "Óxido", "Matéria-prima", "Ferramenta", "Embalagem", "Outro"]
UNIDADES = ["kg", "g", "L", "ml", "un"]


class Material(AtelieMixin, TimestampMixin, db.Model):
    """Insumos do estoque (argila, matérias-primas, embalagens...)."""

    __tablename__ = "materiais"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    tipo = db.Column(db.String(40), nullable=False, default="Outro")
    unidade = db.Column(db.String(10), nullable=False, default="kg")
    quantidade = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    estoque_minimo = db.Column(db.Numeric(12, 3), default=0)
    custo_unitario = db.Column(db.Numeric(10, 2), default=0)
    fornecedor = db.Column(db.String(120))
    observacoes = db.Column(db.Text)

    @property
    def abaixo_do_minimo(self):
        return self.estoque_minimo is not None and self.quantidade <= self.estoque_minimo

    @property
    def valor_em_estoque(self):
        return (self.quantidade or 0) * (self.custo_unitario or 0)

    def __repr__(self):
        return f"<Material {self.nome}>"
