"""Regras de cadastro de ateliês (usadas pela tela Ateliês e pelo comando `flask criar-atelie`)."""
from .extensions import db
from .models import Atelie, Usuario


def validar_novo_admin(nome, email, senha):
    nome = (nome or "").strip()
    email = (email or "").strip().lower()
    if not nome:
        raise ValueError("Informe o nome do administrador do ateliê.")
    if not email or "@" not in email:
        raise ValueError("Informe um e-mail válido para o administrador.")
    if Usuario.query.filter_by(email=email).first():
        raise ValueError("Já existe um usuário com esse e-mail.")
    usuario = Usuario(nome=nome, email=email, perfil="admin", ativo=True)
    usuario.definir_senha(senha)  # valida o tamanho mínimo
    return usuario


def criar_atelie_com_admin(nome, admin_nome, admin_email, admin_senha, **dados):
    """Cria o ateliê e o primeiro administrador dele, numa única gravação."""
    nome = (nome or "").strip()
    if not nome:
        raise ValueError("Informe o nome do ateliê.")
    usuario = validar_novo_admin(admin_nome, admin_email, admin_senha)
    atelie = Atelie(nome=nome[:120], ativo=True, **dados)
    usuario.atelie = atelie
    db.session.add_all([atelie, usuario])
    db.session.commit()
    return atelie
