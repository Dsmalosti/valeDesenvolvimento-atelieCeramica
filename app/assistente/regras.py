"""O "cérebro próprio" do assistente: entende frases diretas sem IA externa (grátis, sempre disponível).

entender(texto) devolve (nome_da_ferramenta, dados) ou None. Os dados têm os mesmos campos que a IA
preencheria; a ferramenta confere tudo e pede o SIM, como em qualquer pedido.

A ordem dos testes importa: pedidos com palavras bem específicas (vendi, vieram, pagou a mensalidade...)
vêm antes do estoque, porque o estoque aceita verbos genéricos (lança, coloca...).
"""
import re
from datetime import date, timedelta

from .datas import MESES, hoje
from .interpretador import NUM, NUMEROS_ESCRITOS, interpretar, para_decimal, sem_acento

FORMAS = [
    (r"\bpix\b", "Pix"),
    (r"\bdinheiro\b|\bespecie\b|\bem maos\b", "Dinheiro"),
    (r"\bcredito\b", "Cartão de crédito"),
    (r"\bdebito\b", "Cartão de débito"),
    (r"\bcart(ao|oes)\b", "Cartão de crédito"),
    (r"\btransferencia\b|\bted\b|\bdoc\b", "Transferência"),
]
CATEGORIAS = [
    (r"aluguel|condominio|iptu", "Aluguel"),
    (r"\bluz\b|energia|eletric", "Energia"),
    (r"\bagua\b|saneamento|sabesp|copasa|cedae", "Água"),
    (r"internet|telefone|celular|wi-?fi", "Internet/telefone"),
    (r"salario|professor|pagamento d[oa] (?:professor|funcionari)|funcionari|diarista|faxina", "Professores/salários"),
    (r"imposto|taxa|\bdas\b|\bmei\b|simples nacional|alvara|contador|contabil", "Impostos/taxas"),
    (r"manutencao|conserto|reparo|tecnico|forno quebr", "Manutenção"),
    (r"marketing|anuncio|instagram|impulsion|propaganda|panfleto", "Marketing"),
    (r"embalage|frete|correio|transportadora|sedex", "Embalagens/frete"),
]
PALAVRAS_DESPESA = (
    r"\bconta d[aeo]|\bdespesa|\baluguel|\bcondominio|\bluz\b|\benergia\b|\bagua\b|\binternet\b|\btelefone\b|"
    r"\bsalario|\bimposto|\btaxa d|\bmanutencao|\bconserto|\bcontador|\bfrete\b|\banuncio|\bmarketing"
)
UNIDADES_ESTOQUE = r"\b\d+(?:[.,]\d+)?\s*(?:kg|kgs|g|gr|gramas?|quilos?|kilos?|l|litros?|ml)\b|\bsacos?\b|\bpacotes?\b"
NUM_PALAVRA = r"(?:\d+|uma|um|duas|dois|tres|quatro|cinco|seis|sete|oito|nove|dez|doze|quinze|vinte)\b"


# ---------- utilidades ----------

def _base(texto):
    """Texto em minúsculas e sem acento, com o MESMO tamanho do original (para recortar nomes dele)."""
    baixo = texto.lower()
    sem = sem_acento(baixo)
    return sem if len(sem) == len(texto) else None


def _recorte(original, n, m, grupo=1):
    """Trecho do texto original (com acento e maiúsculas) correspondente ao grupo achado em n."""
    if m is None or m.group(grupo) is None:
        return None
    if n is None:
        return m.group(grupo).strip()
    return original[m.start(grupo):m.end(grupo)].strip(" ,.;:!?")


def _numero(txt):
    txt = (txt or "").strip()
    if txt in NUMEROS_ESCRITOS:
        return NUMEROS_ESCRITOS[txt]
    return para_decimal(txt)


def _valor(n):
    """Valor em reais: 'R$ 190', '190 reais', 'de 320', 'paguei 95'."""
    for padrao in (
        rf"r\$\s*({NUM})",
        rf"({NUM})\s*(?:reais|real|conto|contos)\b",
        rf"(?:de|por|valor|paguei|pagamos|pago|custou|deu|total)\s+(?:r\$\s*)?({NUM})\b(?!\s*(?:kg|g|l|ml|un|%|x\b))",
        rf"\b({NUM})\s*$",
    ):
        m = re.search(padrao, n)
        if m:
            return _numero(m.group(1))
    return None


def _forma(n):
    for padrao, forma in FORMAS:
        if re.search(padrao, n):
            return forma
    return None


def _data(n, padrao=None):
    """hoje / ontem / anteontem / 15/12 / 15/12/2026 / 'dia 15' → AAAA-MM-DD."""
    base = hoje()
    if re.search(r"\banteontem\b", n):
        return (base - timedelta(days=2)).isoformat()
    if re.search(r"\bontem\b", n):
        return (base - timedelta(days=1)).isoformat()
    if re.search(r"\bhoje\b", n):
        return base.isoformat()
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", n)
    if m:
        ano = int(m.group(3)) if m.group(3) else base.year
        ano += 2000 if ano < 100 else 0
        try:
            return date(ano, int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return None
    return padrao


def _dia_vencimento(n):
    m = re.search(r"(?:vence|vencimento|vencendo|todo)\s+(?:(?:no|todo)\s+)?dia\s+(\d{1,2})\b", n) or re.search(r"\bdia\s+(\d{1,2})\b", n)
    return int(m.group(1)) if m else None


def _vencimento(n):
    """'vence dia 15' → próxima data com esse dia; '15/12' → essa data."""
    m = re.search(r"(?:vence|vencimento|vencendo|para|pra|ate)\s+(?:o\s+)?(?:dia\s+)?(\d{1,2}/\d{1,2}(?:/\d{2,4})?)", n)
    if m:
        return _data(m.group(1))
    dia = None
    m = re.search(r"(?:vence|vencimento|vencendo)\s+(?:no\s+)?(?:dia\s+)?(\d{1,2})\b", n)
    if m:
        dia = int(m.group(1))
    if not dia or not 1 <= dia <= 31:
        return None
    base = hoje()
    ano, mes = base.year, base.month
    if dia < base.day:
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    try:
        return date(ano, mes, dia).isoformat()
    except ValueError:
        return None


def _mes(n):
    """'de novembro' / '11/2026' / 'mes passado' / 'deste mes' → AAAA-MM."""
    base = hoje()
    if re.search(r"mes passado|ultimo mes", n):
        anterior = base.replace(day=1) - timedelta(days=1)
        return f"{anterior:%Y-%m}"
    if re.search(r"(?:deste|desse|este|esse) mes|mes atual", n):
        return f"{base:%Y-%m}"
    m = re.search(r"\b(\d{1,2})/(\d{4})\b", n)
    if m:
        return f"{int(m.group(2)):04d}-{int(m.group(1)):02d}"
    for i, nome in enumerate(MESES, 1):
        if re.search(rf"\b{sem_acento(nome)}\b", n):
            ano = base.year if i <= base.month else base.year - 1
            return f"{ano:04d}-{i:02d}"
    return None


def _nomes(trecho):
    """'Ana, Marcos e José' → ['Ana', 'Marcos', 'José']."""
    partes = re.split(r"\s*,\s*|\s+e\s+|\s*;\s*", trecho or "")
    saida = []
    for p in partes:
        p = re.sub(r"^(?:o|a|os|as)\s+", "", p.strip(" .!?"), flags=re.I)
        p = re.sub(r"\s+(?:hoje|ontem|anteontem|na aula|tambem|vieram|veio)$", "", p, flags=re.I)
        if p and not re.fullmatch(r"(?i)hoje|ontem|anteontem|todos?|todas?", p):
            saida.append(p)
    return saida


# ---------- reconhecedores (um por ferramenta) ----------

def _venda(t, n):
    m = re.search(r"\b(?:vendi|vendemos|vendeu|venderam|venda d[eao]s?)\s+(.+)", n)
    if not m:
        return None
    resto_n = m.group(1)
    inicio = m.start(1)
    dados = {"forma_pagamento": _forma(n)}
    if re.search(r"vai pagar|pagar depois|paga depois|fiado|pendente|a prazo|ainda nao pagou|nao pagou", n):
        dados["status"] = "Pendente"
    m_desc = re.search(rf"desconto de\s+(?:r\$\s*)?({NUM})", n)
    if m_desc:
        dados["desconto"] = _numero(m_desc.group(1))
    m_cli = re.search(r"\b(?:pra|para|pro|pros|pras|ao|a cliente|o cliente|cliente)\s+(?:o\s+|a\s+|dona\s+|seu\s+)?([a-z][a-z ]*?)(?=\s+(?:no|na|em|por|com|vai|pagou|pago|paga|que|,|e\s+\d)|[,.;!?]|$)", resto_n)
    if m_cli:
        dados["cliente"] = t[inicio + m_cli.start(1):inicio + m_cli.end(1)].strip() if len(t) == len(n) else m_cli.group(1)
    # trecho das peças: até o cliente, a forma de pagamento ou uma vírgula de detalhe
    corte = re.split(r"\s+(?:pra|para|pro|pros|pras|ao|cliente)\s+|\s+(?:no|na|em|por|via)\s+(?:pix|dinheiro|cartao|credito|debito|transferencia)|"
                     r",?\s*(?:com\s+)?desconto|,?\s*(?:vai|ainda|fiado|pendente|a prazo)|\s+(?:hoje|ontem)\b", resto_n)[0]
    pecas_n = corte
    pecas_t = t[inicio:inicio + len(corte)] if len(t) == len(n) else corte
    itens = []
    posicao = 0
    for parte in re.split(r"\s*,\s*|\s+e\s+", pecas_n):
        achado = pecas_n.find(parte, posicao)
        original = pecas_t[achado:achado + len(parte)] if achado >= 0 else parte
        posicao = max(posicao, achado + len(parte)) if achado >= 0 else posicao
        mq = re.match(rf"\s*({NUM_PALAVRA})\s*(?:x\s*)?(?:unidades?\s+(?:de\s+)?)?(.+)", parte)
        if mq:
            qtd = int(_numero(mq.group(1)))
            nome = original[mq.start(2):].strip() if achado >= 0 else mq.group(2)
        else:
            qtd, nome = 1, original.strip()
        m_preco = re.search(rf"\s+(?:a|por|de)\s+(?:r\$\s*)?({NUM})(?:\s*reais)?(?:\s+cada)?\s*$", sem_acento(nome.lower()))
        item = {"produto": None, "quantidade": qtd}
        if m_preco:
            item["preco_unitario"] = _numero(m_preco.group(1))
            nome = nome[:m_preco.start()]
        nome = re.sub(r"^(?:de|do|da|dos|das)\s+", "", nome.strip(), flags=re.I)
        if nome:
            item["produto"] = nome
            itens.append(item)
    dados["itens"] = itens
    return "lancar_venda", dados


def _quem_veio(t, n):
    if re.search(r"\bquem (?:veio|vieram|esteve|estava|compareceu|foi)\b|\bpresentes\s+(?:hoje|ontem|na aula|do dia)|\blista de presenca\b", n):
        dados = {"data": _data(n)}
        m = re.search(r"turma (?:de |da |do )?(.+?)(?:\?|$|,)", n)
        if m:
            dados["turma"] = _recorte(t, n, m)
        return "presencas_do_dia", dados
    return None


def _presenca(t, n):
    m_turma = re.search(r"(?:a\s+)?turma (?:de |da |do )?(.+?)\s+(?:veio|vieram|compareceu|estava|esteve)\b", n)
    if m_turma:
        return "registrar_presenca", {"turma": _recorte(t, n, m_turma), "data": _data(n)}
    m = (re.search(r"\b(?:vieram|veio|compareceram|compareceu|estiveram|estavam presentes)\s*:?\s+(.+)", n)
         or re.search(r"\bpresenca\s+(?:d[aeo]s?|para|pra|pro)\s+(.+)", n)
         or re.search(r"\bpresentes?\s*:?\s+(.+)", n))
    nomes = _nomes(_recorte(t, n, m)) if m else []
    if not nomes:
        # nomes antes do verbo: "Ana e Marcos vieram hoje"
        m_antes = re.search(r"^(?:hoje|ontem|anteontem)?\s*,?\s*(.+?)\s+(?:vieram|veio|compareceram|compareceu)\b", n)
        if not m_antes:
            return None
        nomes = _nomes(_recorte(t, n, m_antes))
    return "registrar_presenca", {"alunos": nomes, "data": _data(n)}


def _novo_aluno(t, n):
    m = re.search(r"\b(?:nov[oa] alun[oa]|cadastr\w*\s+(?:[oa]\s+)?(?:nov[oa]\s+)?alun[oa]|matricul\w*|matricula d[oe])\s*:?\s*(?:chamad[oa]\s+|de nome\s+)?(.+)", n)
    if not m:
        return None
    resto = m.group(1)
    fim_nome = re.search(r",|\s+(?:turma|na turma|mensalidade|telefone|tel\b|cel|celular|whats|e-?mail|professor|vence|vencimento|com\b|dia\b|\d)", resto)
    nome_n = resto[:fim_nome.start()] if fim_nome else resto
    inicio = m.start(1)
    nome = t[inicio:inicio + len(nome_n)].strip(" ,.") if len(t) == len(n) else nome_n.strip(" ,.")
    nome = re.sub(r"^(?:o|a|do|da|de)\s+", "", nome, flags=re.I)
    dados = {"nome": nome or None}
    m_turma = re.search(r"turma (?:de |da |do )?(.+?)(?=,|\s+mensalidade|\s+telefone|\s+tel\b|\s+professor|\s+vence|\s+com\b|$)", n)
    if m_turma:
        dados["turma"] = _recorte(t, n, m_turma)
    m_mens = re.search(rf"mensalidade (?:de )?(?:r\$\s*)?({NUM})", n) or re.search(rf"(?:r\$\s*)?({NUM})\s*(?:reais)?\s*(?:por|ao|/)\s*mes\b", n)
    if m_mens:
        dados["mensalidade"] = _numero(m_mens.group(1))
    dia = _dia_vencimento(n)
    if dia and 1 <= dia <= 31:
        dados["dia_vencimento"] = dia
    m_tel = re.search(r"(?:telefone|tel|cel|celular|whats(?:app)?|fone)\s*:?\s*(\(?\d[\d\s().-]{7,}\d)", n)
    if m_tel:
        dados["telefone"] = m_tel.group(1).strip()
    m_mail = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t)
    if m_mail:
        dados["email"] = m_mail.group(0)
    m_prof = re.search(r"professor(?:a)?\s+(?:e\s+)?(?:o\s+|a\s+)?(.+?)(?=,|\s+mensalidade|\s+turma|\s+vence|$)", n)
    if m_prof:
        dados["professor"] = _recorte(t, n, m_prof)
    return "cadastrar_aluno", dados


def _devendo(t, n):
    if re.search(r"quem (?:esta|ta|tah|ainda)?\s*(?:devendo|deve|nao pagou|em atraso|atrasad)|inadimpl|mensalidades? (?:em aberto|atrasad|pendente|vencid|a receber)|"
                 r"quem falta pagar|lista de devedores", n):
        return "mensalidades_em_aberto", {"so_atrasadas": bool(re.search(r"atras|vencid", n))}
    m = re.search(r"(?:o |a )?(.+?)\s+(?:esta|ta) (?:em dia|devendo|atrasad\w*)", n)
    if m and not re.search(r"\bquem\b", m.group(1)):
        return "mensalidades_em_aberto", {"aluno": _recorte(t, n, m)}
    return None


def _mensalidade(t, n):
    m = (re.search(r"^(?:o |a )?(.+?)\s+(?:pagou|acertou|quitou|pagaram)\b(.*)$", n)
         or re.search(r"(?:recebi|receber|recebemos)\s+(?:a\s+)?mensalidade\s+d[oa]s?\s+(.+?)(?=\s+(?:no|na|em|de|por|via)\b|[,.]|$)(.*)$", n))
    if not m:
        return None
    resto = m.group(2) if m.lastindex and m.lastindex >= 2 else ""
    # "a Marina pagou a venda" ou "paguei a conta" não são mensalidade
    if re.search(r"\b(?:venda|caneca|prato|vaso|peca|conta|boleto|fornecedor)\b", resto):
        return None
    aluno = _recorte(t, n, m)
    aluno = re.sub(r"^(?:hoje|ontem)\s*,?\s*", "", aluno or "", flags=re.I)
    dados = {"aluno": aluno, "forma_pagamento": _forma(resto), "mes": _mes(resto)}
    valor = None
    m_val = re.search(rf"(?:r\$\s*)?({NUM})\s*(?:reais)?", resto)
    if m_val and not re.search(r"\d{1,2}/\d{4}", resto):
        valor = _numero(m_val.group(1))
    if valor:
        dados["valor_pago"] = valor
    dados["data_pagamento"] = _data(n)
    return "receber_mensalidade", dados


def _ficha(t, n):
    m = (re.search(r"\b(?:ficha|dados|cadastro|informacoes|info)\s+d[oa]\s+(?:alun[oa]\s+)?(.+?)(?:\?|$)", n)
         or re.search(r"\b(?:telefone|celular|whats(?:app)?|turma|professor(?:a)?)\s+d[oa]\s+(?:alun[oa]\s+)?(.+?)(?:\?|$)", n))
    if m:
        return "buscar_aluno", {"nome": _recorte(t, n, m)}
    return None


def _consultas_gerais(t, n):
    if re.search(r"quanto (?:eu )?(?:vendi|vendemos|faturei)|vendas? (?:de |do |da |desta |deste |nesta |neste )?(?:hoje|semana|mes)|total (?:de |das )?vendas", n):
        periodo = "hoje" if "hoje" in n else "semana" if "semana" in n else "mes"
        return "vendas_do_periodo", {"periodo": periodo}
    if re.search(r"contas? (?:a|para|pra) pagar|o que (?:tenho|temos|falta) (?:a|para|pra) pagar|quais (?:as )?contas|boletos? (?:em aberto|a pagar|pendentes)", n):
        return "contas_a_pagar", {}
    if re.search(r"resumo (?:financeiro|do mes|do caixa)|como (?:esta|ta) (?:o )?(?:financeiro|caixa|mes)|financeiro do mes|lucro|resultado do mes|balanco", n):
        return "resumo_financeiro", {}
    return None


def _despesa(t, n):
    if not re.search(PALAVRAS_DESPESA, n) or re.search(UNIDADES_ESTOQUE, n):
        return None
    valor = _valor(n)
    if valor is None:
        return None
    m = re.search(r"\b(conta d[aeo] [a-z]+|aluguel(?: d[aeo] (?!\d)[a-z]+)?|condominio|internet|telefone|salario(?: d[aeo] [a-z]+)?|"
                  r"imposto(?: d[aeo] [a-z]+)?|manutencao(?: d[aeo] [a-z]+)?|conserto d[aeo] [a-z]+|contador|frete|"
                  r"anuncio(?: n[aeo] [a-z]+)?|luz|energia|agua|marketing|despesa d[aeo] [a-z ]+?)(?=\s+(?:de\s+\d|r\$|\d)|\s|,|$)", n)
    descricao = _recorte(t, n, m) if m else None
    if descricao:
        descricao = re.sub(r"(?i)^despesa d[aeo]\s+", "", descricao)
    categoria = next((c for p, c in CATEGORIAS if re.search(p, n)), "Outros")
    pago = bool(re.search(r"\b(?:paguei|pagamos|pago|paga|quitei)\b", n)) and not re.search(r"a pagar|vence|vencimento|vou pagar", n)
    if not descricao:
        descricao = categoria if categoria != "Outros" else None
    dados = {"descricao": descricao, "valor": valor, "categoria": categoria, "pago": pago,
             "forma_pagamento": _forma(n) if pago else None, "vencimento": _vencimento(n)}
    if pago:
        dados["data_pagamento"] = _data(n)
    return "lancar_despesa", dados


def _estoque(texto):
    intencao = interpretar(texto)
    acao = intencao["acao"]
    if acao in ("entrada", "saida"):
        dados = {"material": intencao["material"], "quantidade": intencao["quantidade"], "unidade": intencao["unidade"]}
        if acao == "entrada":
            dados.update({"valor_total": intencao["valor"], "fornecedor": intencao["fornecedor"], "a_pagar": intencao["a_pagar"]})
        return ("entrada_estoque" if acao == "entrada" else "saida_estoque"), dados
    if acao == "consultar":
        return "consultar_estoque", {"material": intencao["material"]}
    if acao == "repor":
        return "materiais_para_repor", {}
    return None


RECONHECEDORES = [_consultas_gerais, _venda, _quem_veio, _novo_aluno, _devendo, _presenca, _ficha, _despesa, _mensalidade]


def entender(texto):
    """Devolve (ferramenta, dados) ou None se não reconheceu o pedido."""
    texto = (texto or "").strip()
    if not texto:
        return None
    n = _base(texto) or sem_acento(texto.lower())
    t = texto if len(texto) == len(n) else n
    for reconhecer in RECONHECEDORES:
        resultado = reconhecer(t, n)
        if resultado:
            nome, dados = resultado
            return nome, {k: v for k, v in dados.items() if v not in (None, "", [])}
    return _estoque(texto)


EXEMPLOS = """• _novo aluno José Silva, turma terça 19h, mensalidade 280 dia 10_
• _hoje vieram Ana, Marcos e José_
• _o José pagou a mensalidade no pix_
• _quem está devendo?_
• _vendi 2 canecas grandes para a Marina no pix_
• _chegaram 20 kg de argila branca, paguei 190_
• _conta de luz de 320, vence dia 15_"""
