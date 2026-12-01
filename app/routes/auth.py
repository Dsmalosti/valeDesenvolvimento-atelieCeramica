from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..extensions import db
from ..models import Usuario
from ..seguranca import url_interna

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.painel"))

    email = ""
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        senha = request.form.get("senha") or ""
        usuario = Usuario.query.filter_by(email=email).first()

        # mesma mensagem para e-mail ou senha errados (não revela quais e-mails existem)
        if not usuario or not usuario.verificar_senha(senha):
            flash("E-mail ou senha incorretos.", "erro")
        elif not usuario.ativo:
            flash("Seu usuário está desativado. Fale com o administrador.", "erro")
        else:
            login_user(usuario, remember=bool(request.form.get("lembrar")))
            usuario.ultimo_acesso = datetime.utcnow()
            db.session.commit()
            destino = request.args.get("next")
            return redirect(destino if url_interna(destino) else url_for("main.painel"))

    return render_template("auth/login.html", email=email)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Você saiu do sistema.", "sucesso")
    return redirect(url_for("auth.login"))


@bp.route("/minha-senha", methods=["GET", "POST"])
@login_required
def minha_senha():
    if request.method == "POST":
        atual = request.form.get("senha_atual") or ""
        nova = request.form.get("nova_senha") or ""
        confirmacao = request.form.get("confirmacao") or ""
        try:
            if not current_user.verificar_senha(atual):
                raise ValueError("A senha atual está incorreta.")
            if nova != confirmacao:
                raise ValueError("A confirmação não confere com a nova senha.")
            current_user.definir_senha(nova)
            db.session.commit()
            flash("Senha alterada.", "sucesso")
            return redirect(url_for("main.painel"))
        except ValueError as e:
            flash(str(e), "erro")
    return render_template("auth/senha.html")
