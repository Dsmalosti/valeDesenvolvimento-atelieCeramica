from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from .base import TimestampMixin

PERFIS = [("admin", "Administrador"), ("equipe", "Equipe")]
TAMANHO_MINIMO_SENHA = 8


class Usuario(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True, index=True)
    senha_hash = db.Column(db.String(255), nullable=False)
    perfil = db.Column(db.String(20), nullable=False, default="equipe")
    ativo = db.Column(db.Boolean, nullable=False, default=True)
    ultimo_acesso = db.Column(db.DateTime)
    # número do WhatsApp só com dígitos, com DDI e DDD (ex.: 5511987654321). Usado pelo assistente.
    whatsapp = db.Column(db.String(20), unique=True, index=True)

    def definir_senha(self, senha):
        if not senha or len(senha) < TAMANHO_MINIMO_SENHA:
            raise ValueError(f"A senha precisa ter pelo menos {TAMANHO_MINIMO_SENHA} caracteres.")
        self.senha_hash = generate_password_hash(senha)

    def verificar_senha(self, senha):
        return bool(self.senha_hash) and check_password_hash(self.senha_hash, senha or "")

    @property
    def is_active(self):  # usado pelo Flask-Login: usuário inativo não entra
        return self.ativo

    @property
    def is_admin(self):
        return self.perfil == "admin"

    @property
    def perfil_nome(self):
        return dict(PERFIS).get(self.perfil, self.perfil)

    def __repr__(self):
        return f"<Usuario {self.email}>"
