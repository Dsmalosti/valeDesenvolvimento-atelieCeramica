"""Assistente: conversa pelo site (para testar e usar) e webhook do WhatsApp."""
import json
import logging

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from ..assistente import whatsapp
from ..assistente.conversa import ia_ativa, modo, responder
from ..assistente.ferramentas import por_area
from ..extensions import db
from ..models import MensagemAssistente, Usuario
from ..tenancy import com_atelie, sem_filtro

log = logging.getLogger(__name__)

bp = Blueprint("assistente", __name__, url_prefix="/assistente")
bp_whatsapp = Blueprint("whatsapp", __name__, url_prefix="/whatsapp")

SUGESTOES = [
    "novo aluno José Silva, turma terça 19h",
    "hoje vieram Ana e Marcos",
    "quem está devendo?",
    "vendi 2 canecas grandes no pix",
    "chegaram 20 kg de argila branca, paguei 190",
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
        ia=ia_ativa(),
        whatsapp_ativo=bool(current_app.config.get("WHATSAPP_TOKEN")),
    )


@bp.route("/ferramentas")
def ferramentas():
    """Catálogo: o que o assistente sabe fazer, com os campos de cada ferramenta."""
    return render_template("assistente/ferramentas.html", areas=por_area(), modo=modo())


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
        if not msg["id"]:
            continue
        with sem_filtro():
            ja_processada = MensagemAssistente.query.filter_by(externo_id=msg["id"]).first()
        if ja_processada:
            continue  # a Meta reenvia quando demora
        usuario = Usuario.query.filter(
            Usuario.whatsapp.in_(whatsapp.variantes(msg["de"])), Usuario.ativo.is_(True)
        ).first()
        if usuario is None:
            log.info("WhatsApp de número não cadastrado: %s", msg["de"])
            continue
        # o número diz quem é a pessoa; a pessoa diz de qual ateliê são os dados
        if usuario.atelie is None or not usuario.atelie.ativo:
            respostas = ["Este número não está ligado a um ateliê ativo. Use o assistente pelo site."]
        elif not msg["texto"]:
            respostas = ["Por enquanto eu só entendo mensagens de texto."]
        else:
            with com_atelie(usuario.atelie_id):
                respostas = responder(usuario, msg["texto"], canal="whatsapp", externo_id=msg["id"])
        for texto in respostas:
            whatsapp.enviar_texto(
                msg["de"], texto, cfg["WHATSAPP_TOKEN"], cfg.get("WHATSAPP_PHONE_NUMBER_ID"), cfg.get("WHATSAPP_API_VERSION")
            )
    return "", 200
