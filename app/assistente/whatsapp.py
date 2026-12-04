"""Ligação com a WhatsApp Cloud API (Meta): conferir assinatura, ler mensagens recebidas e enviar respostas."""
import hashlib
import hmac
import json
import logging
import re
import urllib.error
import urllib.request

log = logging.getLogger(__name__)


def so_digitos(texto):
    return re.sub(r"\D", "", texto or "")


def normalizar_telefone(texto):
    """'(11) 98765-4321' → '5511987654321'. Sem DDI, assume Brasil (55)."""
    numero = so_digitos(texto)
    if not numero:
        return None
    if len(numero) in (10, 11):
        numero = "55" + numero
    return numero


def variantes(numero):
    """O WhatsApp às vezes manda celulares do Brasil sem o 9 da frente. Considera as duas formas."""
    numero = so_digitos(numero)
    formas = {numero}
    if numero.startswith("55") and len(numero) == 13 and numero[4] == "9":
        formas.add(numero[:4] + numero[5:])
    elif numero.startswith("55") and len(numero) == 12:
        formas.add(numero[:4] + "9" + numero[4:])
    return formas


def assinatura_valida(corpo, cabecalho, segredo):
    """Confere o X-Hub-Signature-256: prova que a mensagem veio mesmo da Meta."""
    if not segredo or not cabecalho or not cabecalho.startswith("sha256="):
        return False
    esperado = hmac.new(segredo.encode("utf-8"), corpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, cabecalho[len("sha256="):])


def extrair_mensagens(payload):
    """Lista de {"id", "de", "tipo", "texto"} das mensagens recebidas (ignora avisos de entrega/leitura)."""
    mensagens = []
    for entrada in (payload or {}).get("entry", []):
        for mudanca in entrada.get("changes", []):
            valor = mudanca.get("value", {})
            for msg in valor.get("messages", []) or []:
                tipo = msg.get("type")
                texto = None
                if tipo == "text":
                    texto = (msg.get("text") or {}).get("body")
                elif tipo == "button":
                    texto = (msg.get("button") or {}).get("text")
                elif tipo == "interactive":
                    inter = msg.get("interactive") or {}
                    texto = (inter.get("button_reply") or inter.get("list_reply") or {}).get("title")
                mensagens.append({"id": msg.get("id"), "de": msg.get("from"), "tipo": tipo, "texto": texto})
    return mensagens


def enviar_texto(para, texto, token, phone_number_id, versao="v23.0", tempo_limite=10):
    """Envia uma mensagem de texto. Devolve True se a Meta aceitou."""
    url = f"https://graph.facebook.com/{versao}/{phone_number_id}/messages"
    corpo = {
        "messaging_product": "whatsapp",
        "to": para,
        "type": "text",
        "text": {"body": texto[:4000], "preview_url": False},
    }
    requisicao = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=tempo_limite):
            return True
    except urllib.error.HTTPError as e:
        log.warning("WhatsApp recusou o envio (%s): %s", e.code, e.read()[:300])
    except (urllib.error.URLError, TimeoutError) as e:
        log.warning("WhatsApp indisponível: %s", e)
    return False
