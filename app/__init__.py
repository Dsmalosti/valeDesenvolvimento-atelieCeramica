from flask import Flask

from config import Config

from .extensions import db, migrate
from .seguranca import registrar_comandos_deploy, registrar_seguranca
from .utils import registrar_filtros


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    if app.config.get("ATRAS_DE_PROXY"):
        # no Render o acesso chega por um proxy HTTPS: assim o Flask enxerga o https e o IP corretos
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db)

    # importa os models para o Flask-Migrate enxergar as tabelas
    from . import models  # noqa: F401

    from .routes import registrar_blueprints

    registrar_seguranca(app)
    registrar_comandos_deploy(app)
    registrar_blueprints(app)
    registrar_filtros(app)

    temas = {"pine", "verde-dourado", "verde-branco"}
    tema = app.config.get("TEMA", "verde-branco")
    if tema not in temas:
        app.logger.warning("TEMA=%s não existe; usando 'verde-branco'. Opções: %s", tema, ", ".join(sorted(temas)))
        tema = "verde-branco"

    @app.context_processor
    def dados_do_sistema():
        return {"nome_sistema": app.config["NOME_SISTEMA"], "tema": tema}

    return app
