from ..extensions import db
from .base import AtelieMixin, TimestampMixin


class Produto(AtelieMixin, TimestampMixin, db.Model):
    """Peças do catálogo do ateliê (o que é vendido)."""

    __tablename__ = "produtos"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    categoria = db.Column(db.String(60))  # caneca, prato, vaso...
    descricao = db.Column(db.Text)
    preco = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    custo = db.Column(db.Numeric(10, 2), default=0)
    quantidade = db.Column(db.Integer, nullable=False, default=0)
    ativo = db.Column(db.Boolean, default=True, nullable=False)

    @property
    def margem(self):
        if not self.preco or not self.custo:
            return None
        return (self.preco - self.custo) / self.preco * 100

    def __repr__(self):
        return f"<Produto {self.nome}>"
