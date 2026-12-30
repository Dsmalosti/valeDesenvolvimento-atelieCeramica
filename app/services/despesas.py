"""Despesas e compras de material.

Compra de material (material + quantidade + "dar entrada no estoque"): a quantidade entra no estoque e o
custo por unidade do material passa a ser o desta compra. Editar desfaz a entrada antiga e faz a nova;
excluir desfaz a entrada (se o estoque ainda tiver essa quantidade).
"""
import calendar
from decimal import Decimal

from ..extensions import db
from ..models import Despesa, Material, Professor
from ..models.despesa import CATEGORIAS_DESPESA, FORMULARIO_POR_CATEGORIA
from ..utils import checkbox, data, decimal, inteiro, texto


def desfazer_entrada(despesa):
    if despesa.entrou_estoque and despesa.material and despesa.quantidade:
        if despesa.material.quantidade < despesa.quantidade:
            raise ValueError(
                f"O estoque de {despesa.material.nome} já foi usado ({despesa.material.quantidade} "
                f"{despesa.material.unidade} restantes); não dá para desfazer a entrada de {despesa.quantidade}."
            )
        despesa.material.quantidade = despesa.material.quantidade - despesa.quantidade
    despesa.entrou_estoque = False


def salvar_despesa(despesa, form):
    desfazer_entrada(despesa)

    despesa.descricao = texto(form, "descricao")
    despesa.categoria = form.get("categoria") if form.get("categoria") in CATEGORIAS_DESPESA else "Outros"
    despesa.valor = decimal(form, "valor")
    if despesa.valor is None or despesa.valor <= 0:
        raise ValueError("Informe o valor da despesa.")
    despesa.vencimento = data(form, "vencimento")
    if not despesa.vencimento:
        raise ValueError("Informe o vencimento (ou a data da compra).")
    regras = FORMULARIO_POR_CATEGORIA.get(despesa.categoria, {})
    despesa.observacoes = texto(form, "observacoes")
    professor = None
    if regras.get("professor"):
        professor_id = inteiro(form, "professor_id")
        professor = db.session.get(Professor, professor_id) if professor_id else None
        despesa.fornecedor = professor.nome if professor else texto(form, "fornecedor")
    else:
        despesa.fornecedor = texto(form, "fornecedor")

    if checkbox(form, "ja_paga"):
        despesa.data_pagamento = data(form, "data_pagamento", despesa.vencimento)
        despesa.forma_pagamento = texto(form, "forma_pagamento")
    else:
        despesa.data_pagamento = None
        despesa.forma_pagamento = None

    material_id = inteiro(form, "material_id") if regras.get("material") else None
    material = db.session.get(Material, material_id) if material_id else None
    despesa.material_id = material.id if material else None
    despesa.material = material
    despesa.quantidade = decimal(form, "quantidade") if material else None
    if material and not despesa.descricao:
        despesa.descricao = f"Compra de {material.nome}"
    if not despesa.descricao and professor:
        despesa.descricao = f"Pagamento {professor.nome} {despesa.vencimento:%m/%Y}"
    if not despesa.descricao and despesa.categoria not in ("Material", "Outros", "Embalagens/frete"):
        despesa.descricao = f"{despesa.categoria} {despesa.vencimento:%m/%Y}"
    if not despesa.descricao:
        raise ValueError("Descreva a despesa.")
    if despesa.fornecedor and not professor and regras.get("favorecido"):
        from ..routes.fornecedores import garantir_fornecedor

        garantir_fornecedor(despesa.fornecedor, despesa.categoria)

    if material and checkbox(form, "dar_entrada"):
        if not despesa.quantidade or despesa.quantidade <= 0:
            raise ValueError("Informe a quantidade comprada para dar entrada no estoque.")
        material.quantidade = material.quantidade + despesa.quantidade
        material.custo_unitario = (despesa.valor / despesa.quantidade).quantize(Decimal("0.01"))
        despesa.entrou_estoque = True


def proximo_mes(d):
    ano, mes = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return d.replace(year=ano, month=mes, day=min(d.day, calendar.monthrange(ano, mes)[1]))


def repetir(despesa):
    """Cria a mesma conta para o mês seguinte (ex.: aluguel), em aberto e sem entrada no estoque."""
    vencimento = proximo_mes(despesa.vencimento)
    descricao = despesa.descricao
    mes_antigo = f"{despesa.vencimento:%m/%Y}"
    if descricao.endswith(mes_antigo):  # "Aluguel 01/2027" vira "Aluguel 02/2027"
        descricao = descricao[: -len(mes_antigo)] + f"{vencimento:%m/%Y}"
    copia = Despesa(
        descricao=descricao,
        categoria=despesa.categoria,
        valor=despesa.valor,
        vencimento=vencimento,
        fornecedor=despesa.fornecedor,
        observacoes=despesa.observacoes,
    )
    db.session.add(copia)
    return copia
