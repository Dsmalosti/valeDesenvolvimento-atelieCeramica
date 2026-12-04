"""Assistente: conversa pelo site (para testar e usar) e webhook do WhatsApp."""
import json
import logging

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from ..assistente import whatsapp
from ..assistente.conversa import modo, responder
from ..extensions import db
from ..models import MensagemAssistente, Usuario

log = logging.getLogger(__name__)

bp = Blueprint("assistente", __name__, url_prefix="/assistente")
bp_whatsapp = Blueprint("whatsapp", __name__, url_prefix="/whatsapp")

SUGESTOES = [
    "chegaram 20 kg de argila branca, paguei 190",
    "usei 2 kg de argila branca",
    "quanto tem de argila?",
    "o que está acabando?",
    "ajuda",
]


def _quer_json():
    return request.headers.get("X-Requested-With") == "fetch"


@bp.route("/")
def conversa():
    mensagens = (
        MensagemAssistente.query.filter_by(usuario_id=current_user.id)
        .order_by(MensagemAssistente.criado_em.desc(), MensagemAssistente.id.desc())
        .limit(60)
        .all()
    )
    return render_template(
        "assistente/conversa.html",
        mensagens=list(reversed(mensagens)),
        sugestoes=SUGESTOES,
        modo=modo(),
        whatsapp_ativo=bool(current_app.config.get("WHATSAPP_TOKEN")),
    )


@bp.route("/mensagem", methods=["POST"])
def mensagem():
    respostas = responder(current_user, request.form.get("texto"), canal="site")
    if _quer_json():
        return jsonify({"respostas": respostas})
    return redirect(url_for("assistente.conversa"))


@bp.route("/limpar", methods=["POST"])
def limpar():
    MensagemAssistente.query.filter_by(usuario_id=current_user.id).delete()
    db.session.commit()
    return redirect(url_for("assistente.conversa"))


# ---------- WhatsApp ----------
# Rota pública (a Meta não faz login) e sem CSRF: a segurança é a assinatura X-Hub-Signature-256.

@bp_whatsapp.route("/webhook", methods=["GET", "POST"])
def webhook():
    cfg = current_app.config
    if not cfg.get("WHATSAPP_TOKEN"):
        abort(404)

    if request.method == "GET":
        # verificação feita uma vez pela Meta ao cadastrar o webhook
        if (
            request.args.get("hub.mode") == "subscribe"
            and cfg.get("WHATSAPP_VERIFY_TOKEN")
            and request.args.get("hub.verify_token") == cfg["WHATSAPP_VERIFY_TOKEN"]
        ):
            return request.args.get("hub.challenge", ""), 200
        abort(403)

    corpo = request.get_data()
    if not whatsapp.assinatura_valida(corpo, request.headers.get("X-Hub-Signature-256"), cfg.get("WHATSAPP_APP_SECRET")):
        log.warning("Webhook do WhatsApp com assinatura inválida")
        abort(403)

    try:
        payload = json.loads(corpo or b"{}")
    except ValueError:
        return "", 200

    for msg in whatsapp.extrair_mensagens(payload):
        if not msg["id"] or MensagemAssistente.query.filter_by(externo_id=msg["id"]).first():
            continue  # já processada (a Meta reenvia quando demora)
        usuario = Usuario.query.filter(
            Usuario.whatsapp.in_(whatsapp.variantes(msg["de"])), Usuario.ativo.is_(True)
        ).first()
        if usuario is None:
            log.info("WhatsApp de número não cadastrado: %s", msg["de"])
            continue
        if not msg["texto"]:
            respostas = ["Por enquanto eu só entendo mensagens de texto."]
        else:
            respostas = responder(usuario, msg["texto"], canal="whatsapp", externo_id=msg["id"])
        for texto in respostas:
            whatsapp.enviar_texto(
                msg["de"], texto, cfg["WHATSAPP_TOKEN"], cfg.get("WHATSAPP_PHONE_NUMBER_ID"), cfg.get("WHATSAPP_API_VERSION")
            )
    return "", 200
