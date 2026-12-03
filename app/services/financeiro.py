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


# ---------------------------------------------------------------------------------------------
# Fluxo de caixa
# ---------------------------------------------------------------------------------------------

def fluxo_caixa(linhas):
    """Entradas (tudo que foi recebido) e saídas (despesas pagas) por mês, com saldo acumulado no período."""
    acumulado = ZERO
    fluxo = []
    for l in linhas:
        saldo = l["total"] - l["despesas"]
        acumulado += saldo
        fluxo.append({"mes": l["mes"], "rotulo": l["rotulo"], "entradas": l["total"], "saidas": l["despesas"],
                      "saldo": saldo, "acumulado": acumulado})
    return fluxo


def previsao(dias=30):
    """O que deve entrar e sair até daqui a `dias` dias (inclui o que já está atrasado)."""
    from datetime import timedelta

    hoje = date.today()
    limite = hoje + timedelta(days=dias)
    entradas, saidas = [], []

    for m in Mensalidade.query.filter(Mensalidade.data_pagamento.is_(None), Mensalidade.vencimento <= limite):
        entradas.append({"data": m.vencimento, "descricao": f"Mensalidade {m.competencia:%m/%Y} · {m.aluno.nome}",
                         "valor": Decimal(m.valor), "atrasado": m.vencimento < hoje})
    for v in Venda.query.filter_by(status="Pendente"):
        entradas.append({"data": v.data, "descricao": f"Venda #{v.id}" + (f" · {v.cliente.nome}" if v.cliente else ""),
                         "valor": v.total, "atrasado": False})
    for c in Consumo.query.filter(Consumo.data_pagamento.is_(None)):
        entradas.append({"data": c.data, "descricao": f"Consumo · {c.aluno.nome} ({c.descricao})", "valor": c.total, "atrasado": False})
    for q in QueimaTerceiro.query.filter(QueimaTerceiro.data_pagamento.is_(None), QueimaTerceiro.status != "Cancelada"):
        entradas.append({"data": q.data_entrega or q.data_entrada, "descricao": f"Queima de terceiros · {q.dono}",
                         "valor": q.valor, "atrasado": False})
    for d in Despesa.query.filter(Despesa.data_pagamento.is_(None), Despesa.vencimento <= limite):
        saidas.append({"data": d.vencimento, "descricao": d.descricao, "valor": Decimal(d.valor), "atrasado": d.vencimento < hoje})

    entradas.sort(key=lambda x: x["data"])
    saidas.sort(key=lambda x: x["data"])
    total_entradas = sum((x["valor"] for x in entradas), ZERO)
    total_saidas = sum((x["valor"] for x in saidas), ZERO)
    return {"dias": dias, "limite": limite, "entradas": entradas, "saidas": saidas,
            "total_entradas": total_entradas, "total_saidas": total_saidas, "saldo": total_entradas - total_saidas}


def grafico_fluxo(fluxo, altura=200):
    """Barras lado a lado (entradas x saídas) por mês, em px, para o template desenhar em SVG."""
    maximo = max([max(f["entradas"], f["saidas"]) for f in fluxo] or [ZERO])
    if maximo <= 0:
        return {"vazio": True, "barras": [], "escala": []}
    bruto = float(maximo) / 4
    potencia = 10 ** (len(str(int(bruto))) - 1) if bruto >= 1 else 1
    passo = next(p * potencia for p in (1, 2, 2.5, 5, 10) if p * potencia >= bruto)
    topo = passo * 4
    while topo < float(maximo):
        topo += passo
    barras = []
    for f in fluxo:
        he = float(f["entradas"]) / topo * altura
        hs = float(f["saidas"]) / topo * altura
        barras.append({"rotulo": f["rotulo"], "entradas": f["entradas"], "saidas": f["saidas"], "saldo": f["saldo"],
                       "he": he, "hs": hs})
    escala = [{"valor": passo * i, "y": altura - (passo * i) / topo * altura} for i in range(int(topo / passo) + 1)]
    return {"vazio": False, "barras": barras, "escala": escala, "altura": altura}


# ---------------------------------------------------------------------------------------------
# Estoque e compras
# ---------------------------------------------------------------------------------------------

def _eh_compra_de_material(despesa):
    return despesa.categoria == "Material" or despesa.material_id is not None


def resumo_estoque(linhas):
    from ..models import Material, Produto

    materiais = Material.query.order_by(Material.tipo, Material.nome).all()
    produtos = Produto.query.filter_by(ativo=True).order_by(Produto.nome).all()

    por_tipo = {}
    for m in materiais:
        t = por_tipo.setdefault(m.tipo, {"tipo": m.tipo, "itens": 0, "valor": ZERO})
        t["itens"] += 1
        t["valor"] += Decimal(m.valor_em_estoque)
    valor_materiais = sum((t["valor"] for t in por_tipo.values()), ZERO)

    repor = []
    for m in materiais:
        if m.abaixo_do_minimo:
            falta = max(Decimal(m.estoque_minimo or 0) - Decimal(m.quantidade or 0), ZERO)
            repor.append({"material": m, "falta": falta, "custo": falta * Decimal(m.custo_unitario or 0)})

    catalogo_custo = sum((Decimal(p.custo or 0) * p.quantidade for p in produtos), ZERO)
    catalogo_preco = sum((Decimal(p.preco or 0) * p.quantidade for p in produtos), ZERO)

    # compras de material pagas no período, por mês (regime de caixa)
    compras_mes = {l["mes"]: ZERO for l in linhas}
    compras_lista = []
    if linhas:
        inicio, limite = linhas[0]["mes"], _proximo_mes(linhas[-1]["mes"])
        for d in Despesa.query.filter(Despesa.data_pagamento >= inicio, Despesa.data_pagamento < limite).order_by(Despesa.data_pagamento.desc()):
            if _eh_compra_de_material(d):
                compras_mes[d.data_pagamento.replace(day=1)] += Decimal(d.valor)
                compras_lista.append(d)
    compras_abertas = [d for d in Despesa.query.filter(Despesa.data_pagamento.is_(None)) if _eh_compra_de_material(d)]

    # material cobrado dos alunos (consumos ligados a um material) no período
    consumos_material = ZERO
    if linhas:
        for c in Consumo.query.filter(Consumo.data >= linhas[0]["mes"], Consumo.data < _proximo_mes(linhas[-1]["mes"]), Consumo.material_id.isnot(None)):
            consumos_material += c.total

    return {
        "valor_materiais": valor_materiais,
        "por_tipo": sorted(por_tipo.values(), key=lambda t: t["valor"], reverse=True),
        "qtd_materiais": len(materiais),
        "repor": repor,
        "custo_repor": sum((r["custo"] for r in repor), ZERO),
        "produtos": produtos,
        "catalogo_custo": catalogo_custo,
        "catalogo_preco": catalogo_preco,
        "catalogo_pecas": sum(p.quantidade for p in produtos),
        "catalogo_margem": ((catalogo_preco - catalogo_custo) / catalogo_preco * 100) if catalogo_preco else None,
        "compras_mes": [{"rotulo": l["rotulo"], "valor": compras_mes[l["mes"]]} for l in linhas],
        "compras_total": sum(compras_mes.values(), ZERO),
        "compras_lista": compras_lista[:10],
        "compras_abertas": sum((Decimal(d.valor) for d in compras_abertas), ZERO),
        "consumos_material": consumos_material,
    }


# ---------------------------------------------------------------------------------------------
# Resumo do mês para o painel
# ---------------------------------------------------------------------------------------------

def resumo_mes():
    from ..models import Material

    linha = receitas_por_mes(1)[0]
    receber, pagar = a_receber(), a_pagar()
    estoque = sum((Decimal(m.valor_em_estoque) for m in Material.query.all()), ZERO)
    return {
        "recebido": linha["total"],
        "despesas": linha["despesas"],
        "resultado": linha["resultado"],
        "a_receber": receber["total"],
        "a_pagar": pagar["total"],
        "a_pagar_atrasado": pagar["atrasado"],
        "estoque": estoque,
    }
