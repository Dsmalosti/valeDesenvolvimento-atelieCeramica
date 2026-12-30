"""Login obrigatório, ateliê de cada requisição, proteção CSRF e comandos de administração."""
import secrets
import time
from functools import wraps

import click
from flask import current_app, flash, g, redirect, request, session, url_for
from flask_login import current_user, logout_user
from markupsafe import Markup

from .extensions import db, login_manager
from .tenancy import com_atelie, definir_atelie

# rotas que funcionam sem estar logado
ROTAS_PUBLICAS = {"auth.login", "auth.criar_conta", "static", "main.manifest", "whatsapp.webhook"}
# rotas chamadas por outros sistemas: protegidas por assinatura própria, não pelo token CSRF
ROTAS_SEM_CSRF = {"whatsapp.webhook"}
# API do painel central da Vale: tem login próprio (assinatura com chave), veja app/painel_api.py
BLUEPRINTS_COM_ASSINATURA = {"painel_api"}
# rotas que o dono do sistema pode abrir sem ter entrado num ateliê
ROTAS_SEM_ATELIE = {"auth.login", "auth.criar_conta", "auth.logout", "auth.minha_senha", "static", "main.manifest", "whatsapp.webhook"}
CHAVE_SESSAO_ATELIE = "atelie_id"


@login_manager.user_loader
def carregar_usuario(usuario_id):
    from .models import Usuario

    return db.session.get(Usuario, int(usuario_id))


def superadmin_obrigatorio(view):
    """Use em rotas que só o dono do sistema pode acessar (cadastro de ateliês)."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_superadmin:
            flash("Apenas o dono do sistema pode acessar essa área.", "erro")
            return redirect(url_for("main.painel"))
        return view(*args, **kwargs)

    return wrapper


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
    if request.method != "POST" or request.endpoint in ROTAS_SEM_CSRF or request.blueprint in BLUEPRINTS_COM_ASSINATURA:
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
    if request.blueprint in BLUEPRINTS_COM_ASSINATURA:
        return None
    if not current_user.is_authenticated:
        return login_manager.unauthorized()
    return None


def _definir_atelie():
    """Escolhe o ateliê desta requisição: o do usuário, ou o que o dono do sistema escolheu."""
    from .models import Atelie

    definir_atelie(None)
    g.atelie = None
    if not current_user.is_authenticated:
        return None

    if current_user.is_superadmin:
        atelie_id = session.get(CHAVE_SESSAO_ATELIE)
        atelie = db.session.get(Atelie, atelie_id) if atelie_id else None
        if atelie is None:
            session.pop(CHAVE_SESSAO_ATELIE, None)
            if request.endpoint not in ROTAS_SEM_ATELIE and request.blueprint != "atelies":
                return redirect(url_for("atelies.listar"))
            return None
        definir_atelie(atelie.id)
        g.atelie = atelie
        return None

    atelie = current_user.atelie
    if atelie is None or not atelie.ativo:
        logout_user()
        session.pop(CHAVE_SESSAO_ATELIE, None)
        flash("O acesso deste ateliê está desativado. Fale com o suporte do sistema.", "erro")
        return redirect(url_for("auth.login"))
    definir_atelie(atelie.id)
    g.atelie = atelie
    return None


# Cabeçalhos que mandam o navegador se proteger (vale para todas as páginas).
# CSP: só carrega scripts, estilos, fontes e imagens do próprio sistema (nada de fora consegue rodar aqui).
CABECALHOS_SEGURANCA = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",                      # ninguém coloca o sistema dentro de outro site
    "Referrer-Policy": "same-origin",                # endereços internos não vazam para outros sites
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}
CHAVE_ULTIMO_USO = "_ultimo_uso"


def _expirar_por_inatividade():
    """Como o sessionStorage do vídeo: sessão sem "Manter conectado" não fica aberta para sempre.
    Parado mais que MINUTOS_INATIVIDADE, sai sozinho (útil no computador do ateliê usado por várias pessoas)."""
    if request.endpoint in ("static", None) or not current_user.is_authenticated:
        return None
    agora = int(time.time())
    limite = current_app.config.get("MINUTOS_INATIVIDADE", 120) * 60
    lembrar = request.cookies.get(current_app.config.get("REMEMBER_COOKIE_NAME", "remember_token"))
    ultimo = session.get(CHAVE_ULTIMO_USO)
    if limite and ultimo and not lembrar and agora - ultimo > limite:
        logout_user()
        session.clear()
        flash("Você ficou um tempo sem usar o sistema e saiu automaticamente. Entre de novo.", "erro")
        destino = request.full_path if request.method == "GET" else None
        return redirect(url_for("auth.login", next=destino) if url_interna(destino) else url_for("auth.login"))
    if not ultimo or agora - ultimo > 30:  # grava no máximo a cada 30 s
        session[CHAVE_ULTIMO_USO] = agora
    return None


def _cabecalhos(resposta):
    for nome, valor in CABECALHOS_SEGURANCA.items():
        resposta.headers.setdefault(nome, valor)
    if request.is_secure:
        resposta.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    # páginas com dados (clientes, CPF, valores) não ficam guardadas no navegador:
    # depois de sair, o botão "voltar" não mostra nada
    if request.endpoint != "static" and current_user.is_authenticated:
        resposta.headers["Cache-Control"] = "no-store"
        resposta.headers["Pragma"] = "no-cache"
    return resposta


def registrar_seguranca(app):
    login_manager.init_app(app)
    app.jinja_env.globals["csrf_campo"] = csrf_campo

    @app.before_request
    def antes_de_cada_requisicao():
        return _expirar_por_inatividade() or _exigir_login() or _definir_atelie() or _validar_csrf()

    app.after_request(_cabecalhos)

    @app.context_processor
    def dados_do_atelie():
        return {"atelie_atual": g.get("atelie")}

    @app.cli.command("criar-admin")
    @click.option("--nome", prompt="Nome")
    @click.option("--email", prompt="E-mail")
    @click.password_option("--senha", prompt="Senha", confirmation_prompt="Confirme a senha")
    def criar_admin(nome, email, senha):
        """Cria o dono do sistema (cadastra os ateliês e pode entrar em qualquer um)."""
        from .models import Usuario
        from .models.usuario import SUPERADMIN

        email = email.strip().lower()
        if Usuario.query.filter_by(email=email).first():
            raise click.ClickException("Já existe um usuário com esse e-mail.")
        usuario = Usuario(nome=nome.strip(), email=email, perfil=SUPERADMIN, ativo=True)
        try:
            usuario.definir_senha(senha)
        except ValueError as e:
            raise click.ClickException(str(e))
        db.session.add(usuario)
        db.session.commit()
        click.echo(f"Dono do sistema {email} criado. Entre e cadastre os ateliês em Ateliês.")


def registrar_comandos_deploy(app):
    """Comandos usados no deploy (o Render gratuito não tem terminal para rodar o criar-admin)."""

    @app.cli.command("garantir-admin")
    def garantir_admin():
        """Cria o dono do sistema a partir de ADMIN_EMAIL / ADMIN_SENHA / ADMIN_NOME, se ainda não existir."""
        import os

        from .models import Usuario
        from .models.usuario import SUPERADMIN

        email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
        senha = os.getenv("ADMIN_SENHA") or ""
        nome = (os.getenv("ADMIN_NOME") or "Administrador").strip()
        if not email or not senha:
            click.echo("garantir-admin: ADMIN_EMAIL/ADMIN_SENHA não definidos; nada a fazer.")
            return
        existente = Usuario.query.filter_by(email=email).first()
        if existente:
            if existente.is_superadmin:
                click.echo(f"garantir-admin: {email} já é o dono do sistema.")
            else:
                # banco de antes dos vários ateliês: o ADMIN_EMAIL passa a ser o dono do sistema
                existente.perfil = SUPERADMIN
                existente.atelie_id = None
                db.session.commit()
                click.echo(f"garantir-admin: {email} agora é o dono do sistema.")
            return
        usuario = Usuario(nome=nome, email=email, perfil=SUPERADMIN, ativo=True)
        try:
            usuario.definir_senha(senha)
        except ValueError as e:
            raise click.ClickException(f"garantir-admin: {e}")
        db.session.add(usuario)
        db.session.commit()
        click.echo(f"garantir-admin: dono do sistema {email} criado.")

    @app.cli.command("dados-exemplo")
    def dados_exemplo():
        """Cria o "Ateliê Exemplo" com dados de demonstração (só com DADOS_EXEMPLO=1 e se ele estiver vazio)."""
        import os

        from .dados_exemplo import popular
        from .models import Atelie

        if os.getenv("DADOS_EXEMPLO", "0") != "1":
            click.echo("dados-exemplo: DADOS_EXEMPLO diferente de 1; nada a fazer.")
            return
        nome = (os.getenv("DADOS_EXEMPLO_ATELIE") or "Ateliê Exemplo").strip()
        atelie = Atelie.query.filter_by(nome=nome).first()
        if atelie is None:
            atelie = Atelie(nome=nome, ativo=True, observacoes="Dados fictícios de demonstração")
            db.session.add(atelie)
            db.session.commit()
        with com_atelie(atelie.id):
            click.echo(f"[{nome}] " + popular())

    @app.cli.command("tornar-dono")
    @click.option("--email", prompt="E-mail do usuário")
    def tornar_dono(email):
        """Transforma um usuário existente no dono do sistema (sai do ateliê dele e passa a ver a tela Ateliês)."""
        from .models import Usuario
        from .models.usuario import SUPERADMIN

        usuario = Usuario.query.filter_by(email=email.strip().lower()).first()
        if usuario is None:
            raise click.ClickException("Usuário não encontrado.")
        usuario.perfil = SUPERADMIN
        usuario.atelie_id = None
        db.session.commit()
        click.echo(f"{usuario.email} agora é o dono do sistema. Entre e use Ateliês → Entrar para abrir um ateliê.")

    @app.cli.command("criar-atelie")
    @click.option("--nome", prompt="Nome do ateliê")
    @click.option("--admin-nome", prompt="Nome do administrador do ateliê")
    @click.option("--admin-email", prompt="E-mail do administrador")
    @click.password_option("--admin-senha", prompt="Senha", confirmation_prompt="Confirme a senha")
    def criar_atelie(nome, admin_nome, admin_email, admin_senha):
        """Cria um ateliê com o primeiro administrador (o mesmo que a tela Ateliês → Novo)."""
        from .atelies import criar_atelie_com_admin

        try:
            atelie = criar_atelie_com_admin(nome, admin_nome, admin_email, admin_senha)
        except ValueError as e:
            raise click.ClickException(str(e))
        click.echo(f"Ateliê {atelie.nome} criado (id {atelie.id}).")
