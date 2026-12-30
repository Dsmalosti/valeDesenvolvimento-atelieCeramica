import os
from flask import Flask

from config import CHAVE_PADRAO, EM_PRODUCAO, Config

from .extensions import db, migrate
from .seguranca import registrar_comandos_deploy, registrar_seguranca
from .utils import registrar_filtros


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    _conferir_chave_secreta(app)

    if app.config.get("ATRAS_DE_PROXY"):
        # no Render o acesso chega por um proxy HTTPS: assim o Flask enxerga o https e o IP corretos
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db)

    # importa os models para o Flask-Migrate enxergar as tabelas
    from . import models  # noqa: F401
    from . import tenancy  # noqa: F401  (liga o filtro automático por ateliê)

    from .routes import registrar_blueprints

    registrar_seguranca(app)
    registrar_comandos_deploy(app)
    registrar_blueprints(app)
    registrar_filtros(app)

    temas = {"pine", "verde-dourado", "verde-branco", "terracota", "argila-azul"}
    tema = app.config.get("TEMA", "verde-branco")
    if tema not in temas:
        app.logger.warning("TEMA=%s não existe; usando 'verde-branco'. Opções: %s", tema, ", ".join(sorted(temas)))
        tema = "verde-branco"

    # logo do tema (img/marca-<tema>.svg), se existir; senão o padrão img/marca.svg
    marca = f"img/marca-{tema}.svg"
    if not os.path.exists(os.path.join(app.static_folder, marca)):
        marca = "img/marca.svg"

    @app.context_processor
    def dados_do_sistema():
        return {"nome_sistema": app.config["NOME_SISTEMA"], "tema": tema, "marca": marca}

    return app


def _conferir_chave_secreta(app):
    """Com a chave padrão, qualquer um conseguiria forjar o cookie de login e entrar como outra pessoa."""
    chave = app.config.get("SECRET_KEY") or ""
    if chave != CHAVE_PADRAO and len(chave) >= 16:
        return
    if EM_PRODUCAO and not app.config.get("TESTING"):
        raise RuntimeError("Configure a variável SECRET_KEY (longa e aleatória) antes de colocar o sistema no ar.")
    app.logger.warning("SECRET_KEY padrão ou curta: só serve no seu computador. Em produção, configure uma chave forte.")
