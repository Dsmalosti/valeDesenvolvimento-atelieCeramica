"""Ferramentas de estoque de materiais."""
from decimal import Decimal

from ...extensions import db
from ...models import Despesa, Material
from ..datas import hoje
from ..materiais import adivinhar_tipo, converter, encontrar_por_nome, fmt_moeda, fmt_qtd
from .base import Ferramenta, confirmar, escolher, mensagem, numero, registrar, sim, texto

UNIDADES = ["kg", "g", "L", "ml", "un"]


def _materiais():
    return Material.query.order_by(Material.nome).all()


def _linha(m):
    linha = f"• {m.nome}: {fmt_qtd(m.quantidade, m.unidade)}"
    if m.estoque_minimo:
        linha += f" (mín. {fmt_qtd(m.estoque_minimo, m.unidade)})"
        if m.abaixo_do_minimo:
            linha += " ← abaixo do mínimo"
    return linha


def _resolver_material(nome_ferramenta, dados, permitir_novo):
    """Devolve (material, None) ou (None, resultado para responder)."""
    if dados.get("material_id"):
        material = db.session.get(Material, int(dados["material_id"]))
        if material is None:
            return None, mensagem("Esse material não existe mais no estoque.")
        return material, None
    if dados.get("material_novo"):
        return None, None
    nome = texto(dados, "material")
    if not nome:
        return None, mensagem("De qual material?")
    candidatos = encontrar_por_nome(nome, _materiais())
    if len(candidatos) == 1:
        return candidatos[0], None
    if len(candidatos) > 1:
        opcoes = [(f"{m.nome} ({fmt_qtd(m.quantidade, m.unidade)})", {"material_id": m.id}) for m in candidatos[:8]]
        if permitir_novo:
            opcoes.append((f"Cadastrar *{nome}* como material novo", {"material_novo": True}))
        return None, escolher(nome_ferramenta, dados, opcoes, f"Achei mais de um material para *{nome}*. Qual deles?")
    if permitir_novo:
        dados["material_novo"] = True
        return None, None
    return None, mensagem(f"Não achei *{nome}* no estoque. Confira o nome com _quanto tem de ..._")


# ---------- entrada ----------

def preparar_entrada(dados, usuario):
    qtd = numero(dados, "quantidade")
    if not qtd or qtd <= 0:
        return mensagem(f"Quanto chegou de *{texto(dados, 'material') or 'material'}*? Ex.: _20 kg_")
    material, resposta = _resolver_material("entrada_estoque", dados, permitir_novo=True)
    if resposta:
        return resposta
    unidade = dados.get("unidade") if dados.get("unidade") in UNIDADES else None
    avisos = []

    if material is None:
        nome = texto(dados, "material")
        unidade = unidade or "kg"
        dados["novo"] = {"nome": nome[:1].upper() + nome[1:], "tipo": adivinhar_tipo(nome), "unidade": unidade}
        dados["qtd_final"] = str(qtd)
        resumo = (
            f"Não achei *{dados['novo']['nome']}* no estoque. Cadastrar como material novo?\n"
            f"Tipo: {dados['novo']['tipo']} · unidade: {unidade} · quantidade inicial: {fmt_qtd(qtd, unidade)}"
        )
    else:
        try:
            convertida = converter(qtd, unidade, material.unidade)
        except ValueError:
            return mensagem(f"*{material.nome}* é controlado em *{material.unidade}*. Quanto deu em {material.unidade}?")
        if convertida != qtd:
            avisos.append(f"({fmt_qtd(qtd, unidade)} = {fmt_qtd(convertida, material.unidade)})")
        dados["material_id"] = material.id
        dados["qtd_final"] = str(convertida)
        atual = material.quantidade or Decimal(0)
        resumo = (
            f"Dar entrada de *{fmt_qtd(convertida, material.unidade)}* em *{material.nome}*?\n"
            f"Estoque: {fmt_qtd(atual, material.unidade)} → {fmt_qtd(atual + convertida, material.unidade)}"
        )

    valor = numero(dados, "valor_total")
    if valor and valor > 0:
        if usuario.is_admin:
            situacao = "a pagar, vencendo hoje" if sim(dados, "a_pagar") else "paga hoje"
            linha = f"Lançar a compra de *{fmt_moeda(valor)}* em Despesas (Material), {situacao}"
            if texto(dados, "fornecedor"):
                linha += f", fornecedor {texto(dados, 'fornecedor')}"
            resumo += "\n" + linha + "."
            dados["lancar_despesa"] = True
        else:
            avisos.append("O valor não vai para Despesas: só administradores lançam compras.")
            dados["lancar_despesa"] = False
    if avisos:
        resumo += "\n" + "\n".join(avisos)
    return confirmar("entrada_estoque", dados, resumo)


def executar_entrada(dados, usuario):
    qtd = Decimal(dados["qtd_final"])
    if dados.get("material_id"):
        material = db.session.get(Material, int(dados["material_id"]))
        if material is None:
            return "Esse material não existe mais no estoque. Nada foi alterado."
    else:
        novo = dados["novo"]
        material = next((m for m in _materiais() if m.nome.lower() == novo["nome"].lower()), None)
        if material is None:
            material = Material(nome=novo["nome"][:120], tipo=novo["tipo"], unidade=novo["unidade"],
                                quantidade=Decimal(0), estoque_minimo=Decimal(0), custo_unitario=Decimal(0))
            db.session.add(material)

    material.quantidade = (material.quantidade or Decimal(0)) + qtd
    resposta = f"Pronto! Entrada de {fmt_qtd(qtd, material.unidade)} em *{material.nome}*."
    fornecedor = texto(dados, "fornecedor", 120)
    if fornecedor and not material.fornecedor:
        material.fornecedor = fornecedor
    valor = numero(dados, "valor_total")
    if dados.get("lancar_despesa") and valor and usuario.is_admin:
        dia = hoje()
        db.session.add(Despesa(
            descricao=f"Compra de {material.nome}"[:150], categoria="Material", valor=valor,
            vencimento=dia, data_pagamento=None if sim(dados, "a_pagar") else dia,
            fornecedor=fornecedor, observacoes="Lançada pelo assistente",
            material=material, quantidade=qtd, entrou_estoque=True,
        ))
        material.custo_unitario = (valor / qtd).quantize(Decimal("0.01"))
        resposta += f" Compra de {fmt_moeda(valor)} lançada em Despesas."
    return resposta + f"\nEstoque agora: {fmt_qtd(material.quantidade, material.unidade)}."


# ---------- saída ----------

def preparar_saida(dados, usuario):
    qtd = numero(dados, "quantidade")
    if not qtd or qtd <= 0:
        return mensagem(f"Quanto saiu de *{texto(dados, 'material') or 'material'}*? Ex.: _2 kg_")
    material, resposta = _resolver_material("saida_estoque", dados, permitir_novo=False)
    if resposta:
        return resposta
    unidade = dados.get("unidade") if dados.get("unidade") in UNIDADES else None
    try:
        convertida = converter(qtd, unidade, material.unidade)
    except ValueError:
        return mensagem(f"*{material.nome}* é controlado em *{material.unidade}*. Quanto deu em {material.unidade}?")
    atual = material.quantidade or Decimal(0)
    if convertida > atual:
        return mensagem(f"Só tem {fmt_qtd(atual, material.unidade)} de *{material.nome}*. Não dá para dar baixa de {fmt_qtd(convertida, material.unidade)}.")
    dados["material_id"] = material.id
    dados["qtd_final"] = str(convertida)
    depois = atual - convertida
    resumo = (
        f"Dar baixa de *{fmt_qtd(convertida, material.unidade)}* em *{material.nome}*?\n"
        f"Estoque: {fmt_qtd(atual, material.unidade)} → {fmt_qtd(depois, material.unidade)}"
    )
    if convertida != qtd:
        resumo += f"\n({fmt_qtd(qtd, unidade)} = {fmt_qtd(convertida, material.unidade)})"
    if material.estoque_minimo and depois <= material.estoque_minimo:
        resumo += f"\nAtenção: vai ficar abaixo do mínimo ({fmt_qtd(material.estoque_minimo, material.unidade)})."
    return confirmar("saida_estoque", dados, resumo)


def executar_saida(dados, usuario):
    material = db.session.get(Material, int(dados["material_id"]))
    if material is None:
        return "Esse material não existe mais no estoque. Nada foi alterado."
    qtd = Decimal(dados["qtd_final"])
    atual = material.quantidade or Decimal(0)
    if qtd > atual:
        return f"O estoque mudou: só tem {fmt_qtd(atual, material.unidade)} de {material.nome}. Nada foi alterado."
    material.quantidade = atual - qtd
    resposta = (f"Pronto! Baixa de {fmt_qtd(qtd, material.unidade)} em *{material.nome}*.\n"
                f"Estoque agora: {fmt_qtd(material.quantidade, material.unidade)}.")
    if material.estoque_minimo and material.quantidade <= material.estoque_minimo:
        resposta += f"\nAtenção: abaixo do mínimo ({fmt_qtd(material.estoque_minimo, material.unidade)})."
    return resposta


# ---------- consultas ----------

def consultar_estoque(dados, usuario):
    materiais = _materiais()
    nome = texto(dados, "material")
    if nome:
        candidatos = encontrar_por_nome(nome, materiais)
        if not candidatos:
            return f"Não achei *{nome}* no estoque."
        return "\n".join(_linha(m) for m in candidatos[:15])
    if not materiais:
        return "Ainda não há materiais cadastrados no estoque."
    baixos = [m for m in materiais if m.estoque_minimo and m.abaixo_do_minimo]
    valor = sum((m.valor_em_estoque for m in materiais), Decimal(0))
    resposta = f"Há {len(materiais)} materiais no estoque, valendo {fmt_moeda(valor)} pelo custo de compra."
    if baixos:
        resposta += "\n\nAbaixo do mínimo:\n" + "\n".join(_linha(m) for m in baixos[:10])
    else:
        resposta += "\nNenhum está abaixo do mínimo."
    return resposta


def materiais_para_repor(dados, usuario):
    baixos = [m for m in _materiais() if m.estoque_minimo and m.abaixo_do_minimo]
    if not baixos:
        return "Nada abaixo do mínimo agora."
    linhas = []
    for m in baixos[:15]:
        falta = m.estoque_minimo - (m.quantidade or 0)
        linha = f"• {m.nome}: tem {fmt_qtd(m.quantidade, m.unidade)}, mínimo {fmt_qtd(m.estoque_minimo, m.unidade)}"
        if falta > 0:
            linha += f" (faltam {fmt_qtd(falta, m.unidade)})"
        linhas.append(linha)
    return "Para repor:\n" + "\n".join(linhas)


# ---------- catálogo ----------

CAMPO_MATERIAL = {"type": "string", "description": "Nome do material (argila, esmalte, óxido, matéria-prima, embalagem...)."}
CAMPO_UNIDADE = {"type": "string", "enum": UNIDADES, "description": "Unidade da quantidade informada. Omita se não foi dita."}

registrar(Ferramenta(
    nome="entrada_estoque", titulo="Entrada de material", area="Estoque",
    descricao=("Registra material que chegou ou foi comprado (argila, esmalte, óxido, embalagem...) e soma ao estoque. "
               "Se o usuário disser quanto pagou, informe valor_total: para administradores a compra também entra em Despesas. "
               "Use esta ferramenta (e não lancar_despesa) para compras de material de estoque."),
    campos={
        "material": CAMPO_MATERIAL,
        "quantidade": {"type": "number", "description": "Quantidade total que chegou (2 sacos de 15 kg = 30)."},
        "unidade": CAMPO_UNIDADE,
        "valor_total": {"type": "number", "description": "Valor total pago pela compra, em reais."},
        "fornecedor": {"type": "string", "description": "Fornecedor ou loja."},
        "a_pagar": {"type": "boolean", "description": "true se ainda não foi pago (boleto, a prazo)."},
    },
    obrigatorios=["material", "quantidade"],
    preparar=preparar_entrada, executar=executar_entrada,
    exemplos=["chegaram 20 kg de argila branca, paguei 190", "comprei 2 sacos de 15 kg de argila vermelha, boleto de 210"],
))

registrar(Ferramenta(
    nome="saida_estoque", titulo="Saída de material", area="Estoque",
    descricao="Dá baixa em material usado, gasto, perdido ou descartado no ateliê.",
    campos={
        "material": CAMPO_MATERIAL,
        "quantidade": {"type": "number", "description": "Quantidade que saiu."},
        "unidade": CAMPO_UNIDADE,
    },
    obrigatorios=["material", "quantidade"],
    preparar=preparar_saida, executar=executar_saida,
    exemplos=["usei 2,5 kg de argila branca", "perdemos 500 g de esmalte azul"],
))

registrar(Ferramenta(
    nome="consultar_estoque", titulo="Consultar estoque", area="Estoque", tipo="consulta",
    descricao="Mostra quanto há de um material (ou de todos com aquele nome) ou, sem material, um resumo do estoque.",
    campos={"material": {"type": "string", "description": "Nome do material. Omita para ver o resumo geral."}},
    executar=consultar_estoque,
    exemplos=["quanto tem de argila?", "como está o estoque?"],
))

registrar(Ferramenta(
    nome="materiais_para_repor", titulo="Materiais para repor", area="Estoque", tipo="consulta",
    descricao="Lista os materiais abaixo do estoque mínimo e quanto falta de cada um.",
    executar=materiais_para_repor,
    exemplos=["o que está acabando?", "o que preciso comprar?"],
))
