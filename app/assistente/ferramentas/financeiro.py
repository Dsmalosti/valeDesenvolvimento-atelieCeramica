"""Ferramentas do financeiro (só administradores)."""
from decimal import Decimal

from ...extensions import db
from ...models import Despesa, Venda
from ...models.despesa import CATEGORIAS_DESPESA
from ...models.venda import FORMAS_PAGAMENTO
from ..datas import hoje, ler_data
from ..materiais import fmt_moeda
from .base import Ferramenta, confirmar, mensagem, numero, registrar, sim, texto


def preparar_despesa(dados, usuario):
    descricao = texto(dados, "descricao", 150)
    valor = numero(dados, "valor")
    if not descricao:
        return mensagem("Qual é a despesa? Ex.: _conta de luz de 320, vence dia 15_")
    if not valor or valor <= 0:
        return mensagem(f"Qual o valor de *{descricao}*?")
    categoria = dados.get("categoria") if dados.get("categoria") in CATEGORIAS_DESPESA else "Outros"
    try:
        vencimento = ler_data(dados.get("vencimento"), hoje())
        pagamento = ler_data(dados.get("data_pagamento"), hoje() if sim(dados, "pago") else None)
    except ValueError as e:
        return mensagem(str(e))
    forma = dados.get("forma_pagamento") if dados.get("forma_pagamento") in FORMAS_PAGAMENTO else None
    dados.update({"descricao": descricao[:1].upper() + descricao[1:], "categoria": categoria,
                  "vencimento": vencimento.isoformat(),
                  "data_pagamento": pagamento.isoformat() if pagamento else None, "forma_pagamento": forma})
    linhas = [f"Lançar a despesa *{dados['descricao']}*?",
              f"Valor: *{fmt_moeda(valor)}* · categoria: {categoria}",
              f"Vencimento: {vencimento:%d/%m/%Y}"]
    if pagamento:
        linhas.append(f"Paga em {pagamento:%d/%m/%Y}" + (f" · {forma}" if forma else ""))
    else:
        linhas.append("Fica *a pagar*.")
    if texto(dados, "fornecedor"):
        linhas.append(f"Fornecedor: {texto(dados, 'fornecedor')}")
    if categoria == "Material":
        linhas.append("Dica: para material que entra no estoque, mande como _chegaram X kg de ..._")
    return confirmar("lancar_despesa", dados, "\n".join(linhas))


def executar_despesa(dados, usuario):
    despesa = Despesa(
        descricao=dados["descricao"][:150], categoria=dados["categoria"], valor=numero(dados, "valor"),
        vencimento=ler_data(dados["vencimento"]), data_pagamento=ler_data(dados.get("data_pagamento")),
        forma_pagamento=dados.get("forma_pagamento"), fornecedor=texto(dados, "fornecedor", 120),
        observacoes="Lançada pelo assistente",
    )
    db.session.add(despesa)
    situacao = "paga" if despesa.data_pagamento else f"a pagar até {despesa.vencimento:%d/%m/%Y}"
    return f"Pronto! Despesa *{despesa.descricao}* de {fmt_moeda(despesa.valor)} lançada ({situacao})."


def resumo_financeiro(dados, usuario):
    from ...services.financeiro import resumo_mes

    r = resumo_mes()
    inicio = hoje().replace(day=1)
    vendas = Venda.query.filter(Venda.data >= inicio, Venda.status == "Paga").all()
    linhas = [
        f"*Resumo de {inicio:%m/%Y}*",
        f"Recebido: {fmt_moeda(r['recebido'])}" + (f" (vendas: {fmt_moeda(sum((v.total for v in vendas), Decimal(0)))})" if vendas else ""),
        f"Despesas pagas: {fmt_moeda(r['despesas'])}",
        f"Resultado: *{fmt_moeda(r['resultado'])}*",
        f"A receber: {fmt_moeda(r['a_receber'])}",
        f"A pagar: {fmt_moeda(r['a_pagar'])}" + (f" ({fmt_moeda(r['a_pagar_atrasado'])} atrasado)" if r.get("a_pagar_atrasado") else ""),
        f"Estoque de materiais: {fmt_moeda(r['estoque'])}",
    ]
    return "\n".join(linhas)


def contas_a_pagar(dados, usuario):
    contas = Despesa.query.filter(Despesa.data_pagamento.is_(None)).order_by(Despesa.vencimento).all()
    if not contas:
        return "Nenhuma conta a pagar."
    total = sum((Decimal(d.valor) for d in contas), Decimal(0))
    linhas = []
    for d in contas[:20]:
        situacao = "atrasada" if d.vencimento < hoje() else f"vence {d.vencimento:%d/%m}"
        linhas.append(f"• {d.descricao} · {fmt_moeda(d.valor)} · {situacao}")
    return f"Contas a pagar: {len(contas)}, total {fmt_moeda(total)}\n" + "\n".join(linhas)


registrar(Ferramenta(
    nome="lancar_despesa", titulo="Lançar despesa", area="Financeiro", so_admin=True,
    descricao=("Lança uma conta/despesa do ateliê (aluguel, luz, água, internet, salários, manutenção...). "
               "Para compra de material que entra no estoque use entrada_estoque."),
    campos={
        "descricao": {"type": "string", "description": "O que é a despesa, ex.: 'Conta de luz'."},
        "valor": {"type": "number", "description": "Valor em reais."},
        "categoria": {"type": "string", "enum": CATEGORIAS_DESPESA},
        "vencimento": {"type": "string", "description": "Vencimento no formato AAAA-MM-DD. Omita para hoje."},
        "pago": {"type": "boolean", "description": "true se já foi paga."},
        "data_pagamento": {"type": "string", "description": "Data do pagamento AAAA-MM-DD, se já foi paga."},
        "forma_pagamento": {"type": "string", "enum": FORMAS_PAGAMENTO},
        "fornecedor": {"type": "string"},
    },
    obrigatorios=["descricao", "valor"],
    preparar=preparar_despesa, executar=executar_despesa,
    exemplos=["conta de luz de 320, vence dia 15", "paguei 1800 de aluguel hoje no pix"],
))

registrar(Ferramenta(
    nome="resumo_financeiro", titulo="Resumo financeiro do mês", area="Financeiro", tipo="consulta", so_admin=True,
    descricao="Recebido, despesas pagas, resultado, a receber, a pagar e valor do estoque no mês atual.",
    executar=resumo_financeiro,
    exemplos=["como está o financeiro?", "resumo do mês"],
))

registrar(Ferramenta(
    nome="contas_a_pagar", titulo="Contas a pagar", area="Financeiro", tipo="consulta", so_admin=True,
    descricao="Lista as despesas ainda não pagas, com vencimento.",
    executar=contas_a_pagar,
    exemplos=["quais contas tenho para pagar?"],
))
