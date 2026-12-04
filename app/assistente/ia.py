"""Interpretação com IA (Claude, da Anthropic), usada quando ANTHROPIC_API_KEY estiver configurada.

A IA só LÊ a mensagem e devolve os dados organizados (a mesma "intenção" do interpretador por regras).
Quem grava no banco é o sistema, e só depois do "SIM" do usuário.

Técnica usada: "tool use" (ferramentas). Descrevemos uma ferramenta com campos fixos e obrigamos o
modelo a respondê-la; assim a resposta vem sempre em JSON no formato esperado.
"""
import json
import logging
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation

from .interpretador import ACOES, intencao_vazia

log = logging.getLogger(__name__)

URL_API = "https://api.anthropic.com/v1/messages"

FERRAMENTA = {
    "name": "registrar_intencao",
    "description": "Registra o que o usuário do ateliê quer fazer no estoque de materiais.",
    "input_schema": {
        "type": "object",
        "properties": {
            "acao": {
                "type": "string",
                "enum": ["entrada", "saida", "consultar", "repor", "ajuda", "desconhecido"],
                "description": (
                    "entrada = chegou/comprou material; saida = usou/gastou/perdeu material; "
                    "consultar = quer saber quanto tem; repor = quer saber o que está acabando; "
                    "ajuda = cumprimento ou pergunta sobre o que o assistente faz; "
                    "desconhecido = qualquer outro assunto."
                ),
            },
            "material": {"type": "string", "description": "Nome do material. Use o nome da lista quando for o mesmo."},
            "quantidade": {"type": "number", "description": "Quantidade total (2 sacos de 15 kg = 30)."},
            "unidade": {"type": "string", "enum": ["kg", "g", "L", "ml", "un"]},
            "valor_total": {"type": "number", "description": "Valor total pago pela compra, em reais."},
            "fornecedor": {"type": "string"},
            "a_pagar": {"type": "boolean", "description": "true se a compra ainda não foi paga (boleto, a prazo)."},
        },
        "required": ["acao"],
    },
}

INSTRUCOES = """Você interpreta mensagens curtas, em português do Brasil, enviadas pela equipe de um ateliê de cerâmica
para controlar o estoque de materiais (argilas, esmaltes, óxidos, matérias-primas, embalagens...).
Responda sempre usando a ferramenta registrar_intencao. Não invente dados: deixe de fora o que a mensagem não disser.
Se o material citado for um da lista abaixo (mesmo com outra grafia, plural ou erro de digitação), use exatamente o nome da lista.
Se a mensagem for sobre outro assunto (vendas, alunos, perguntas gerais), use acao "desconhecido".

Materiais cadastrados:
{materiais}"""


def _decimal(valor):
    if valor is None:
        return None
    try:
        return Decimal(str(valor))
    except InvalidOperation:
        return None


def interpretar_com_ia(texto, nomes_materiais, chave, modelo, tempo_limite=15):
    """Devolve a intenção ou None se a IA não responder (aí o sistema usa as regras)."""
    lista = "\n".join(f"- {n}" for n in nomes_materiais[:300]) or "(nenhum material cadastrado ainda)"
    corpo = {
        "model": modelo,
        "max_tokens": 400,
        "system": INSTRUCOES.format(materiais=lista),
        "tools": [FERRAMENTA],
        "tool_choice": {"type": "tool", "name": FERRAMENTA["name"]},
        "messages": [{"role": "user", "content": texto}],
    }
    requisicao = urllib.request.Request(
        URL_API,
        data=json.dumps(corpo).encode("utf-8"),
        headers={
            "x-api-key": chave,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=tempo_limite) as resposta:
            dados = json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        log.warning("IA respondeu com erro %s: %s", e.code, e.read()[:300])
        return None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        log.warning("IA indisponível: %s", e)
        return None
    return converter_resposta(dados)


def converter_resposta(dados):
    """Transforma a resposta da API na intenção usada pelo sistema."""
    for bloco in dados.get("content", []):
        if bloco.get("type") == "tool_use" and bloco.get("name") == FERRAMENTA["name"]:
            entrada = bloco.get("input") or {}
            acao = entrada.get("acao")
            if acao not in ACOES:
                return None
            intencao = intencao_vazia(acao)
            intencao["material"] = (entrada.get("material") or "").strip() or None
            intencao["quantidade"] = _decimal(entrada.get("quantidade"))
            intencao["unidade"] = entrada.get("unidade") if entrada.get("unidade") in ("kg", "g", "L", "ml", "un") else None
            intencao["valor"] = _decimal(entrada.get("valor_total"))
            intencao["fornecedor"] = (entrada.get("fornecedor") or "").strip() or None
            intencao["a_pagar"] = bool(entrada.get("a_pagar"))
            if intencao["quantidade"] is not None and intencao["quantidade"] <= 0:
                intencao["quantidade"] = None
            if intencao["valor"] is not None and intencao["valor"] <= 0:
                intencao["valor"] = None
            return intencao
    return None
