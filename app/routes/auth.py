import time
from collections import defaultdict, deque
from datetime import datetime

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..extensions import db
from ..models import Usuario
from ..atelies import criar_atelie_com_admin
from ..seguranca import CHAVE_SESSAO_ATELIE, url_interna

bp = Blueprint("auth", __name__)

# freio simples contra robôs criando contas em massa: no máximo 5 contas por IP a cada hora
LIMITE_CONTAS_POR_HORA = 5
_contas_por_ip = defaultdict(deque)


def _ip_passou_do_limite():
    agora = time.time()
    fila = _contas_por_ip[request.remote_addr or "?"]
    while fila and agora - fila[0] > 3600:
        fila.popleft()
    return len(fila) >= LIMITE_CONTAS_POR_HORA


def _registrar_conta_do_ip():
    _contas_por_ip[request.remote_addr or "?"].append(time.time())


# senha errada: depois de LOGIN_TENTATIVAS erros (por e-mail + IP), espera LOGIN_BLOQUEIO_MINUTOS
_erros_login = defaultdict(deque)


def _chave_login(email):
    return f"{request.remote_addr or '?'}|{email}"


def _login_bloqueado(email):
    janela = current_app.config.get("LOGIN_BLOQUEIO_MINUTOS", 15) * 60
    fila = _erros_login[_chave_login(email)]
    agora = time.time()
    while fila and agora - fila[0] > janela:
        fila.popleft()
    return len(fila) >= current_app.config.get("LOGIN_TENTATIVAS", 5)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.painel"))

    email = ""
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        senha = request.form.get("senha") or ""
        usuario = Usuario.query.filter_by(email=email).first()

        if _login_bloqueado(email):
            minutos = current_app.config.get("LOGIN_BLOQUEIO_MINUTOS", 15)
            flash(f"Muitas tentativas com senha errada. Por segurança, espere {minutos} minutos e tente de novo.", "erro")
        # mesma mensagem para e-mail ou senha errados (não revela quais e-mails existem)
        elif not usuario or not usuario.verificar_senha(senha):
            _erros_login[_chave_login(email)].append(time.time())
            flash("E-mail ou senha incorretos.", "erro")
        elif not usuario.ativo:
            flash("Seu usuário está desativado. Fale com o administrador.", "erro")
        elif not usuario.is_superadmin and (usuario.atelie is None or not usuario.atelie.ativo):
            flash("O acesso deste ateliê está desativado. Fale com o suporte do sistema.", "erro")
        else:
            _erros_login.pop(_chave_login(email), None)
            session.clear()  # começa uma sessão nova a cada login
            login_user(usuario, remember=bool(request.form.get("lembrar")))
            usuario.ultimo_acesso = datetime.utcnow()
            db.session.commit()
            destino = request.args.get("next")
            if url_interna(destino):
                return redirect(destino)
            return redirect(url_for("atelies.listar" if usuario.is_superadmin else "main.painel"))

    return render_template("auth/login.html", email=email)


@bp.route("/criar-conta", methods=["GET", "POST"])
def criar_conta():
    """Um ateliê novo se cadastra sozinho: cria o ateliê e a pessoa vira administradora dele."""
    if not current_app.config.get("CADASTRO_ABERTO"):
        abort(404)
    if current_user.is_authenticated:
        return redirect(url_for("main.painel"))

    dados = {campo: (request.form.get(campo) or "").strip()
             for campo in ("atelie", "nome", "email", "telefone")}
    if request.method == "POST":
        if request.form.get("site"):  # campo escondido: só robô preenche
            return redirect(url_for("auth.login"))
        try:
            if _ip_passou_do_limite():
                raise ValueError("Muitas contas criadas a partir desta conexão. Tente de novo mais tarde.")
            senha = request.form.get("senha") or ""
            if senha != (request.form.get("confirmacao") or ""):
                raise ValueError("A confirmação não confere com a senha.")
            if not request.form.get("aceite"):
                raise ValueError("Confirme que você é responsável pelo ateliê para criar a conta.")
            atelie = criar_atelie_com_admin(
                dados["atelie"], dados["nome"], dados["email"], senha,
                responsavel=dados["nome"][:120] or None, telefone=dados["telefone"][:30] or None,
                email=dados["email"].lower()[:120] or None,
            )
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
        else:
            _registrar_conta_do_ip()
            usuario = atelie.usuarios.first()
            session.pop(CHAVE_SESSAO_ATELIE, None)
            login_user(usuario)
            usuario.ultimo_acesso = datetime.utcnow()
            db.session.commit()
            flash(f"Bem-vindo! {atelie.nome} foi criado e você é o administrador. "
                  "Comece cadastrando seu catálogo, alunos e materiais; em Usuários você chama a sua equipe.", "sucesso")
            return redirect(url_for("main.painel"))

    return render_template("auth/criar_conta.html", dados=dados)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()  # apaga tudo da sessão, não só o login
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
