import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _database_url():
    url = os.getenv("DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'atelie.db')}")
    # Render/Heroku entregam "postgres://", o SQLAlchemy espera "postgresql://"
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    # nome do sistema (aparece no menu, no login, no título das abas e no ícone do celular)
    NOME_SISTEMA = os.getenv("NOME_SISTEMA", "Creare")

    # cores do sistema: um dos arquivos de app/static/css/temas/ ("verde-branco", "pine" ou "verde-dourado")
    TEMA = os.getenv("TEMA", "verde-branco")

    SECRET_KEY = os.getenv("SECRET_KEY", "troque-esta-chave-em-producao")
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # cookies de sessão/login
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # em produção (HTTPS) coloque COOKIE_SEGURO=1 no .env
    SESSION_COOKIE_SECURE = os.getenv("COOKIE_SEGURO") == "1"
    ATRAS_DE_PROXY = os.getenv("ATRAS_DE_PROXY") == "1" or bool(os.getenv("RENDER"))
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
