"""Entende mensagens curtas em português sem usar IA (regras simples).

Funções puras: recebem texto e devolvem um dicionário ("intenção"). Não acessam o banco.

Intenção:
    acao        entrada | saida | consultar | repor | ajuda | confirmar | cancelar | escolha | desconhecido
    material    nome do material como o usuário escreveu (ou None)
    quantidade  Decimal (ou None)
    unidade     "kg", "g", "L", "ml", "un" (ou None = usar a do material)
    valor       valor total pago, Decimal (ou None)
    fornecedor  texto (ou None)
    a_pagar     True quando a compra ainda não foi paga (boleto, a prazo...)
    escolha     número escolhido numa lista (só na ação "escolha")
"""
import re
import unicodedata
from decimal import Decimal, InvalidOperation

ACOES = ["entrada", "saida", "consultar", "repor", "ajuda", "confirmar", "cancelar", "escolha", "desconhecido"]


def sem_acento(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c))


def normalizar(texto):
    """Minúsculas, sem acento e com espaços simples."""
    return re.sub(r"\s+", " ", sem_acento(texto).lower()).strip()


def intencao_vazia(acao="desconhecido"):
    return {
        "acao": acao,
        "material": None,
        "quantidade": None,
        "unidade": None,
        "valor": None,
        "fornecedor": None,
        "a_pagar": False,
        "escolha": None,
    }


# ---------- números ----------

NUMEROS_ESCRITOS = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6,
    "sete": 7, "oito": 8, "nove": 9, "dez": 10, "doze": 12, "quinze": 15, "vinte": 20, "meio": Decimal("0.5"),
    "meia": Decimal("0.5"),
}
NUM = r"\d+(?:[.,]\d+)*"


def para_decimal(texto):
    """'1.234,56' / '1234,56' / '1234.56' / '2,5' / '1.000' → Decimal."""
    if texto is None:
        return None
    t = str(texto).strip()
    if t in NUMEROS_ESCRITOS:
        return Decimal(NUMEROS_ESCRITOS[t])
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") == 1 and re.fullmatch(r"\d{1,3}\.\d{3}", t):
        t = t.replace(".", "")  # 1.000 = mil
    elif t.count(".") > 1:
        t = t.replace(".", "")
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


# ---------- unidades ----------

UNIDADES_TEXTO = [
    (r"kg|kgs|kilos?|quilos?|quilogramas?", "kg"),
    (r"g|gr|grs|gramas?", "g"),
    (r"ml|mls|mililitros?", "ml"),
    (r"l|lt|lts|litros?", "L"),
    (r"un|und|unid|unidades?|pcs?|pecas?", "un"),
]
EMBALAGENS = r"sacos?|pacotes?|caixas?|baldes?|gal(?:ao|oes)|frascos?|potes?|latas?|rolos?|fardos?"
RE_UNIDADE = "|".join(f"(?:{p})" for p, _ in UNIDADES_TEXTO)


def unidade_padrao(texto):
    t = normalizar(texto)
    for padrao, unidade in UNIDADES_TEXTO:
        if re.fullmatch(padrao, t):
            return unidade
    return None


# ---------- palavras-chave ----------

RE_CONFIRMAR = re.compile(
    r"^(sim|s|ss|si|confirmo|confirmar|confirma|confirmado|ok|okay|pode|pode sim|pode ser|isso|isso mesmo|"
    r"certo|correto|claro|yes|positivo|beleza|blz|manda|fechou|👍)[\s!.]*$"
)
RE_CANCELAR = re.compile(
    r"^(n|nao|no|cancela|cancelar|cancelado|cancele|deixa|deixa pra la|esquece|esqueca|para|pare|errado|"
    r"negativo|nao quero|nao precisa)[\s!.]*$"
)
RE_AJUDA = re.compile(
    r"^(oi+|ola|opa|e ai|bom dia|boa tarde|boa noite|ajuda|help|menu|comandos|\?|"
    r"o que (voce|vc) (faz|sabe fazer)|como (funciona|usar|uso)|instrucoes)\b"
)
VERBOS_ENTRADA = (
    r"chegou|chegaram|chegando|comprei|compramos|comprado|comprada|recebi|recebemos|recebido|entrada|entrou|"
    r"entraram|adiciona|adicionar|adicione|adicionei|acrescenta|acrescentar|acrescente|coloca|colocar|coloque|"
    r"coloquei|bota|botar|soma|somar|some|inclui|incluir|inclua|add|lanca|lancar|lance|repus|repor no estoque"
)
VERBOS_SAIDA = (
    r"usei|usamos|usado|usada|gastei|gastamos|gasto|saida|saiu|sairam|tira|tirar|tire|tirei|retira|retirar|"
    r"retire|retirei|baixa|baixar|de baixa|consumi|consumimos|consumido|perdi|perdemos|estragou|quebrou|"
    r"descarta|descartei|desconta|descontar|desconte|diminui|diminuir"
)
PALAVRAS_CONSULTA = (
    r"quanto|quantos|quantas|qual|tem|temos|estoque|saldo|sobrou|sobra|resta|restam|ver|veja|mostra|mostrar|"
    r"lista|listar|consulta|consultar|como esta|como ta"
)
PALAVRAS_REPOR = r"acabando|acabou|repor|reposicao|faltando|falta|faltam|baixo|baixos|minimo|comprar|precis"
RE_A_PAGAR = re.compile(
    r"\b(a pagar|boleto|vou pagar|pagar depois|pago depois|fiado|a prazo|parcelad|ainda nao paguei|nao paguei|"
    r"em aberto|vence|vencimento)\b"
)

# palavras que não fazem parte do nome do material
PALAVRAS_SOLTAS = set(
    """a o as os um uma uns umas de do da dos das no na nos nas em pro pra para por com e que mais
    ai aqui hoje ontem agora ja tambem novo nova novos novas mesmo mesma por favor pf pfv obrigado obrigada
    eu nos voce vc gente pessoal ateliê atelie estoque material materiais ainda so apenas foi foram ta esta
    estao tenho temos tem ha""".split()
)


def _limpar_nome(texto):
    """Tira pontuação e palavras soltas do começo/fim do nome do material."""
    t = re.sub(r"[^\w\s\-/%]", " ", texto or "")
    palavras = t.split()
    while palavras and normalizar(palavras[0]) in PALAVRAS_SOLTAS:
        palavras.pop(0)
    while palavras and normalizar(palavras[-1]) in PALAVRAS_SOLTAS:
        palavras.pop()
    nome = " ".join(palavras).strip(" -/")
    return nome or None


def _tem(padrao, texto):
    return re.search(rf"(?:^|\b)(?:{padrao})\b", texto) is not None


# ---------- valor (R$) ----------

def _extrair_valor(t):
    """Procura o valor da compra. Devolve (valor_total, valor_unitario, texto_sem_valor)."""
    # preço por unidade: "a 9,50 o kg", "9,50 por kg", "r$ 9,50 cada"
    m = re.search(
        rf"(?:a\s+|por\s+|r\$\s*)?r?\$?\s*({NUM})\s*(?:reais\s*)?(?:o|a|por|cada|/)\s*(?:{RE_UNIDADE}|unidade|cada)?\b(?=\s|$|[,.;])"
        r"|(?:cada|o|a)\s+(?:kg|quilo|litro|unidade|un)\s+(?:a|por|custou|sai(?:u)?)\s+r?\$?\s*(" + NUM + r")",
        t,
    )
    if m and re.search(r"\b(cada|o kg|o quilo|o litro|a unidade|por kg|por quilo|por litro|por unidade|/kg|/l|/un)\b|/", m.group(0)):
        numero = m.group(1) or m.group(2)
        return None, para_decimal(numero), (t[: m.start()] + " " + t[m.end():])

    padroes = [
        rf"r\$\s*({NUM})",
        rf"({NUM})\s*(?:reais|real|conto|contos|pila)\b",
        rf"(?:paguei|pagamos|pago|custou|custaram|valor(?: de| total)?|total(?: de)?|por|deu|saiu|sairam|boleto(?: de)?|nota(?: de)?|conta(?: de)?)\s+(?:r\$\s*)?({NUM})\b(?!\s*(?:{RE_UNIDADE})\b)",
    ]
    for padrao in padroes:
        m = re.search(padrao, t)
        if m:
            inicio = m.start()
            # leva junto o verbo que vem antes ("paguei r$ 190")
            antes = re.search(r"(?:e\s+)?(?:paguei|pagamos|custou|custaram|no valor de|valor de|total de|por)\s*$", t[:inicio])
            if antes:
                inicio = antes.start()
            return para_decimal(m.group(1)), None, (t[:inicio] + " " + t[m.end():])
    return None, None, t


def _extrair_fornecedor(t):
    m = re.search(r"(?:d[oa]s?\s+|n[oa]s?\s+|com\s+(?:[oa]\s+)?)?fornecedor(?:a)?\s*:?\s+([^,.;]+)", t)
    if not m:
        return None, t
    nome = _limpar_nome(m.group(1))
    return nome, (t[: m.start()] + " " + t[m.end():])


# ---------- quantidade ----------

RE_QTD_EMBALAGEM = re.compile(
    rf"\b({NUM}|um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez)\s+(?:{EMBALAGENS})\s+(?:de\s+|com\s+)?({NUM})\s*({RE_UNIDADE})\b"
)
RE_QTD = re.compile(
    rf"(?<![\w$])({NUM}|um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|doze|quinze|vinte|meio|meia)\s*({RE_UNIDADE}|{EMBALAGENS})?\b"
)


def _extrair_quantidade(t):
    """Devolve (quantidade, unidade, inicio, fim) ou (None, None, None, None)."""
    m = RE_QTD_EMBALAGEM.search(t)
    if m:
        qtd = para_decimal(m.group(1)) * para_decimal(m.group(2))
        return qtd, unidade_padrao(m.group(3)), m.start(), m.end()
    for m in RE_QTD.finditer(t):
        palavra = m.group(1)
        unidade_txt = m.group(2)
        if not palavra[0].isdigit() and not unidade_txt:
            continue  # "uma" sozinha não é quantidade ("uma argila")
        unidade = None
        if unidade_txt:
            unidade = unidade_padrao(unidade_txt) or "un"  # saco/pacote = unidade
        if palavra in ("meio", "meia") and not unidade:
            continue
        return para_decimal(palavra), unidade, m.start(), m.end()
    return None, None, None, None


def _nome_depois(t, fim):
    """Nome do material logo depois da quantidade: '20 kg de argila branca, ...'."""
    resto = t[fim:]
    resto = re.split(r"[,;.!?]|\s(?:e\s+)?(?:paguei|pagamos|custou|por\s+r?\$|no valor|com valor|boleto|nota)\s", resto)[0]
    resto = re.sub(r"^\s*(?:de|do|da|dos|das)\s+", " ", resto)
    return _limpar_nome(resto)


def _nome_antes(t, inicio, verbos):
    """Nome do material antes da quantidade: 'argila branca chegou 20 kg' / 'argila: +20'."""
    antes = t[:inicio]
    antes = re.sub(rf"\b(?:{verbos})\b", " ", antes)
    return _limpar_nome(antes)


# ---------- principal ----------

def interpretar(texto):
    original = (texto or "").strip()
    t = normalizar(original)
    if not t:
        return intencao_vazia("ajuda")

    if RE_CONFIRMAR.match(t):
        return intencao_vazia("confirmar")
    if RE_CANCELAR.match(t):
        return intencao_vazia("cancelar")
    if re.fullmatch(r"(?:opcao\s*|numero\s*|n[ºo°]?\s*)?(\d{1,2})[\s.)!]*", t):
        i = intencao_vazia("escolha")
        i["escolha"] = int(re.search(r"\d+", t).group())
        return i
    if RE_AJUDA.match(t) and not re.search(r"\d", t):
        return intencao_vazia("ajuda")

    intencao = intencao_vazia()
    intencao["a_pagar"] = bool(RE_A_PAGAR.search(t))

    fornecedor, t2 = _extrair_fornecedor(t)
    valor, valor_unitario, t2 = _extrair_valor(t2)
    # tira "a pagar", "boleto"... para não virarem parte do nome
    t2 = RE_A_PAGAR.sub(" ", t2)
    t2 = re.sub(r"\s+", " ", t2).strip()

    sinal = None
    m_sinal = re.search(rf"(?:^|\s|[:=])\s*([+-])\s*({NUM})", t2)
    if m_sinal:
        sinal = m_sinal.group(1)

    eh_entrada = _tem(VERBOS_ENTRADA, t2) or sinal == "+"
    eh_saida = _tem(VERBOS_SAIDA, t2) or sinal == "-"
    t2 = re.sub(r"(?<=\s)[+-](?=\s*\d)|^[+-](?=\s*\d)|(?<=[:=])\s*[+-]", " ", t2)

    qtd, unidade, inicio, fim = _extrair_quantidade(t2)

    if eh_entrada and eh_saida:
        # "usei" e "comprei" na mesma frase: fica com o verbo que aparece primeiro
        p_ent = re.search(rf"\b(?:{VERBOS_ENTRADA})\b", t2)
        p_sai = re.search(rf"\b(?:{VERBOS_SAIDA})\b", t2)
        if p_ent and p_sai:
            eh_entrada, eh_saida = p_ent.start() < p_sai.start(), p_sai.start() < p_ent.start()

    if (eh_entrada or eh_saida) and qtd is not None:
        intencao["acao"] = "entrada" if eh_entrada else "saida"
        intencao["quantidade"] = qtd
        intencao["unidade"] = unidade
        verbos = VERBOS_ENTRADA if eh_entrada else VERBOS_SAIDA
        intencao["material"] = _nome_depois(t2, fim) or _nome_antes(t2, inicio, verbos)
        if intencao["acao"] == "entrada":
            if valor is None and valor_unitario is not None:
                valor = (valor_unitario * qtd).quantize(Decimal("0.01"))
            intencao["valor"] = valor
            intencao["fornecedor"] = fornecedor
        _usar_nome_original(intencao, original)
        return intencao

    if eh_entrada or eh_saida:
        # verbo sem quantidade: "chegou argila" → pede a quantidade
        intencao["acao"] = "entrada" if eh_entrada else "saida"
        verbos = VERBOS_ENTRADA if eh_entrada else VERBOS_SAIDA
        intencao["material"] = _limpar_nome(re.sub(rf"\b(?:{verbos})\b", " ", t2))
        intencao["valor"] = valor if eh_entrada else None
        intencao["fornecedor"] = fornecedor
        _usar_nome_original(intencao, original)
        return intencao

    if _tem(PALAVRAS_REPOR, t2) and not _tem(r"quanto|quantos|quantas|saldo", t2):
        intencao["acao"] = "repor"
        return intencao

    if _tem(PALAVRAS_CONSULTA, t2) or qtd is None:
        intencao["acao"] = "consultar"
        nome = re.sub(rf"\b(?:{PALAVRAS_CONSULTA})\b", " ", t2)
        nome = re.sub(rf"\b(?:{RE_UNIDADE})\b", " ", nome)
        intencao["material"] = _limpar_nome(nome)
        _usar_nome_original(intencao, original)
        return intencao

    return intencao


def _usar_nome_original(intencao, original):
    """Os nomes foram achados no texto sem acento; recupera a grafia que o usuário digitou (com acento)."""
    palavras = re.findall(r"[\w\-/%]+", original)
    normal = [normalizar(p) for p in palavras]
    for campo in ("material", "fornecedor"):
        nome = intencao.get(campo)
        if not nome:
            continue
        alvo = normalizar(nome).split()
        n = len(alvo)
        for i in range(len(normal) - n + 1):
            if normal[i:i + n] == alvo:
                intencao[campo] = " ".join(palavras[i:i + n])
                break
