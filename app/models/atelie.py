from ..extensions import db
from .base import TimestampMixin


class Atelie(TimestampMixin, db.Model):
    """Um cliente do sistema. Todos os dados (alunos, vendas, estoque...) pertencem a um ateliê."""

    __tablename__ = "atelies"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    ativo = db.Column(db.Boolean, nullable=False, default=True)
    responsavel = db.Column(db.String(120))
    telefone = db.Column(db.String(30))
    email = db.Column(db.String(120))
    observacoes = db.Column(db.Text)

    usuarios = db.relationship("Usuario", back_populates="atelie", lazy="dynamic")

    def __repr__(self):
        return f"<Atelie {self.nome}>"
