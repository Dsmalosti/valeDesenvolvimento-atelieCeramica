"""Login obrigatório, proteção CSRF e comando para criar o primeiro administrador."""
import secrets
from functools import wraps

import click
from flask import flash, redirect, request, session, url_for
from flask_login import current_user
from markupsafe import Markup

from .extensions import db, login_manager

# rotas que funcionam sem estar logado
ROTAS_PUBLICAS = {"auth.login", "static", "main.manifest", "whatsapp.webhook"}
# rotas chamadas por outros sistemas: protegidas por assinatura própria, não pelo token CSRF
ROTAS_SEM_CSRF = {"whatsapp.webhook"}


@login_manager.user_loader
def carregar_usuario(usuario_id):
    from .models import Usuario

    return db.session.get(Usuario, int(usuario_id))


def admin_obrigatorio(view):
    """Use em rotas que só o administrador pode acessar."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash("Apenas administradores podem acessar essa área.", "erro")
            return redirect(url_for("main.painel"))
        return view(*args, **kwargs)

    return wrapper


# ---------- CSRF ----------
# Cada sessão recebe um token; todo POST precisa devolver esse token num campo escondido.

def _token_csrf():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def csrf_campo():
    return Markup(f'<input type="hidden" name="csrf_token" value="{_token_csrf()}">')


def _validar_csrf():
    if request.method != "POST" or request.endpoint in ROTAS_SEM_CSRF:
        return None
    enviado = request.form.get("csrf_token", "")
    esperado = session.get("_csrf", "")
    if not esperado or not secrets.compare_digest(enviado, esperado):
        flash("O formulário expirou. Confira os dados e envie de novo.", "erro")
        destino = request.referrer if url_interna(request.referrer) else url_for("main.painel")
        return redirect(destino)
    return None


def url_interna(url):
    """Evita redirecionar para outro site (usado no ?next= do login e no referrer)."""
    if not url:
        return False
    if url.startswith("/") and not url.startswith("//") and "\\" not in url:
        return True
    return url.startswith(request.host_url)


def _exigir_login():
    if request.endpoint in ROTAS_PUBLICAS or request.endpoint is None:
        return None
    if not current_user.is_authenticated:
        return login_manager.unauthorized()
    return None


def registrar_seguranca(app):
    login_manager.init_app(app)
    app.jinja_env.globals["csrf_campo"] = csrf_campo

    @app.before_request
    def antes_de_cada_requisicao():
        return _exigir_login() or _validar_csrf()

    @app.cli.command("criar-admin")
    @click.option("--nome", prompt="Nome")
    @click.option("--email", prompt="E-mail")
    @click.password_option("--senha", prompt="Senha", confirmation_prompt="Confirme a senha")
    def criar_admin(nome, email, senha):
        """Cria um usuário administrador."""
        from .models import Usuario

        email = email.strip().lower()
        if Usuario.query.filter_by(email=email).first():
            raise click.ClickException("Já existe um usuário com esse e-mail.")
        usuario = Usuario(nome=nome.strip(), email=email, perfil="admin", ativo=True)
        try:
            usuario.definir_senha(senha)
        except ValueError as e:
            raise click.ClickException(str(e))
        db.session.add(usuario)
        db.session.commit()
        click.echo(f"Administrador {email} criado. Já pode entrar no sistema.")


def registrar_comandos_deploy(app):
    """Comandos usados no deploy (o Render gratuito não tem terminal para rodar o criar-admin)."""

    @app.cli.command("garantir-admin")
    def garantir_admin():
        """Cria o administrador a partir de ADMIN_EMAIL / ADMIN_SENHA / ADMIN_NOME, se ainda não existir."""
        import os

        from .models import Usuario

        email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
        senha = os.getenv("ADMIN_SENHA") or ""
        nome = (os.getenv("ADMIN_NOME") or "Administrador").strip()
        if not email or not senha:
            click.echo("garantir-admin: ADMIN_EMAIL/ADMIN_SENHA não definidos; nada a fazer.")
            return
        if Usuario.query.filter_by(email=email).first():
            click.echo(f"garantir-admin: {email} já existe.")
            return
        usuario = Usuario(nome=nome, email=email, perfil="admin", ativo=True)
        try:
            usuario.definir_senha(senha)
        except ValueError as e:
            raise click.ClickException(f"garantir-admin: {e}")
        db.session.add(usuario)
        db.session.commit()
        click.echo(f"garantir-admin: administrador {email} criado.")

    @app.cli.command("dados-exemplo")
    def dados_exemplo():
        """Preenche o sistema com dados de demonstração (só se estiver vazio e DADOS_EXEMPLO=1)."""
        import os

        from .dados_exemplo import popular

        if os.getenv("DADOS_EXEMPLO", "0") != "1":
            click.echo("dados-exemplo: DADOS_EXEMPLO diferente de 1; nada a fazer.")
            return
        click.echo(popular())
