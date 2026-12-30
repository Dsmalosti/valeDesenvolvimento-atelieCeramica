from ..extensions import db
from .base import AtelieMixin, TimestampMixin


class Cliente(AtelieMixin, TimestampMixin, db.Model):
    __tablename__ = "clientes"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    telefone = db.Column(db.String(30))
    documento = db.Column(db.String(20))  # CPF ou CNPJ
    endereco = db.Column(db.String(255))
    observacoes = db.Column(db.Text)
    ativo = db.Column(db.Boolean, default=True, nullable=False)

    vendas = db.relationship("Venda", back_populates="cliente", lazy="dynamic")

    def __repr__(self):
        return f"<Cliente {self.nome}>"
