from ..extensions import db
from .base import AtelieMixin, TimestampMixin

CATEGORIAS_FORNECEDOR = ["Argila", "Esmaltes e óxidos", "Matérias-primas", "Ferramentas", "Fornos e manutenção",
                         "Embalagens", "Serviços", "Outros"]


class Fornecedor(AtelieMixin, TimestampMixin, db.Model):
    """De quem o ateliê compra. As compras (Despesas) e os materiais guardam o nome do fornecedor."""

    __tablename__ = "fornecedores"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    categoria = db.Column(db.String(40))
    contato = db.Column(db.String(120))      # pessoa com quem fala
    telefone = db.Column(db.String(30))
    email = db.Column(db.String(120))
    documento = db.Column(db.String(20))     # CNPJ ou CPF
    site = db.Column(db.String(150))         # site ou Instagram
    endereco = db.Column(db.String(255))
    prazo_entrega = db.Column(db.String(60))  # ex.: "5 dias úteis"
    observacoes = db.Column(db.Text)
    ativo = db.Column(db.Boolean, default=True, nullable=False)

    def __repr__(self):
        return f"<Fornecedor {self.nome}>"
