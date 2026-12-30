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
    # O SQLAlchemy 2.1 passou a usar o driver "psycopg" (versão 3) quando a URL é só "postgresql://".
    # O projeto instala o psycopg2 (requirements.txt), então dizemos o driver de forma explícita.
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


CHAVE_PADRAO = "troque-esta-chave-em-producao"
EM_PRODUCAO = bool(os.getenv("RENDER")) or os.getenv("PRODUCAO") == "1"


class Config:
    # nome do sistema (aparece no menu, no login, no título das abas e no ícone do celular)
    NOME_SISTEMA = os.getenv("NOME_SISTEMA", "Domus Argillae")

    # cores do sistema: um dos arquivos de app/static/css/temas/ ("verde-branco", "pine", "verde-dourado", "terracota" ou "argila-azul")
    TEMA = os.getenv("TEMA", "verde-branco")

    # "Criar conta" na tela de login: um ateliê novo se cadastra sozinho (CADASTRO_ABERTO=0 desliga)
    CADASTRO_ABERTO = os.getenv("CADASTRO_ABERTO", "1") != "0"

    # assina o cookie de login: em produção precisa ser secreta e longa (no Render é gerada sozinha)
    SECRET_KEY = os.getenv("SECRET_KEY", CHAVE_PADRAO)
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # cookies de sessão/login: HttpOnly (o JavaScript da página não lê, nem um script malicioso)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # só trafegam por HTTPS: ligado sozinho em produção (Render) ou com COOKIE_SEGURO=1
    SESSION_COOKIE_SECURE = os.getenv("COOKIE_SEGURO") == "1" or EM_PRODUCAO
    ATRAS_DE_PROXY = os.getenv("ATRAS_DE_PROXY") == "1" or bool(os.getenv("RENDER"))
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
    # sem "Manter conectado", sai sozinho depois desse tempo parado (computador compartilhado no ateliê)
    MINUTOS_INATIVIDADE = int(os.getenv("MINUTOS_INATIVIDADE", "120"))
    # senha errada: depois de 5 tentativas o login fica bloqueado por 15 minutos
    LOGIN_TENTATIVAS = 5
    LOGIN_BLOQUEIO_MINUTOS = 15

    # ---------- painel central da Vale ----------
    # chave compartilhada com painel-administrativo.valesolucoestec.com.br (mínimo 32 caracteres).
    # Vazia = API do painel desligada. Veja docs/PAINEL_CENTRAL.md
    PAINEL_CENTRAL_CHAVE = os.getenv("PAINEL_CENTRAL_CHAVE", "")

    # ---------- assistente ----------
    # Sem IA, o assistente entende frases diretas por regras (de graça).
    # Com IA, entende frases soltas. Escolha o provedor (veja docs/ASSISTENTE.md):
    #   claude | gemini | groq | openrouter | deepseek | ollama | openai | nenhum
    IA_PROVEDOR = os.getenv("IA_PROVEDOR")
    IA_CHAVE = os.getenv("IA_CHAVE")      # chave do provedor escolhido (ou use a variável própria dele)
    IA_MODELO = os.getenv("IA_MODELO")    # vazio = modelo padrão do provedor
    IA_URL = os.getenv("IA_URL")          # só para endereço diferente do padrão (ex.: Ollama em outro PC)
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
    ASSISTENTE_MODELO = os.getenv("ASSISTENTE_MODELO")  # nome antigo de IA_MODELO (Claude)
    # WhatsApp Cloud API (Meta). Sem WHATSAPP_TOKEN o webhook fica desligado.
    WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
    WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN")
    WHATSAPP_APP_SECRET = os.getenv("WHATSAPP_APP_SECRET")
    WHATSAPP_API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v23.0")
