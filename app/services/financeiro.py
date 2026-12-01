"""Visão financeira (regime de caixa): o que entrou por mês, de onde veio, e o que falta receber.

Cada receita entra no mês em que o dinheiro foi recebido:
- Vendas com status "Paga", pela data da venda
- Mensalidades, pela data de pagamento (valor pago)
- Consumos de alunos, pela data de pagamento
- Queimas de terceiros, pela data de pagamento (canceladas não contam)
Despesas entram pela data de pagamento. O custo das fornadas concluídas entra pela data da fornada, só
como informação: a energia já aparece na conta de luz lançada em Despesas, então não é descontada de novo.
"""
from collections import OrderedDict
from datetime import date
from decimal import Decimal

from ..models import Consumo, Despesa, Fornada, Mensalidade, QueimaTerceiro, Venda

FONTES = [
    ("vendas", "Vendas"),
    ("mensalidades", "Mensalidades"),
    ("consumos", "Consumos"),
    ("queimas", "Queimas de terceiros"),
]
NOMES_MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
ZERO = Decimal("0")


def meses_ate(fim, quantidade):
    """Lista dos primeiros dias dos últimos `quantidade` meses, terminando no mês de `fim`."""
    ano, mes = fim.year, fim.month
    lista = []
    for _ in range(quantidade):
        lista.append(date(ano, mes, 1))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    return list(reversed(lista))


def _proximo_mes(d):
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def receitas_por_mes(quantidade=12, fim=None):
    fim = fim or date.today()
    meses = meses_ate(fim, quantidade)
    inicio, limite = meses[0], _proximo_mes(meses[-1])

    linhas = OrderedDict(
        (m, {"mes": m, "rotulo": f"{NOMES_MESES[m.month - 1]}/{m:%y}", **{k: ZERO for k, _ in FONTES}, "custo_fornadas": ZERO, "despesas": ZERO})
        for m in meses
    )

    def somar(data_valor, chave, valor):
        if data_valor:
            linhas[data_valor.replace(day=1)][chave] += Decimal(valor or 0)

    for v in Venda.query.filter(Venda.status == "Paga", Venda.data >= inicio, Venda.data < limite):
        somar(v.data, "vendas", v.total)
    for m in Mensalidade.query.filter(Mensalidade.data_pagamento >= inicio, Mensalidade.data_pagamento < limite):
        somar(m.data_pagamento, "mensalidades", m.valor_pago or m.valor)
    for c in Consumo.query.filter(Consumo.data_pagamento >= inicio, Consumo.data_pagamento < limite):
        somar(c.data_pagamento, "consumos", c.total)
    for q in QueimaTerceiro.query.filter(
        QueimaTerceiro.status != "Cancelada",
        QueimaTerceiro.data_pagamento >= inicio,
        QueimaTerceiro.data_pagamento < limite,
    ):
        somar(q.data_pagamento, "queimas", q.valor)
    for f in Fornada.query.filter(Fornada.status == "Concluída", Fornada.data >= inicio, Fornada.data < limite):
        somar(f.data, "custo_fornadas", f.custo_total)
    for d in Despesa.query.filter(Despesa.data_pagamento >= inicio, Despesa.data_pagamento < limite):
        somar(d.data_pagamento, "despesas", d.valor)

    resultado = list(linhas.values())
    for linha in resultado:
        linha["total"] = sum((linha[k] for k, _ in FONTES), ZERO)
        linha["resultado"] = linha["total"] - linha["despesas"]
    return resultado


def totais(linhas):
    soma = {k: sum((l[k] for l in linhas), ZERO) for k, _ in FONTES}
    soma["total"] = sum((l["total"] for l in linhas), ZERO)
    soma["custo_fornadas"] = sum((l["custo_fornadas"] for l in linhas), ZERO)
    soma["despesas"] = sum((l["despesas"] for l in linhas), ZERO)
    soma["resultado"] = soma["total"] - soma["despesas"]
    soma["margem"] = (soma["resultado"] / soma["total"] * 100) if soma["total"] else None
    meses_com_receita = [l for l in linhas if l["total"] > 0]
    soma["media_mensal"] = (soma["total"] / len(meses_com_receita)) if meses_com_receita else ZERO
    return soma


def a_receber():
    hoje = date.today()
    mensalidades = Mensalidade.query.filter(Mensalidade.data_pagamento.is_(None)).all()
    itens = {
        "vendas": sum((v.total for v in Venda.query.filter_by(status="Pendente")), ZERO),
        "mensalidades": sum((Decimal(m.valor) for m in mensalidades), ZERO),
        "consumos": sum((c.total for c in Consumo.query.filter(Consumo.data_pagamento.is_(None))), ZERO),
        "queimas": sum(
            (
                q.valor
                for q in QueimaTerceiro.query.filter(
                    QueimaTerceiro.data_pagamento.is_(None), QueimaTerceiro.status != "Cancelada"
                )
            ),
            ZERO,
        ),
    }
    itens["total"] = sum(itens.values(), ZERO)
    itens["mensalidades_atrasadas"] = sum((Decimal(m.valor) for m in mensalidades if m.vencimento < hoje), ZERO)
    return itens


def despesas_por_categoria(linhas):
    if not linhas:
        return []
    inicio = linhas[0]["mes"]
    limite = _proximo_mes(linhas[-1]["mes"])
    por_categoria = {}
    for d in Despesa.query.filter(Despesa.data_pagamento >= inicio, Despesa.data_pagamento < limite):
        por_categoria[d.categoria] = por_categoria.get(d.categoria, ZERO) + Decimal(d.valor)
    return sorted(por_categoria.items(), key=lambda kv: kv[1], reverse=True)


def a_pagar():
    hoje = date.today()
    abertas = Despesa.query.filter(Despesa.data_pagamento.is_(None)).all()
    return {
        "total": sum((Decimal(d.valor) for d in abertas), ZERO),
        "atrasado": sum((Decimal(d.valor) for d in abertas if d.vencimento < hoje), ZERO),
        "proximas": sorted((d for d in abertas), key=lambda d: d.vencimento)[:5],
    }


def grafico(linhas, altura=220):
    """Prepara as barras empilhadas (em px) para o template desenhar em SVG, sem biblioteca externa."""
    maximo = max((l["total"] for l in linhas), default=ZERO)
    if maximo <= 0:
        return {"vazio": True, "barras": [], "escala": []}
    # escala "redonda" para o eixo: 1, 2, 2.5 ou 5 × 10^n
    bruto = float(maximo) / 4
    potencia = 10 ** (len(str(int(bruto))) - 1) if bruto >= 1 else 1
    passo = next(p * potencia for p in (1, 2, 2.5, 5, 10) if p * potencia >= bruto)
    topo = passo * 4
    while topo < float(maximo):
        topo += passo

    barras = []
    for l in linhas:
        segmentos, y = [], altura
        for chave, nome in FONTES:
            valor = float(l[chave])
            if valor <= 0:
                continue
            h = valor / topo * altura
            y -= h
            segmentos.append({"chave": chave, "nome": nome, "valor": l[chave], "y": y, "h": h})
        # 2px de respiro entre segmentos; o de cima ganha a ponta arredondada
        for i, s in enumerate(segmentos):
            s["topo"] = i == len(segmentos) - 1
            folga = 0 if s["topo"] or s["h"] <= 3 else 2
            s["y_desenho"], s["h_desenho"] = s["y"] + folga, max(s["h"] - folga, 1)
        barras.append({"rotulo": l["rotulo"], "total": l["total"], "segmentos": segmentos})
    escala = [{"valor": passo * i, "y": altura - (passo * i) / topo * altura} for i in range(int(topo / passo) + 1)]
    return {"vazio": False, "barras": barras, "escala": escala, "altura": altura}
