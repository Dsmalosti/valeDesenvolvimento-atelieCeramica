"""Ferramentas de vendas de peças do catálogo."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from ...extensions import db
from ...models import Cliente, ItemVenda, Produto, Venda
from ...models.venda import FORMAS_PAGAMENTO
from ..datas import descrever, hoje, ler_data
from ..materiais import encontrar_por_nome, fmt_moeda
from .base import Ferramenta, confirmar, escolher, mensagem, numero, primeira_maiuscula, registrar, texto


def _itens_informados(dados):
    itens = dados.get("itens") or []
    if isinstance(itens, dict):
        itens = [itens]
    return [i for i in itens if isinstance(i, dict) and (i.get("produto") or i.get("produto_id"))]


def preparar_venda(dados, usuario):
    itens = _itens_informados(dados)
    if not itens:
        return mensagem("Quais peças foram vendidas? Ex.: _vendi 2 canecas grandes e 1 prato raso_")
    produtos = Produto.query.filter_by(ativo=True).order_by(Produto.nome).all()
    resolvidos, problemas, duvidas = [], [], []
    for posicao, item in enumerate(itens):
        if item.get("produto_id"):
            produto = db.session.get(Produto, int(item["produto_id"]))
            if produto is None:
                problemas.append("Um dos produtos não existe mais.")
                continue
        else:
            candidatos = encontrar_por_nome(item.get("produto"), produtos)
            if not candidatos:
                problemas.append(f"Não achei *{item.get('produto')}* no catálogo.")
                continue
            if len(candidatos) > 1:
                duvidas.append((posicao, item.get("produto"), candidatos))
                continue
            produto = candidatos[0]
        qtd = int(numero(item, "quantidade", Decimal(1)))
        if qtd <= 0:
            problemas.append(f"Quantidade inválida para {produto.nome}.")
            continue
        preco = numero(item, "preco_unitario", Decimal(produto.preco))
        resolvidos.append((produto, qtd, preco))
    if not problemas and len(duvidas) == 1:
        # só uma peça em dúvida: pergunta qual, mantendo o resto da venda
        posicao, nome, candidatos = duvidas[0]
        opcoes = []
        for p in candidatos[:8]:
            novos = [dict(i) for i in itens]
            novos[posicao] = dict(novos[posicao], produto_id=p.id)
            opcoes.append((f"{p.nome} ({fmt_moeda(p.preco)}, {p.quantidade} em estoque)", {"itens": novos}))
        return escolher("lancar_venda", dados, opcoes, f"Qual *{nome}*?")
    problemas += [f"*{n}* pode ser: " + ", ".join(p.nome for p in c[:5]) + "." for _, n, c in duvidas]
    if problemas:
        return mensagem("\n".join(problemas) + "\nMande de novo com o nome como está no catálogo.")

    status = dados.get("status") if dados.get("status") in ("Paga", "Pendente") else "Paga"
    necessario = defaultdict(int)
    for produto, qtd, _ in resolvidos:
        necessario[produto] += qtd
    for produto, qtd in necessario.items():
        if produto.quantidade < qtd:
            return mensagem(f"Estoque insuficiente de *{produto.nome}*: tem {produto.quantidade}, pedido {qtd}.")

    try:
        dia = ler_data(dados.get("data"), hoje())
    except ValueError as e:
        return mensagem(str(e))
    desconto = numero(dados, "desconto", Decimal(0))
    subtotal = sum((preco * qtd for _, qtd, preco in resolvidos), Decimal(0))
    if desconto < 0 or desconto > subtotal:
        return mensagem("O desconto precisa ser entre zero e o valor dos produtos.")

    cliente_txt = ""
    nome_cliente = texto(dados, "cliente", 120)
    if nome_cliente and not dados.get("cliente_id"):
        candidatos = encontrar_por_nome(nome_cliente, Cliente.query.filter_by(ativo=True).all())
        if len(candidatos) == 1:
            dados["cliente_id"] = candidatos[0].id
            cliente_txt = candidatos[0].nome
        elif len(candidatos) > 1:
            return mensagem(f"Achei mais de um cliente para *{nome_cliente}*: " + ", ".join(c.nome for c in candidatos[:5]) + ". Mande o nome completo.")
        else:
            dados["cliente_novo"] = primeira_maiuscula(nome_cliente)
            cliente_txt = f"{dados['cliente_novo']} (cliente novo, será cadastrado)"
    elif dados.get("cliente_id"):
        cliente = db.session.get(Cliente, int(dados["cliente_id"]))
        cliente_txt = cliente.nome if cliente else ""

    forma = dados.get("forma_pagamento") if dados.get("forma_pagamento") in FORMAS_PAGAMENTO else None
    dados.update({
        "itens_ok": [{"produto_id": p.id, "quantidade": q, "preco": str(pr)} for p, q, pr in resolvidos],
        "status": status, "forma_pagamento": forma, "data": dia.isoformat(), "desconto": str(desconto),
    })
    linhas = ["Lançar esta venda?"]
    linhas += [f"• {q}x {p.nome} · {fmt_moeda(pr)} = {fmt_moeda(pr * q)}" for p, q, pr in resolvidos]
    if desconto:
        linhas.append(f"Desconto: {fmt_moeda(desconto)}")
    linhas.append(f"*Total: {fmt_moeda(subtotal - desconto)}* · {status}" + (f" · {forma}" if forma else ""))
    if cliente_txt:
        linhas.append(f"Cliente: {cliente_txt}")
    if dia != hoje():
        linhas.append(f"Data: {descrever(dia)}")
    return confirmar("lancar_venda", dados, "\n".join(linhas))


def executar_venda(dados, usuario):
    itens = []
    for i in dados["itens_ok"]:
        produto = db.session.get(Produto, int(i["produto_id"]))
        if produto is None:
            return "Um dos produtos não existe mais. Nada foi alterado."
        itens.append((produto, int(i["quantidade"]), Decimal(i["preco"])))
    necessario = defaultdict(int)
    for produto, qtd, _ in itens:
        necessario[produto] += qtd
    for produto, qtd in necessario.items():
        if produto.quantidade < qtd:
            return f"O estoque mudou: só tem {produto.quantidade} de {produto.nome}. Nada foi alterado."

    cliente = None
    if dados.get("cliente_id"):
        cliente = db.session.get(Cliente, int(dados["cliente_id"]))
    elif dados.get("cliente_novo"):
        cliente = Cliente(nome=dados["cliente_novo"][:120], ativo=True)
        db.session.add(cliente)

    venda = Venda(cliente=cliente, data=ler_data(dados["data"]), forma_pagamento=dados.get("forma_pagamento"),
                  status=dados.get("status", "Paga"), desconto=Decimal(dados.get("desconto") or 0),
                  observacoes="Lançada pelo assistente")
    for produto, qtd, preco in itens:
        venda.itens.append(ItemVenda(produto=produto, quantidade=qtd, preco_unitario=preco))
        produto.quantidade = produto.quantidade - qtd  # a venda baixa o estoque de peças
    db.session.add(venda)
    return f"Pronto! Venda de {fmt_moeda(venda.total)} lançada ({venda.status})."


def vendas_do_periodo(dados, usuario):
    periodo = dados.get("periodo") or "mes"
    fim = hoje()
    inicio = {"hoje": fim, "semana": fim - timedelta(days=fim.weekday()), "mes": fim.replace(day=1)}.get(periodo, fim.replace(day=1))
    nome_periodo = {"hoje": "hoje", "semana": "nesta semana", "mes": "neste mês"}.get(periodo, "neste mês")
    vendas = Venda.query.filter(Venda.data >= inicio, Venda.data <= fim, Venda.status != "Cancelada").all()
    if not vendas:
        return f"Nenhuma venda {nome_periodo}."
    pagas = [v for v in vendas if v.status == "Paga"]
    pendentes = [v for v in vendas if v.status == "Pendente"]
    por_produto = defaultdict(int)
    for v in vendas:
        for i in v.itens:
            por_produto[i.produto.nome] += i.quantidade
    mais = sorted(por_produto.items(), key=lambda x: -x[1])[:5]
    linhas = [f"Vendas {nome_periodo}: {len(vendas)} · {fmt_moeda(sum((v.total for v in vendas), Decimal(0)))}"]
    linhas.append(f"Pagas: {fmt_moeda(sum((v.total for v in pagas), Decimal(0)))}"
                  + (f" · pendentes: {fmt_moeda(sum((v.total for v in pendentes), Decimal(0)))}" if pendentes else ""))
    if mais:
        linhas.append("Mais vendidas: " + ", ".join(f"{n} ({q})" for n, q in mais))
    return "\n".join(linhas)


registrar(Ferramenta(
    nome="lancar_venda", titulo="Lançar venda", area="Vendas",
    descricao=("Lança a venda de peças do catálogo (canecas, pratos, vasos...) e baixa o estoque das peças. "
               "Sem preço, usa o preço do catálogo."),
    campos={
        "itens": {"type": "array", "description": "Peças vendidas.", "items": {
            "type": "object",
            "properties": {
                "produto": {"type": "string", "description": "Nome da peça no catálogo."},
                "quantidade": {"type": "integer"},
                "preco_unitario": {"type": "number", "description": "Preço de cada peça, se for diferente do catálogo."},
            },
            "required": ["produto"],
        }},
        "cliente": {"type": "string", "description": "Nome do cliente, se foi dito."},
        "forma_pagamento": {"type": "string", "enum": FORMAS_PAGAMENTO},
        "status": {"type": "string", "enum": ["Paga", "Pendente"], "description": "Pendente se o cliente ainda vai pagar."},
        "desconto": {"type": "number", "description": "Desconto total em reais."},
        "data": {"type": "string", "description": "Data no formato AAAA-MM-DD. Omita para hoje."},
    },
    obrigatorios=["itens"],
    preparar=preparar_venda, executar=executar_venda,
    exemplos=["vendi 2 canecas grandes para a Marina no pix", "venda de 1 vaso médio, 10 reais de desconto"],
))

registrar(Ferramenta(
    nome="vendas_do_periodo", titulo="Vendas do período", area="Vendas", tipo="consulta",
    descricao="Total vendido hoje, nesta semana ou neste mês, com as peças mais vendidas.",
    campos={"periodo": {"type": "string", "enum": ["hoje", "semana", "mes"]}},
    executar=vendas_do_periodo,
    exemplos=["quanto vendi hoje?", "vendas do mês"],
))
