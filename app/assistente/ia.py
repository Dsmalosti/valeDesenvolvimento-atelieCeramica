"""Conversa com uma IA externa usando "ferramentas" (tool use / function calling).

Provedores aceitos (escolha no .env com IA_PROVEDOR):
    claude      Anthropic (formato próprio)
    gemini      Google Gemini      ┐
    groq        Groq               │
    openrouter  OpenRouter         │ todos usam o formato "compatível com OpenAI",
    deepseek    DeepSeek           │ então um único adaptador serve para eles
    ollama      Ollama (local)     │
    openai      OpenAI             ┘

A IA recebe as instruções, o histórico recente e o catálogo de ferramentas, e responde com texto
e/ou com o pedido de usar uma ferramenta. As respostas de todos os provedores são convertidas para
o mesmo formato: [{"type": "text", "text": ...}, {"type": "tool_use", "name": ..., "input": {...}}].
Quem executa a ferramenta é o sistema; ações só são gravadas depois do SIM do usuário.
"""
import json
import logging
import os
import urllib.error
import urllib.request
from copy import deepcopy

log = logging.getLogger(__name__)

# endereço, modelo padrão, variável da chave e tempo limite de cada provedor
PROVEDORES = {
    "claude": {"nome": "Claude (Anthropic)", "url": "https://api.anthropic.com/v1/messages",
               "modelo": "claude-haiku-5-5", "chave": "ANTHROPIC_API_KEY", "tempo": 30},
    "gemini": {"nome": "Gemini (Google)", "url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "modelo": "gemini-flash-latest", "chave": "GEMINI_API_KEY", "tempo": 30},
    "groq": {"nome": "Groq", "url": "https://api.groq.com/openai/v1",
             "modelo": "openai/gpt-oss-120b", "chave": "GROQ_API_KEY", "tempo": 30},
    "openrouter": {"nome": "OpenRouter", "url": "https://openrouter.ai/api/v1",
                   "modelo": None, "chave": "OPENROUTER_API_KEY", "tempo": 45},
    "deepseek": {"nome": "DeepSeek", "url": "https://api.deepseek.com",
                 "modelo": "deepseek-chat", "chave": "DEEPSEEK_API_KEY", "tempo": 45},
    "ollama": {"nome": "Ollama (local)", "url": "http://localhost:11434/v1",
               "modelo": "qwen3:8b", "chave": None, "tempo": 120},
    "openai": {"nome": "OpenAI", "url": "https://api.openai.com/v1",
               "modelo": None, "chave": "OPENAI_API_KEY", "tempo": 30},
}


def configuracao(cfg):
    """Lê a configuração do app e devolve o provedor pronto para uso, ou None (= sem IA, só regras).

    Prioridade: IA_PROVEDOR; sem ele, ANTHROPIC_API_KEY liga o Claude (compatível com a versão anterior).
    """
    nome = (cfg.get("IA_PROVEDOR") or "").strip().lower()
    if not nome:
        if cfg.get("ANTHROPIC_API_KEY"):
            nome = "claude"
        else:
            return None
    if nome in ("nenhum", "regras", "desligado"):
        return None
    base = PROVEDORES.get(nome)
    if base is None:
        log.warning("IA_PROVEDOR desconhecido: %s (use %s)", nome, ", ".join(PROVEDORES))
        return None
    chave = ""
    if base["chave"]:
        chave = cfg.get("IA_CHAVE") or cfg.get(base["chave"]) or os.getenv(base["chave"], "")
    modelo = cfg.get("IA_MODELO") or (cfg.get("ASSISTENTE_MODELO") if nome == "claude" else None) or base["modelo"]
    if base["chave"] and not chave:
        log.warning("IA %s sem chave: configure IA_CHAVE ou %s", nome, base["chave"])
        return None
    if not modelo:
        log.warning("IA %s sem modelo: configure IA_MODELO", nome)
        return None
    return {
        "provedor": nome,
        "nome": base["nome"],
        "url": (cfg.get("IA_URL") or base["url"]).rstrip("/"),
        "modelo": modelo,
        "chave": chave,
        "tempo": base["tempo"],
    }


def _post(url, corpo, cabecalhos, tempo):
    requisicao = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Creare/1.0", **cabecalhos},
        method="POST",
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=tempo) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        log.warning("IA respondeu com erro %s: %s", e.code, e.read()[:400])
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        log.warning("IA indisponível: %s", e)
    return None


# ---------- Claude (formato da Anthropic) ----------

def _claude(ia, mensagens, ferramentas, sistema, max_tokens):
    corpo = {"model": ia["modelo"], "max_tokens": max_tokens, "system": sistema,
             "tools": ferramentas, "messages": mensagens}
    dados = _post(ia["url"], corpo, {"x-api-key": ia["chave"], "anthropic-version": "2023-06-01"}, ia["tempo"])
    if dados is None:
        return None
    return dados.get("content") or []


# ---------- formato compatível com OpenAI (Gemini, Groq, OpenRouter, DeepSeek, Ollama, OpenAI) ----------

def _parametros(schema, provedor=None):
    """JSON Schema da ferramenta, sem detalhes que alguns provedores recusam."""
    schema = deepcopy(schema)
    if not schema.get("required"):
        schema.pop("required", None)  # "required": [] é recusado por alguns
    if provedor == "gemini" and not schema.get("properties"):
        # o Gemini não aceita objeto sem nenhum campo: damos um campo opcional sem efeito
        schema["properties"] = {"observacao": {"type": "string", "description": "Opcional. Deixe vazio."}}
    return schema


def ferramentas_openai(ferramentas, provedor=None):
    return [{"type": "function", "function": {"name": f["name"], "description": f["description"],
                                              "parameters": _parametros(f["input_schema"], provedor)}}
            for f in ferramentas]


def converter_resposta_openai(dados):
    """choices[0].message → blocos no formato usado pelo sistema."""
    try:
        mensagem = dados["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return None
    blocos = []
    if (mensagem.get("content") or "").strip():
        blocos.append({"type": "text", "text": mensagem["content"]})
    for chamada in mensagem.get("tool_calls") or []:
        funcao = chamada.get("function") or {}
        argumentos = funcao.get("arguments") or {}
        if isinstance(argumentos, str):
            try:
                argumentos = json.loads(argumentos or "{}")
            except ValueError:
                log.warning("IA mandou argumentos inválidos para %s: %s", funcao.get("name"), argumentos[:200])
                continue
        blocos.append({"type": "tool_use", "name": funcao.get("name"), "input": argumentos or {}})
    return blocos


def _openai(ia, mensagens, ferramentas, sistema, max_tokens):
    corpo = {
        "model": ia["modelo"],
        "messages": [{"role": "system", "content": sistema}] + mensagens,
        "tools": ferramentas_openai(ferramentas, ia["provedor"]),
        "tool_choice": "auto",
        "max_tokens": max_tokens,
        "temperature": 0.2,
    }
    cabecalhos = {"Authorization": f"Bearer {ia['chave']}"} if ia["chave"] else {}
    if ia["provedor"] == "openrouter":
        cabecalhos["X-Title"] = "Creare"
    dados = _post(ia["url"] + "/chat/completions", corpo, cabecalhos, ia["tempo"])
    if dados is None:
        return None
    return converter_resposta_openai(dados)


def conversar(ia, mensagens, ferramentas, sistema, max_tokens=800):
    """Devolve a lista de blocos da resposta ou None se a IA falhar (aí o sistema usa as regras).

    ferramentas: no formato da Anthropic ({name, description, input_schema}); é convertido quando preciso.
    """
    if ia["provedor"] == "claude":
        return _claude(ia, mensagens, ferramentas, sistema, max_tokens)
    return _openai(ia, mensagens, ferramentas, sistema, max_tokens)


def montar_historico(mensagens):
    """[(autor, texto)] do banco → formato das APIs: começa no usuário e alterna user/assistant."""
    saida = []
    for autor, texto in mensagens:
        papel = "user" if autor == "usuario" else "assistant"
        if saida and saida[-1]["role"] == papel:
            saida[-1]["content"] += "\n" + texto
        else:
            saida.append({"role": papel, "content": texto})
    while saida and saida[0]["role"] != "user":
        saida.pop(0)
    return saida
