"""O que o assistente faz no estoque. Primeiro monta um "plano" e pede confirmação; só grava em executar()."""
from datetime import date
from decimal import Decimal

from ..extensions import db
from ..models import Despesa, Material
from .materiais import adivinhar_tipo, converter, encontrar_material, fmt_moeda, fmt_qtd

RODAPE_CONFIRMAR = "\n\nResponda *SIM* para confirmar ou *NÃO* para cancelar."
NOVO = 0  # opção "cadastrar material novo" na lista de escolha


def _todos_materiais():
    return Material.query.order_by(Material.nome).all()


def _linha_material(m):
    linha = f"• {m.nome}: {fmt_qtd(m.quantidade, m.unidade)}"
    if m.estoque_minimo:
        linha += f" (mín. {fmt_qtd(m.estoque_minimo, m.unidade)})"
    if m.abaixo_do_minimo and m.estoque_minimo:
        linha += " ← abaixo do mínimo"
    return linha


# ---------- entrada / saída ----------

def planejar_movimento(intencao, usuario, material=None, forcar_novo=False):
    """Devolve um destes:
    {"tipo": "mensagem", "texto": ...}                      → só responder
    {"tipo": "escolher", "opcoes": [ids], "texto": ...}     → perguntar qual material
    {"tipo": "confirmar", "plano": {...}, "texto": ...}      → pedir SIM/NÃO
    """
    acao = intencao["acao"]
    nome = intencao.get("material")
    qtd = intencao.get("quantidade")
    verbo = "chegou" if acao == "entrada" else "saiu"

    if not nome and material is None:
        exemplo = "chegaram 20 kg de argila branca" if acao == "entrada" else "usei 2 kg de argila branca"
        return {"tipo": "mensagem", "texto": f"De qual material? Ex.: _{exemplo}_"}
    if qtd is None or qtd <= 0:
        return {"tipo": "mensagem", "texto": f"Quanto {verbo} de *{nome or material.nome}*? Ex.: _20 kg_"}

    if material is None and not forcar_novo:
        candidatos = encontrar_material(nome, _todos_materiais())
        if len(candidatos) == 1:
            material = candidatos[0]
        elif len(candidatos) > 1:
            opcoes = [m.id for m in candidatos[:8]]
            linhas = [f"{i}) {m.nome} ({fmt_qtd(m.quantidade, m.unidade)})" for i, m in enumerate(candidatos[:8], 1)]
            if acao == "entrada":
                opcoes.append(NOVO)
                linhas.append(f"{len(opcoes)}) Cadastrar *{nome}* como material novo")
            texto = f"Achei mais de um material para *{nome}*. Qual deles?\n" + "\n".join(linhas)
            return {"tipo": "escolher", "opcoes": opcoes, "texto": texto + "\n\nResponda com o número."}
        elif acao == "saida":
            return {"tipo": "mensagem", "texto": f"Não achei *{nome}* no estoque. Confira o nome em _estoque_."}

    plano = {
        "acao": acao,
        "material_id": material.id if material is not None else None,
        "novo": None,
        "valor": None,
        "fornecedor": intencao.get("fornecedor"),
        "a_pagar": bool(intencao.get("a_pagar")),
        "lancar_despesa": False,
    }
    avisos = []

    if material is None:
        # material novo (só na entrada)
        unidade = intencao.get("unidade") or "kg"
        plano["novo"] = {"nome": nome[:1].upper() + nome[1:], "tipo": adivinhar_tipo(nome), "unidade": unidade}
        plano["quantidade"] = str(qtd)
        nome_mat = plano["novo"]["nome"]
        texto = (
            f"Não achei *{nome_mat}* no estoque. Cadastrar como material novo?\n"
            f"Tipo: {plano['novo']['tipo']} · unidade: {unidade} · quantidade inicial: {fmt_qtd(qtd, unidade)}"
        )
        unidade_final = unidade
    else:
        try:
            qtd_convertida = converter(qtd, intencao.get("unidade"), material.unidade)
        except ValueError:
            return {
                "tipo": "mensagem",
                "texto": (
                    f"*{material.nome}* é controlado em *{material.unidade}*, e você mandou em "
                    f"{intencao.get('unidade')}. Quanto deu em {material.unidade}?"
                ),
            }
        if qtd_convertida != qtd:
            avisos.append(f"({fmt_qtd(qtd, intencao.get('unidade'))} = {fmt_qtd(qtd_convertida, material.unidade)})")
        qtd = qtd_convertida
        plano["quantidade"] = str(qtd)
        nome_mat = material.nome
        unidade_final = material.unidade
        atual = material.quantidade or Decimal(0)
        if acao == "entrada":
            depois = atual + qtd
            texto = f"Dar entrada de *{fmt_qtd(qtd, unidade_final)}* em *{nome_mat}*?"
        else:
            if qtd > atual:
                return {
                    "tipo": "mensagem",
                    "texto": f"Só tem {fmt_qtd(atual, unidade_final)} de *{nome_mat}*. Não dá para dar baixa de {fmt_qtd(qtd, unidade_final)}.",
                }
            depois = atual - qtd
            texto = f"Dar baixa de *{fmt_qtd(qtd, unidade_final)}* em *{nome_mat}*?"
            if material.estoque_minimo and depois <= material.estoque_minimo:
                avisos.append(f"Atenção: vai ficar abaixo do mínimo ({fmt_qtd(material.estoque_minimo, unidade_final)}).")
        texto += f"\nEstoque: {fmt_qtd(atual, unidade_final)} → {fmt_qtd(depois, unidade_final)}"

    valor = intencao.get("valor") if acao == "entrada" else None
    if valor:
        if usuario.is_admin:
            plano["valor"] = str(Decimal(valor).quantize(Decimal("0.01")))
            plano["lancar_despesa"] = True
            situacao = "a pagar, vencendo hoje" if plano["a_pagar"] else "paga hoje"
            linha = f"Lançar a compra de *{fmt_moeda(valor)}* em Despesas (Material), {situacao}"
            if plano["fornecedor"]:
                linha += f", fornecedor {plano['fornecedor']}"
            texto += "\n" + linha + "."
        else:
            avisos.append("O valor não vai para Despesas: só administradores lançam compras.")

    if avisos:
        texto += "\n" + "\n".join(avisos)
    return {"tipo": "confirmar", "plano": plano, "texto": texto + RODAPE_CONFIRMAR}


def executar(plano, usuario):
    """Grava o plano confirmado. Devolve o texto de resposta. Quem chama faz o commit."""
    qtd = Decimal(plano["quantidade"])
    if plano["material_id"]:
        material = db.session.get(Material, plano["material_id"])
        if material is None:
            return "Esse material não existe mais no estoque. Nada foi alterado."
    elif plano.get("novo") and plano["acao"] == "entrada":
        novo = plano["novo"]
        existente = next((m for m in _todos_materiais() if m.nome.lower() == novo["nome"].lower()), None)
        material = existente or Material(
            nome=novo["nome"], tipo=novo["tipo"], unidade=novo["unidade"],
            quantidade=Decimal(0), estoque_minimo=Decimal(0), custo_unitario=Decimal(0),
        )
        if existente is None:
            db.session.add(material)
    else:
        return "Não consegui entender o pedido. Nada foi alterado."

    atual = material.quantidade or Decimal(0)
    if plano["acao"] == "saida":
        if qtd > atual:
            return f"O estoque mudou: só tem {fmt_qtd(atual, material.unidade)} de {material.nome}. Nada foi alterado."
        material.quantidade = atual - qtd
        texto = f"Pronto! Baixa de {fmt_qtd(qtd, material.unidade)} em *{material.nome}*."
    else:
        material.quantidade = atual + qtd
        texto = f"Pronto! Entrada de {fmt_qtd(qtd, material.unidade)} em *{material.nome}*."
        if plano.get("fornecedor") and not material.fornecedor:
            material.fornecedor = plano["fornecedor"][:120]
        if plano.get("lancar_despesa") and plano.get("valor") and usuario.is_admin:
            valor = Decimal(plano["valor"])
            hoje = date.today()
            db.session.add(Despesa(
                descricao=f"Compra de {material.nome}"[:150],
                categoria="Material",
                valor=valor,
                vencimento=hoje,
                data_pagamento=None if plano.get("a_pagar") else hoje,
                fornecedor=(plano.get("fornecedor") or None),
                observacoes="Lançada pelo assistente",
                material=material,
                quantidade=qtd,
                entrou_estoque=True,
            ))
            material.custo_unitario = (valor / qtd).quantize(Decimal("0.01"))
            texto += f" Compra de {fmt_moeda(valor)} lançada em Despesas."

    texto += f"\nEstoque agora: {fmt_qtd(material.quantidade, material.unidade)}."
    if plano["acao"] == "saida" and material.estoque_minimo and material.quantidade <= material.estoque_minimo:
        texto += f"\nAtenção: abaixo do mínimo ({fmt_qtd(material.estoque_minimo, material.unidade)})."
    return texto


# ---------- consultas ----------

def consultar(intencao):
    materiais = _todos_materiais()
    nome = intencao.get("material")
    if not materiais:
        return "Ainda não há materiais cadastrados no estoque."
    if not nome:
        baixos = [m for m in materiais if m.estoque_minimo and m.abaixo_do_minimo]
        valor = sum((m.valor_em_estoque for m in materiais), Decimal(0))
        texto = f"Há {len(materiais)} materiais no estoque, valendo {fmt_moeda(valor)} pelo custo de compra."
        if baixos:
            texto += "\n\nAbaixo do mínimo:\n" + "\n".join(_linha_material(m) for m in baixos[:10])
        else:
            texto += "\nNenhum está abaixo do mínimo."
        return texto + "\n\nPara ver um material: _quanto tem de argila?_"
    candidatos = encontrar_material(nome, materiais)
    if not candidatos:
        return (
            f"Não achei *{nome}* no estoque.\n"
            "Por enquanto eu cuido só do estoque de materiais. Mande _ajuda_ para ver exemplos."
        )
    return "\n".join(_linha_material(m) for m in candidatos[:10])


def repor():
    baixos = [m for m in _todos_materiais() if m.estoque_minimo and m.abaixo_do_minimo]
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


AJUDA = """Oi! Eu cuido do estoque de materiais. Você pode mandar, por exemplo:

• _chegaram 20 kg de argila branca, paguei 190_
• _comprei 2 sacos de 15 kg de argila vermelha, boleto de 210_
• _usei 2,5 kg de argila branca_
• _quanto tem de esmalte?_
• _o que está acabando?_

Antes de mudar qualquer coisa eu mostro o resumo e espero o seu *SIM*."""
