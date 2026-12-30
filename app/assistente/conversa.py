"""Recebe a mensagem do usuário (site ou WhatsApp), decide o que fazer e devolve as respostas.

Fluxo:
1. "sim", "não" ou um número respondem a uma pendência (confirmação ou escolha), sem gastar IA.
2. Com IA configurada (IA_PROVEDOR no .env): a IA escolhe a ferramenta do catálogo e preenche os campos.
3. Sem IA, ou se ela falhar (sem crédito, limite do plano grátis, fora do ar): o "cérebro próprio"
   (regras.py) entende as frases diretas, para todas as ferramentas.
4. Ações passam por preparar() → resumo → SIM → executar(). Consultas respondem na hora.
"""
import logging
from datetime import datetime

from flask import current_app

from ..extensions import db
from ..models import Aluno, Material, MensagemAssistente, PendenciaAssistente, Produto
from .datas import descrever, hoje
from .ferramentas import REGISTRO, disponiveis
from .ia import configuracao, conversar, montar_historico
from .interpretador import interpretar
from .materiais import encontrar_material
from .regras import EXEMPLOS, entender

log = logging.getLogger(__name__)

TAMANHO_MAXIMO = 1000
MENSAGENS_DE_CONTEXTO = 12

AJUDA = """Oi! Eu ajudo com alunos, presença, mensalidades, vendas, estoque e despesas. Por exemplo:

{exemplos}

Antes de mudar qualquer coisa eu mostro o resumo e espero o seu *SIM*."""

NAO_ENTENDI = """Não entendi esse pedido. Tente escrever de um jeito mais direto, por exemplo:

{exemplos}"""

NAO_ENTENDI_IA_FORA = ("A IA não respondeu agora (sem crédito, limite do plano grátis ou conexão) "
                       "e eu não entendi pelo modo simples. Tente de um jeito mais direto, por exemplo:\n\n{exemplos}")


def ia_ativa():
    """Configuração do provedor de IA (dict) ou None quando o assistente está só com as regras."""
    return configuracao(current_app.config)


def modo():
    """'ia' quando há um provedor de IA configurado; senão 'regras'."""
    return "ia" if ia_ativa() else "regras"


# ---------- pendências (o que espera SIM/NÃO ou um número) ----------

def _pendencia(usuario):
    """Devolve (pendência válida ou None, True se havia uma que expirou)."""
    pendencia = PendenciaAssistente.query.filter_by(usuario_id=usuario.id).first()
    if pendencia and pendencia.expirada:
        db.session.delete(pendencia)
        db.session.flush()
        return None, True
    return pendencia, False


def _guardar_pendencia(usuario, tipo, dados):
    from ..tenancy import atelie_atual, sem_filtro

    # uma pendência por usuário: o dono do sistema pode ter deixado uma em outro ateliê; ela é substituída
    with sem_filtro():
        pendencia = PendenciaAssistente.query.filter_by(usuario_id=usuario.id).first()
    if pendencia is None:
        pendencia = PendenciaAssistente(usuario_id=usuario.id)
        db.session.add(pendencia)
    pendencia.atelie_id = atelie_atual()
    pendencia.tipo = tipo
    pendencia.dados = dados
    pendencia.criado_em = datetime.utcnow()


def _apagar_pendencia(usuario):
    pendencia = PendenciaAssistente.query.filter_by(usuario_id=usuario.id).first()
    if pendencia is not None:
        db.session.delete(pendencia)


def _tratar_resultado(resultado, usuario):
    """Resultado de preparar(): guarda a pendência certa e devolve o texto."""
    if resultado["tipo"] == "confirmar":
        _guardar_pendencia(usuario, "confirmar", resultado["plano"])
    elif resultado["tipo"] == "escolher":
        _guardar_pendencia(usuario, "escolher", resultado["pendencia"])
    else:
        _apagar_pendencia(usuario)
    return resultado["texto"]


def _usar_ferramenta(nome, dados, usuario):
    """Roda uma ferramenta: consulta responde; ação devolve o resumo para confirmar."""
    ferramenta = REGISTRO.get(nome)
    if ferramenta is None:
        return "Ainda não sei fazer isso."
    if not ferramenta.pode_usar(usuario):
        return f"*{ferramenta.titulo}* é só para administradores."
    dados = dict(dados or {})
    try:
        if ferramenta.tipo == "consulta":
            return ferramenta.executar(dados, usuario)
        return _tratar_resultado(ferramenta.preparar(dados, usuario), usuario)
    except ValueError as e:
        return str(e)


def _responder_pendencia(acao, numero_escolhido, pendencia, expirou, usuario):
    if acao == "confirmar":
        if expirou:
            return "Essa confirmação expirou (vale por 15 minutos) e nada foi alterado. Mande o pedido de novo."
        if pendencia is None or pendencia.tipo != "confirmar":
            return "Não tenho nada esperando confirmação."
        plano = pendencia.dados
        db.session.delete(pendencia)
        ferramenta = REGISTRO.get(plano.get("ferramenta"))
        if ferramenta is None or not ferramenta.pode_usar(usuario):
            return "Não consegui fazer isso. Nada foi alterado."
        return ferramenta.executar(plano["dados"], usuario)

    if acao == "cancelar":
        if pendencia is None:
            return "Tudo bem. Não havia nada pendente."
        db.session.delete(pendencia)
        return "Cancelado. Nada foi alterado."

    # escolha de uma opção numerada
    if pendencia is None or pendencia.tipo != "escolher":
        return "Não entendi esse número."
    dados = pendencia.dados
    indice = numero_escolhido - 1
    if not 0 <= indice < len(dados["opcoes"]):
        return f"Escolha um número de 1 a {len(dados['opcoes'])}."
    novos_dados = dict(dados["dados"])
    novos_dados.update(dados["opcoes"][indice])
    return _usar_ferramenta(dados["ferramenta"], novos_dados, usuario)


# ---------- com IA ----------

def _lista(nomes, limite=150):
    nomes = [n for n in nomes if n]
    if not nomes:
        return "(nenhum)"
    texto = ", ".join(nomes[:limite])
    return texto + (f" ... (+{len(nomes) - limite})" if len(nomes) > limite else "")


def _instrucoes(usuario):
    alunos = [n for (n,) in db.session.query(Aluno.nome).filter(Aluno.ativo.is_(True)).order_by(Aluno.nome)]
    turmas = sorted({t for (t,) in db.session.query(Aluno.turma).filter(Aluno.ativo.is_(True)) if t})
    produtos = [n for (n,) in db.session.query(Produto.nome).filter(Produto.ativo.is_(True)).order_by(Produto.nome)]
    materiais = [n for (n,) in db.session.query(Material.nome).order_by(Material.nome)]
    perfil = "administrador" if usuario.is_admin else "equipe"
    restricao = "" if usuario.is_admin else (
        "\n- Este usuário é da equipe: lançar despesas e ver o financeiro são só para administradores."
    )
    from ..models import Atelie
    from ..tenancy import atelie_atual

    atelie = db.session.get(Atelie, atelie_atual()) if atelie_atual() else None
    nome_atelie = f" do ateliê {atelie.nome}" if atelie else ""
    return f"""Você é o assistente do {current_app.config.get('NOME_SISTEMA', 'Domus Argillae')}{nome_atelie}, sistema de gestão de um ateliê de cerâmica \
(escola de cerâmica com alunos e turmas, venda de peças, estoque de materiais e financeiro).
Hoje é {descrever(hoje())}. Você está falando com {usuario.nome} ({perfil}).

Regras:
- Para qualquer pedido que uma ferramenta resolve, chame a ferramenta. Nunca diga que fez algo sem chamar a ferramenta.
- Ações (cadastrar, registrar, lançar, receber, dar entrada/baixa) não são gravadas na hora: o sistema mostra um resumo \
e o usuário confirma com SIM. Não peça confirmação você mesmo: chame a ferramenta direto.
- Se faltar um campo obrigatório, faça uma pergunta curta. Não invente nomes, valores, datas ou preços.
- Converta datas faladas ("ontem", "terça passada", "dia 15") para AAAA-MM-DD a partir de hoje.
- Uma ação por vez. Se pedirem várias, chame a primeira; as outras podem ser pedidas depois do SIM.
- Responda em português do Brasil, curto, como no WhatsApp: use *negrito* com asteriscos; sem títulos, tabelas ou markdown.
- Você só ajuda com o ateliê. Para outros assuntos, diga com educação que só cuida do ateliê.
- O que não está nas ferramentas (excluir registros, editar cadastros, configurações) deve ser feito pelo site.{restricao}

Cadastros atuais (use estes nomes quando forem os mesmos):
Alunos ativos: {_lista(alunos)}
Turmas: {_lista(turmas)}
Peças do catálogo: {_lista(produtos)}
Materiais do estoque: {_lista(materiais)}"""


def _com_ia(usuario, ia):
    """Devolve o texto da resposta, ou None se a IA não respondeu (aí usamos as regras)."""
    recentes = (MensagemAssistente.query.filter_by(usuario_id=usuario.id)
                .order_by(MensagemAssistente.criado_em.desc(), MensagemAssistente.id.desc())
                .limit(MENSAGENS_DE_CONTEXTO).all())
    historico = montar_historico([(m.autor, m.texto) for m in reversed(recentes)])
    if not historico:
        return None
    ferramentas = [f.schema() for f in disponiveis(usuario)]
    blocos = conversar(ia, historico, ferramentas, _instrucoes(usuario))
    if blocos is None:
        return None

    textos, respostas, acao_feita = [], [], False
    for bloco in blocos:
        if bloco.get("type") == "text" and bloco.get("text", "").strip():
            textos.append(bloco["text"].strip())
        elif bloco.get("type") == "tool_use":
            ferramenta = REGISTRO.get(bloco.get("name"))
            if ferramenta and ferramenta.tipo == "acao":
                if acao_feita:
                    respostas.append("(Faço uma coisa de cada vez: depois do SIM, mande o próximo pedido.)")
                    continue
                acao_feita = True
            respostas.append(_usar_ferramenta(bloco.get("name"), bloco.get("input"), usuario))
    if respostas:
        return "\n\n".join(respostas)  # o texto das ferramentas já explica; ignoramos o "vou fazer..." da IA
    return "\n\n".join(textos) or "Não entendi. Pode explicar de outro jeito?"


# ---------- sem IA (regras) ----------

def _com_regras(usuario, texto, ia_falhou=False):
    if interpretar(texto)["acao"] == "ajuda":
        return AJUDA.format(exemplos=EXEMPLOS)
    entendido = entender(texto)
    if entendido and entendido[0] == "consultar_estoque" and entendido[1].get("material"):
        # "qual a capital da França?" vira consulta de estoque pelas regras; só vale se o material existe
        if not encontrar_material(entendido[1]["material"], Material.query.all()):
            entendido = None
    if entendido is None:
        if encontrar_material(texto, Material.query.all()):
            return _usar_ferramenta("consultar_estoque", {"material": texto}, usuario)
        modelo = NAO_ENTENDI_IA_FORA if ia_falhou else NAO_ENTENDI
        return modelo.format(exemplos=EXEMPLOS)
    return _usar_ferramenta(entendido[0], entendido[1], usuario)


def _decidir(usuario, texto):
    regras = interpretar(texto)
    pendencia, expirou = _pendencia(usuario)
    ia = ia_ativa()

    if regras["acao"] in ("confirmar", "cancelar", "escolha"):
        # sem pendência e com IA, "sim"/"2" pode ser resposta a uma pergunta da IA
        if pendencia is not None or expirou or ia is None:
            return _responder_pendencia(regras["acao"], regras.get("escolha"), pendencia, expirou, usuario)

    if ia is not None:
        resposta = _com_ia(usuario, ia)
        if resposta is not None:
            return resposta
        log.warning("IA (%s) não respondeu; usando as regras", ia["provedor"])
        return _com_regras(usuario, texto, ia_falhou=True)
    return _com_regras(usuario, texto)


def responder(usuario, texto, canal="site", externo_id=None):
    """Registra a mensagem, responde e devolve a lista de textos de resposta."""
    texto = (texto or "").strip()[:TAMANHO_MAXIMO]
    if not texto:
        return []
    db.session.add(MensagemAssistente(usuario_id=usuario.id, canal=canal, autor="usuario", texto=texto, externo_id=externo_id))
    try:
        db.session.flush()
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
