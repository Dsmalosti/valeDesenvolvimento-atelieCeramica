"""Conversas com o assistente (pelo site ou pelo WhatsApp)."""
import json
from datetime import datetime, timedelta

from ..extensions import db
from .base import AtelieMixin

CANAIS = ["site", "whatsapp"]
VALIDADE_PENDENCIA = timedelta(minutes=15)


class MensagemAssistente(AtelieMixin, db.Model):
    """Histórico da conversa: uma linha por mensagem (do usuário ou do assistente)."""

    __tablename__ = "assistente_mensagens"

    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False, index=True)
    canal = db.Column(db.String(20), nullable=False, default="site")
    autor = db.Column(db.String(10), nullable=False)  # "usuario" ou "bot"
    texto = db.Column(db.Text, nullable=False)
    # id da mensagem no WhatsApp: evita processar duas vezes quando a Meta reenvia
    externo_id = db.Column(db.String(120), unique=True)
    criado_em = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    usuario = db.relationship("Usuario")


class PendenciaAssistente(AtelieMixin, db.Model):
    """Ação que espera o "SIM" do usuário (ou a escolha de uma opção). Uma por usuário."""

    __tablename__ = "assistente_pendencias"

    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False, unique=True)
    tipo = db.Column(db.String(20), nullable=False)  # "confirmar" ou "escolher"
    dados_json = db.Column(db.Text, nullable=False)
    criado_em = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    @property
    def dados(self):
        return json.loads(self.dados_json)

    @dados.setter
    def dados(self, valor):
        self.dados_json = json.dumps(valor, ensure_ascii=False)

    @property
    def expirada(self):
        return datetime.utcnow() - self.criado_em > VALIDADE_PENDENCIA
