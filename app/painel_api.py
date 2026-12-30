"""API do painel central da Vale (painel-administrativo.valesolucoestec.com.br).

O painel central não tem acesso ao banco deste sistema: ele só chama estas rotas. Cada chamada vem
assinada com a chave PAINEL_CENTRAL_CHAVE (a mesma configurada no painel). Sem a chave configurada,
a API fica desligada (responde 404, como se não existisse).

Como a assinatura funciona (o contrato completo está em docs/PAINEL_CENTRAL.md):
    X-Painel-Data:       horário da chamada em segundos (unix); vale por 5 minutos
    X-Painel-Assinatura: HMAC-SHA256(chave, MÉTODO \n caminho \n data \n corpo) em hexadecimal

A chave nunca trafega: quem interceptar uma chamada não consegue montar outra.
"""
import hashlib
import hmac
import os
import time
from datetime import datetime, timedelta

from flask import Blueprint, abort, current_app, jsonify, request
from sqlalchemy import func, select, text

from .extensions import db
from .tenancy import sem_filtro

bp = Blueprint("painel_api", __name__, url_prefix="/api/painel")

VALIDADE_SEGUNDOS = 300


def assinatura(chave, metodo, caminho, data, corpo=b""):
    """Mesma conta feita pelo painel central."""
    if isinstance(corpo, str):
        corpo = corpo.encode()
    mensagem = f"{metodo.upper()}\n{caminho}\n{data}\n".encode() + (corpo or b"")
    return hmac.new(chave.encode(), mensagem, hashlib.sha256).hexdigest()


def _caminho_assinado():
    caminho = request.path
    if request.query_string:
        caminho += "?" + request.query_string.decode()
    return caminho


@bp.before_request
def _conferir_assinatura():
    chave = current_app.config.get("PAINEL_CENTRAL_CHAVE") or ""
    if len(chave) < 32:
        abort(404)  # API desligada (ou chave fraca demais para valer)
    data = request.headers.get("X-Painel-Data", "")
    enviada = request.headers.get("X-Painel-Assinatura", "")
    try:
        atraso = abs(time.time() - int(data))
    except ValueError:
        atraso = None
    if atraso is None or atraso > VALIDADE_SEGUNDOS or not enviada:
        return _erro("Assinatura ausente ou vencida.", 401)
    esperada = assinatura(chave, request.method, _caminho_assinado(), data, request.get_data())
    if not hmac.compare_digest(esperada, enviada):
        current_app.logger.warning("painel_api: assinatura inválida vinda de %s", request.remote_addr)
        return _erro("Assinatura inválida.", 401)
    return None


@bp.after_request
def _sem_cache(resposta):
    resposta.headers["Cache-Control"] = "no-store"
    return resposta


def _erro(mensagem, codigo):
    return jsonify({"ok": False, "erro": mensagem}), codigo


def _data(valor):
    return valor.isoformat(timespec="minutes") if valor else None


# ---------- rotas ----------

@bp.get("/status")
def status():
    try:
        db.session.execute(text("SELECT 1"))
        banco = "ok"
    except Exception:  # noqa: BLE001
        banco = "erro"
    commit = os.getenv("RENDER_GIT_COMMIT", "")
    return jsonify({
        "ok": banco == "ok",
        "sistema": current_app.config.get("NOME_SISTEMA", "Domus Argillae"),
        "versao": commit[:7] or "local",
        "banco": banco,
        "horario": datetime.utcnow().isoformat(timespec="seconds") + "Z",
    })


@bp.get("/numeros")
def numeros():
    from .models import Aluno, Atelie, Usuario, Venda

    agora = datetime.utcnow()
    with sem_filtro():
        total = db.session.scalar(select(func.count(Atelie.id))) or 0
        ativos = db.session.scalar(select(func.count(Atelie.id)).where(Atelie.ativo.is_(True))) or 0
        novos = db.session.scalar(
            select(func.count(Atelie.id)).where(Atelie.criado_em >= agora - timedelta(days=30))) or 0
        usuarios = db.session.scalar(
            select(func.count(Usuario.id)).where(Usuario.ativo.is_(True), Usuario.atelie_id.is_not(None))) or 0
        acessos = db.session.scalar(
            select(func.count(Usuario.id)).where(Usuario.ultimo_acesso >= agora - timedelta(days=7),
                                                 Usuario.atelie_id.is_not(None))) or 0
        alunos = db.session.scalar(select(func.count(Aluno.id)).where(Aluno.ativo.is_(True))) or 0
        vendas = db.session.scalar(
            select(func.count(Venda.id)).where(Venda.data >= (agora - timedelta(days=30)).date())) or 0
    return jsonify({
        "ok": True,
        "cartoes": [
            {"rotulo": "Ateliês ativos", "valor": ativos},
            {"rotulo": "Ateliês bloqueados", "valor": total - ativos},
            {"rotulo": "Novos (30 dias)", "valor": novos},
            {"rotulo": "Usuários ativos", "valor": usuarios},
            {"rotulo": "Entraram (7 dias)", "valor": acessos},
            {"rotulo": "Alunos ativos", "valor": alunos},
            {"rotulo": "Vendas (30 dias)", "valor": vendas},
        ],
    })


def _cliente_json(atelie, usuarios=0, alunos=0, ultimo_acesso=None):
    return {
        "id": atelie.id,
        "nome": atelie.nome,
        "ativo": bool(atelie.ativo),
        "responsavel": atelie.responsavel,
        "email": atelie.email,
        "telefone": atelie.telefone,
        "criado_em": _data(atelie.criado_em),
        "detalhes": {
            "Usuários": usuarios,
            "Alunos ativos": alunos,
            "Último acesso": _data(ultimo_acesso) or "nunca",
        },
    }


@bp.get("/clientes")
def clientes():
    from .models import Aluno, Atelie, Usuario

    with sem_filtro():
        atelies = db.session.scalars(select(Atelie).order_by(Atelie.nome)).all()
        por_usuarios = dict(db.session.execute(
            select(Usuario.atelie_id, func.count(Usuario.id)).where(Usuario.ativo.is_(True))
            .group_by(Usuario.atelie_id)).all())
        por_acesso = dict(db.session.execute(
            select(Usuario.atelie_id, func.max(Usuario.ultimo_acesso)).group_by(Usuario.atelie_id)).all())
        por_alunos = dict(db.session.execute(
            select(Aluno.atelie_id, func.count(Aluno.id)).where(Aluno.ativo.is_(True))
            .group_by(Aluno.atelie_id)).all())
    return jsonify({
        "ok": True,
        "rotulo_cliente": "Ateliê",
        "clientes": [
            _cliente_json(a, por_usuarios.get(a.id, 0), por_alunos.get(a.id, 0), por_acesso.get(a.id))
            for a in atelies
        ],
    })


def _mudar_situacao(cliente_id, ativo):
    from .models import Atelie

    with sem_filtro():
        atelie = db.session.get(Atelie, cliente_id)
        if atelie is None:
            return _erro("Cliente não encontrado.", 404)
        atelie.ativo = ativo
        db.session.commit()
        current_app.logger.info("painel_api: ateliê %s %s pelo painel central", atelie.id,
                                "ativado" if ativo else "bloqueado")
        return jsonify({"ok": True, "cliente": _cliente_json(atelie)})


@bp.post("/clientes/<int:cliente_id>/bloquear")
def bloquear(cliente_id):
    # os usuários do ateliê saem na próxima tela que abrirem (seguranca._definir_atelie)
    return _mudar_situacao(cliente_id, False)


@bp.post("/clientes/<int:cliente_id>/ativar")
def ativar(cliente_id):
    return _mudar_situacao(cliente_id, True)
