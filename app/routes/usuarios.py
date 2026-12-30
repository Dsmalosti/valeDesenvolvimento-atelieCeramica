from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..extensions import db
from ..models import MensagemAssistente, PendenciaAssistente, Usuario
from ..models.usuario import PERFIS
from ..seguranca import admin_obrigatorio
from ..assistente.whatsapp import normalizar_telefone, variantes
from ..tenancy import atelie_atual
from ..utils import checkbox, texto

bp = Blueprint("usuarios", __name__, url_prefix="/usuarios")


@bp.before_request
@admin_obrigatorio
def somente_admin():
    """Todas as rotas deste módulo são só para administradores."""
    return None


def _do_atelie():
    """Usuários do ateliê atual (a tabela de usuários não tem o filtro automático: o login é global)."""
    return Usuario.query.filter(Usuario.atelie_id == atelie_atual())


def _buscar(id):
    usuario = _do_atelie().filter(Usuario.id == id).first()
    if usuario is None:
        abort(404)
    return usuario


def _outros_admins_ativos(usuario):
    return _do_atelie().filter(
        Usuario.perfil == "admin", Usuario.ativo.is_(True), Usuario.id != usuario.id
    ).count()


def _preencher(usuario, form, novo):
    usuario.nome = texto(form, "nome")
    if not usuario.nome:
        raise ValueError("Informe o nome.")

    email = (texto(form, "email") or "").lower()
    if not email or "@" not in email:
        raise ValueError("Informe um e-mail válido.")
    existente = Usuario.query.filter(Usuario.email == email, Usuario.id != usuario.id).first()
    if existente:
        raise ValueError("Já existe um usuário com esse e-mail.")
    usuario.email = email

    whatsapp = normalizar_telefone(form.get("whatsapp"))
    if whatsapp:
        if len(whatsapp) < 12 or len(whatsapp) > 15:
            raise ValueError("WhatsApp inválido. Use DDD e número, ex.: (11) 98765-4321.")
        repetido = Usuario.query.filter(Usuario.whatsapp.in_(variantes(whatsapp)), Usuario.id != usuario.id).first()
        if repetido:
            raise ValueError(f"Esse WhatsApp já está no usuário {repetido.nome}.")
    usuario.whatsapp = whatsapp

    perfil = form.get("perfil")
    ativo = checkbox(form, "ativo")
    if perfil not in dict(PERFIS):
        raise ValueError("Perfil inválido.")

    # não deixa o sistema ficar sem nenhum administrador ativo
    era_admin_ativo = usuario.id and usuario.perfil == "admin" and usuario.ativo
    continua_admin_ativo = perfil == "admin" and ativo
    if era_admin_ativo and not continua_admin_ativo and not _outros_admins_ativos(usuario):
        raise ValueError("Este é o único administrador ativo. Crie outro administrador antes.")
    if usuario.id == current_user.id and not ativo:
        raise ValueError("Você não pode desativar o seu próprio usuário.")
    usuario.perfil = perfil
    usuario.ativo = ativo

    senha = form.get("senha") or ""
    if novo or senha:
        if senha != (form.get("confirmacao") or ""):
            raise ValueError("A confirmação não confere com a senha.")
        usuario.definir_senha(senha)


def _render_form(usuario):
    return render_template("usuarios/form.html", usuario=usuario, perfis=PERFIS)


@bp.route("/")
def listar():
    usuarios = _do_atelie().order_by(Usuario.nome).all()
    return render_template("usuarios/listar.html", usuarios=usuarios)


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    usuario = Usuario(ativo=True, perfil="equipe")
    if request.method == "POST":
        try:
            _preencher(usuario, request.form, novo=True)
            usuario.atelie_id = atelie_atual()
            db.session.add(usuario)
            db.session.commit()
            flash("Usuário criado.", "sucesso")
            return redirect(url_for("usuarios.listar"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(usuario)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    usuario = _buscar(id)
    if request.method == "POST":
        try:
            _preencher(usuario, request.form, novo=False)
            db.session.commit()
            flash("Usuário atualizado.", "sucesso")
            return redirect(url_for("usuarios.listar"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(usuario)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    usuario = _buscar(id)
    if usuario.id == current_user.id:
        flash("Você não pode excluir o seu próprio usuário.", "erro")
    elif usuario.is_admin and usuario.ativo and not _outros_admins_ativos(usuario):
        flash("Este é o único administrador ativo e não pode ser excluído.", "erro")
    else:
        # o histórico do assistente pertence ao usuário: sai junto (senão o banco recusa a exclusão)
        MensagemAssistente.query.filter_by(usuario_id=usuario.id).delete(synchronize_session=False)
        PendenciaAssistente.query.filter_by(usuario_id=usuario.id).delete(synchronize_session=False)
        db.session.delete(usuario)
        db.session.commit()
        flash("Usuário excluído.", "sucesso")
    return redirect(url_for("usuarios.listar"))
