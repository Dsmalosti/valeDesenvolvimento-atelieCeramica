"""Recebe a mensagem do usuário (site ou WhatsApp), decide o que fazer e devolve as respostas."""
import logging
from datetime import datetime
from decimal import Decimal

from flask import current_app

from ..extensions import db
from ..models import Material, MensagemAssistente, PendenciaAssistente
from . import acoes
from .ia import interpretar_com_ia
from .interpretador import interpretar

log = logging.getLogger(__name__)

TAMANHO_MAXIMO = 1000
ACOES_SEM_IA = {"confirmar", "cancelar", "escolha"}


def modo():
    """'ia' quando há chave da Anthropic configurada; senão 'regras'."""
    return "ia" if current_app.config.get("ANTHROPIC_API_KEY") else "regras"


def _interpretar(texto):
    pelas_regras = interpretar(texto)
    if pelas_regras["acao"] in ACOES_SEM_IA or modo() != "ia":
        return pelas_regras
    nomes = [n for (n,) in db.session.query(Material.nome).order_by(Material.nome).all()]
    pela_ia = interpretar_com_ia(
        texto, nomes, current_app.config["ANTHROPIC_API_KEY"], current_app.config["ASSISTENTE_MODELO"]
    )
    return pela_ia or pelas_regras


def _serializar(intencao):
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in intencao.items()}


def _desserializar(dados):
    intencao = dict(dados)
    for campo in ("quantidade", "valor"):
        if intencao.get(campo) is not None:
            intencao[campo] = Decimal(intencao[campo])
    return intencao


def _pendencia(usuario):
    """Devolve (pendência válida ou None, True se havia uma que expirou)."""
    pendencia = PendenciaAssistente.query.filter_by(usuario_id=usuario.id).first()
    if pendencia and pendencia.expirada:
        db.session.delete(pendencia)
        db.session.flush()
        return None, True
    return pendencia, False


def _guardar_pendencia(usuario, tipo, dados):
    pendencia = PendenciaAssistente.query.filter_by(usuario_id=usuario.id).first()
    if pendencia is None:
        pendencia = PendenciaAssistente(usuario_id=usuario.id)
        db.session.add(pendencia)
    pendencia.tipo = tipo
    pendencia.dados = dados
    pendencia.criado_em = datetime.utcnow()


def _apagar_pendencia(pendencia):
    if pendencia is not None:
        db.session.delete(pendencia)


def _tratar_plano(resultado, usuario, intencao):
    """Guarda a pendência certa para o resultado de planejar_movimento e devolve o texto."""
    if resultado["tipo"] == "confirmar":
        _guardar_pendencia(usuario, "confirmar", resultado["plano"])
    elif resultado["tipo"] == "escolher":
        _guardar_pendencia(usuario, "escolher", {"intencao": _serializar(intencao), "opcoes": resultado["opcoes"]})
    else:
        _apagar_pendencia(PendenciaAssistente.query.filter_by(usuario_id=usuario.id).first())
    return resultado["texto"]


def _decidir(usuario, texto):
    intencao = _interpretar(texto)
    acao = intencao["acao"]
    pendencia, expirou = _pendencia(usuario)

    if acao == "confirmar":
        if expirou:
            return "Essa confirmação expirou (vale por 15 minutos) e nada foi alterado. Mande a mensagem de novo."
        if pendencia is None or pendencia.tipo != "confirmar":
            return "Não tenho nada esperando confirmação. Mande o que chegou ou saiu do estoque."
        resposta = acoes.executar(pendencia.dados, usuario)
        _apagar_pendencia(pendencia)
        return resposta

    if acao == "cancelar":
        if pendencia is None:
            return "Tudo bem. Não havia nada pendente."
        _apagar_pendencia(pendencia)
        return "Cancelado. Nada foi alterado."

    if acao == "escolha":
        if pendencia is None or pendencia.tipo != "escolher":
            return "Não entendi esse número. Mande, por exemplo: _chegaram 20 kg de argila branca_."
        dados = pendencia.dados
        indice = intencao["escolha"] - 1
        if not 0 <= indice < len(dados["opcoes"]):
            return f"Escolha um número de 1 a {len(dados['opcoes'])}."
        anterior = _desserializar(dados["intencao"])
        opcao = dados["opcoes"][indice]
        if opcao == acoes.NOVO:
            resultado = acoes.planejar_movimento(anterior, usuario, forcar_novo=True)
        else:
            material = db.session.get(Material, opcao)
            if material is None:
                _apagar_pendencia(pendencia)
                return "Esse material não existe mais. Mande a mensagem de novo."
            resultado = acoes.planejar_movimento(anterior, usuario, material=material)
        return _tratar_plano(resultado, usuario, anterior)

    if acao in ("entrada", "saida"):
        return _tratar_plano(acoes.planejar_movimento(intencao, usuario), usuario, intencao)

    if acao == "consultar":
        return acoes.consultar(intencao)
    if acao == "repor":
        return acoes.repor()
    if acao == "ajuda":
        return acoes.AJUDA
    return (
        "Ainda não sei fazer isso. Por enquanto eu cuido do estoque de materiais.\n"
        "Mande _ajuda_ para ver exemplos."
    )


def responder(usuario, texto, canal="site", externo_id=None):
    """Registra a mensagem, responde e devolve a lista de textos de resposta."""
    texto = (texto or "").strip()[:TAMANHO_MAXIMO]
    if not texto:
        return []
    db.session.add(MensagemAssistente(usuario_id=usuario.id, canal=canal, autor="usuario", texto=texto, externo_id=externo_id))
    try:
        resposta = _decidir(usuario, texto)
        db.session.add(MensagemAssistente(usuario_id=usuario.id, canal=canal, autor="bot", texto=resposta))
        db.session.commit()
    except Exception:
        db.session.rollback()
        log.exception("Erro no assistente")
        resposta = "Desculpe, deu um erro aqui e nada foi alterado. Tente de novo em instantes."
        db.session.add(MensagemAssistente(usuario_id=usuario.id, canal=canal, autor="usuario", texto=texto, externo_id=externo_id))
        db.session.add(MensagemAssistente(usuario_id=usuario.id, canal=canal, autor="bot", texto=resposta))
        db.session.commit()
    return [resposta]
