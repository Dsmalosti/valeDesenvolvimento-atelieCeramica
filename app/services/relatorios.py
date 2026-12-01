from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from ..models import Aluno, Cliente, Fornada, Material, Mensalidade, Produto, Venda
from .mensalidades import mensalidades_atrasadas, resumo


def inicio_do_mes(hoje=None):
    hoje = hoje or date.today()
    return hoje.replace(day=1)


def fim_do_mes(hoje=None):
    inicio = inicio_do_mes(hoje)
    proximo = (inicio + timedelta(days=32)).replace(day=1)
    return proximo - timedelta(days=1)


def vendas_do_periodo(inicio, fim):
    return (
        Venda.query.filter(Venda.data >= inicio, Venda.data <= fim, Venda.status != "Cancelada")
        .order_by(Venda.data)
        .all()
    )


def relatorio_vendas(inicio, fim):
    vendas = vendas_do_periodo(inicio, fim)
    total = sum((v.total for v in vendas), Decimal("0"))
    pendente = sum((v.total for v in vendas if v.status == "Pendente"), Decimal("0"))

    por_forma = defaultdict(Decimal)
    por_dia = defaultdict(Decimal)
    por_produto = defaultdict(lambda: {"quantidade": 0, "total": Decimal("0")})
    for v in vendas:
        por_forma[v.forma_pagamento or "Não informado"] += v.total
        por_dia[v.data] += v.total
        for item in v.itens:
            linha = por_produto[item.produto.nome]
            linha["quantidade"] += item.quantidade
            linha["total"] += item.total

    produtos_ordenados = sorted(por_produto.items(), key=lambda kv: kv[1]["total"], reverse=True)

    return {
        "vendas": vendas,
        "total": total,
        "pendente": pendente,
        "quantidade": len(vendas),
        "ticket_medio": (total / len(vendas)) if vendas else Decimal("0"),
        "por_forma": sorted(por_forma.items(), key=lambda kv: kv[1], reverse=True),
        "por_dia": sorted(por_dia.items()),
        "por_produto": produtos_ordenados,
    }


def resumo_painel():
    hoje = date.today()
    inicio, fim = inicio_do_mes(hoje), fim_do_mes(hoje)
    vendas_mes = relatorio_vendas(inicio, fim)

    mensalidades_mes = Mensalidade.query.filter(Mensalidade.competencia == inicio).all()
    fornadas_mes = Fornada.query.filter(
        Fornada.data >= inicio, Fornada.data <= fim, Fornada.status == "Concluída"
    ).all()
    custos_kg = [f.custo_por_kg for f in fornadas_mes if f.custo_por_kg is not None]

    return {
        "hoje": hoje,
        "vendas_mes": vendas_mes,
        "top_produtos": vendas_mes["por_produto"][:5],
        "ultimas_vendas": Venda.query.order_by(Venda.data.desc(), Venda.id.desc()).limit(5).all(),
        "total_clientes": Cliente.query.filter_by(ativo=True).count(),
        "total_produtos": Produto.query.filter_by(ativo=True).count(),
        "total_alunos": Aluno.query.filter_by(ativo=True).count(),
        "mensalidades_mes": resumo(mensalidades_mes),
        "mensalidades_atrasadas": mensalidades_atrasadas(limite=5),
        "materiais_baixos": Material.query.filter(Material.quantidade <= Material.estoque_minimo)
        .order_by(Material.nome)
        .all(),
        "proximas_fornadas": Fornada.query.filter(Fornada.status.in_(["Planejada", "Em andamento"]))
        .order_by(Fornada.data)
        .limit(5)
        .all(),
        "fornadas_mes": len(fornadas_mes),
        "custo_medio_kg": (sum(custos_kg) / len(custos_kg)) if custos_kg else None,
    }
