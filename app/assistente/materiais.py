"""Achar o material certo pelo nome digitado, converter unidades e formatar quantidades.

Funções puras (recebem os materiais como objetos com .id, .nome, .unidade); não acessam o banco.
"""
import difflib
from decimal import Decimal

from .interpretador import normalizar

CONVERSOES = {
    ("g", "kg"): Decimal("0.001"),
    ("kg", "g"): Decimal("1000"),
    ("ml", "L"): Decimal("0.001"),
    ("L", "ml"): Decimal("1000"),
}

TIPOS_POR_PALAVRA = [
    ("argila", "Argila"), ("barro", "Argila"), ("porcelana", "Argila"), ("gres", "Argila"),
    ("esmalte", "Esmalte"), ("vidrado", "Esmalte"), ("frita", "Esmalte"),
    ("engobe", "Engobe"),
    ("oxido", "Óxido"), ("cobalto", "Óxido"), ("cobre", "Óxido"), ("ferro", "Óxido"), ("manganes", "Óxido"),
    ("feldspato", "Matéria-prima"), ("silica", "Matéria-prima"), ("quartzo", "Matéria-prima"),
    ("caulim", "Matéria-prima"), ("talco", "Matéria-prima"), ("carbonato", "Matéria-prima"),
    ("dolomita", "Matéria-prima"), ("bentonita", "Matéria-prima"), ("alumina", "Matéria-prima"),
    ("pincel", "Ferramenta"), ("esponja", "Ferramenta"), ("estique", "Ferramenta"), ("fio", "Ferramenta"),
    ("embalagem", "Embalagem"), ("caixa", "Embalagem"), ("plastico bolha", "Embalagem"), ("papel", "Embalagem"),
]


def _palavras(texto):
    """Palavras sem acento, sem 's' de plural e sem 'de/do/da'."""
    ignorar = {"de", "do", "da", "dos", "das", "e", "para", "pra", "com"}
    saida = []
    for p in normalizar(texto).replace("-", " ").replace("/", " ").split():
        if p in ignorar:
            continue
        if len(p) > 3 and p.endswith("s"):
            p = p[:-1]
        saida.append(p)
    return saida


def _contem(maior, menor):
    """Todas as palavras de 'menor' aparecem em 'maior' (aceita começo de palavra: 'arg' → 'argila')."""
    return all(any(m == p or (len(p) >= 3 and m.startswith(p)) for m in maior) for p in menor)


def encontrar_por_nome(nome, objetos):
    """Acha objetos com .nome (materiais, alunos, produtos, clientes...) pelo nome digitado.

    Devolve a lista de candidatos: vazia = não achou; 1 = achou; vários = perguntar qual.
    """
    if not nome:
        return []
    alvo = _palavras(nome)
    if not alvo:
        return []
    materiais = [o for o in objetos if getattr(o, "nome", None)]
    exatos = [m for m in materiais if _palavras(m.nome) == alvo]
    if exatos:
        return exatos
    # "argila" acha "Argila branca" e "Argila vermelha"
    candidatos = [m for m in materiais if _contem(_palavras(m.nome), alvo)]
    if candidatos:
        return candidatos
    # "argila para a turma" acha "Argila" (o nome do material está dentro do que foi digitado)
    dentro = [m for m in materiais if _palavras(m.nome) and _contem(alvo, _palavras(m.nome))]
    if dentro:
        maior = max(len(_palavras(m.nome)) for m in dentro)
        return [m for m in dentro if len(_palavras(m.nome)) == maior]
    # erro de digitação: "argla brnca"
    nomes = {" ".join(_palavras(m.nome)): m for m in materiais}
    parecidos = difflib.get_close_matches(" ".join(alvo), list(nomes), n=3, cutoff=0.75)
    return [nomes[n] for n in parecidos]


def encontrar_material(nome, materiais):
    return encontrar_por_nome(nome, materiais)


def converter(quantidade, de, para):
    """Converte a quantidade para a unidade do material. de=None = já está na unidade do material."""
    if de is None or de == para:
        return quantidade
    fator = CONVERSOES.get((de, para))
    if fator is None:
        raise ValueError(f"Não dá para converter {de} em {para}.")
    return quantidade * fator


def adivinhar_tipo(nome):
    n = normalizar(nome)
    for palavra, tipo in TIPOS_POR_PALAVRA:
        if palavra in n:
            return tipo
    return "Outro"


def fmt_qtd(valor, unidade=None):
    """20 → '20', 2.500 → '2,5', 1234.5 → '1.234,5'."""
    if valor is None:
        return "-"
    v = Decimal(valor).quantize(Decimal("0.001")).normalize()
    if v == v.to_integral():
        texto = f"{int(v):,}"
    else:
        texto = f"{v:,f}"
    texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{texto} {unidade}".strip() if unidade else texto


def fmt_moeda(valor):
    texto = f"{Decimal(valor):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")
