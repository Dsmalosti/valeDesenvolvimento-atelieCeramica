"""Regras de venda: itens e baixa de estoque dos produtos.

Regra do estoque: a venda baixa o estoque enquanto o status NÃO for "Cancelada".
Ao editar, devolvemos o estoque da versão antiga e baixamos o da nova.
"""
from collections import defaultdict

from ..extensions import db
from ..models import ItemVenda, Produto
from ..utils import data, decimal, inteiro, texto


def _movimenta_estoque(venda, sinal):
    """sinal=-1 baixa o estoque, sinal=+1 devolve."""
    if venda.status == "Cancelada":
        return
    for item in venda.itens:
        item.produto.quantidade = item.produto.quantidade + sinal * item.quantidade


def devolver_estoque(venda):
    _movimenta_estoque(venda, +1)


def _ler_itens(form):
    produtos_ids = form.getlist("item_produto")
    quantidades = form.getlist("item_quantidade")
    precos = form.getlist("item_preco")

    itens = []
    for linha, (pid, qtd, preco) in enumerate(zip(produtos_ids, quantidades, precos), start=1):
        if not pid.strip():
            continue
        produto = db.session.get(Produto, int(pid))
        if not produto:
            raise ValueError(f"Produto da linha {linha} não encontrado.")
        quantidade = inteiro({"q": qtd}, "q", 1)
        if quantidade <= 0:
            raise ValueError(f"Quantidade inválida para '{produto.nome}'.")
        preco_unit = decimal({"p": preco}, "p")
        if preco_unit is None:
            preco_unit = produto.preco
        itens.append(ItemVenda(produto=produto, quantidade=quantidade, preco_unitario=preco_unit))
    if not itens:
        raise ValueError("Adicione pelo menos um produto à venda.")
    return itens


def salvar_venda(venda, form, nova):
    if not nova:
        devolver_estoque(venda)

    venda.cliente_id = inteiro(form, "cliente_id")
    venda.data = data(form, "data")
    if not venda.data:
        raise ValueError("Informe a data da venda.")
    venda.forma_pagamento = texto(form, "forma_pagamento")
    venda.status = texto(form, "status") or "Paga"
    venda.desconto = decimal(form, "desconto", 0)
    venda.observacoes = texto(form, "observacoes")

    itens = _ler_itens(form)

    if venda.status != "Cancelada":
        necessario = defaultdict(int)
        for item in itens:
            necessario[item.produto] += item.quantidade
        for produto, qtd in necessario.items():
            if produto.quantidade < qtd:
                raise ValueError(
                    f"Estoque insuficiente de '{produto.nome}': disponível {produto.quantidade}, pedido {qtd}."
                )

    venda.itens.clear()
    venda.itens.extend(itens)

    if venda.desconto and venda.desconto > venda.subtotal:
        raise ValueError("O desconto não pode ser maior que o valor dos produtos.")

    _movimenta_estoque(venda, -1)
