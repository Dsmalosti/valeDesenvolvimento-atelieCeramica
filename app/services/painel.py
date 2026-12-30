"""O que o painel destaca: o que precisa de atenção hoje e os primeiros passos de um ateliê novo.

Leis de UX aplicadas aqui:
- Von Restorff: o que é urgente aparece separado e destacado, não perdido no meio das tabelas.
- Zeigarnik: tarefas pela metade (primeiros passos, pendências) ficam visíveis até serem concluídas.
- Hick: poucas ações rápidas, as mais usadas, em vez do menu inteiro.
"""
from datetime import date, timedelta
from decimal import Decimal

from flask import url_for
from flask_login import current_user

from ..models import (
    Aluno, Despesa, Fornada, Forno, Material, Mensalidade, Orcamento, Produto, Usuario, Venda,
)
from ..tenancy import atelie_atual


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def pendencias():
    """Lista do que precisa de atenção, da mais urgente para a menos. Vazia = tudo em dia."""
    hoje = date.today()
    itens = []

    atrasadas = Mensalidade.query.filter(Mensalidade.data_pagamento.is_(None), Mensalidade.vencimento < hoje).all()
    if atrasadas:
        total = sum((Decimal(m.valor) for m in atrasadas), Decimal("0"))
        itens.append({"nivel": "urgente", "icone": "calendar",
                      "titulo": _plural(len(atrasadas), "mensalidade atrasada", "mensalidades atrasadas"),
                      "valor": total, "url": url_for("mensalidades.listar", status="Atrasada")})

    if current_user.is_admin:
        vencidas = Despesa.query.filter(Despesa.data_pagamento.is_(None), Despesa.vencimento < hoje).all()
        if vencidas:
            itens.append({"nivel": "urgente", "icone": "card",
                          "titulo": _plural(len(vencidas), "conta vencida", "contas vencidas"),
                          "valor": sum((Decimal(d.valor) for d in vencidas), Decimal("0")),
                          "url": url_for("despesas.listar", status="Atrasada")})
        semana = Despesa.query.filter(Despesa.data_pagamento.is_(None), Despesa.vencimento >= hoje,
                                      Despesa.vencimento <= hoje + timedelta(days=7)).all()
        if semana:
            itens.append({"nivel": "aviso", "icone": "card",
                          "titulo": _plural(len(semana), "conta vence", "contas vencem") + " nos próximos 7 dias",
                          "valor": sum((Decimal(d.valor) for d in semana), Decimal("0")),
                          "url": url_for("despesas.listar", status="A pagar")})

    baixos = Material.query.filter(Material.quantidade <= Material.estoque_minimo).count()
    if baixos:
        itens.append({"nivel": "aviso", "icone": "grid",
                      "titulo": _plural(baixos, "material abaixo do mínimo", "materiais abaixo do mínimo"),
                      "url": url_for("estoque.listar", baixo=1)})

    abertos = Orcamento.query.filter(Orcamento.status == "Aberto", Orcamento.validade.isnot(None),
                                     Orcamento.validade <= hoje + timedelta(days=3)).all()
    if abertos:
        vencidos = sum(1 for o in abertos if o.validade < hoje)
        titulo = _plural(len(abertos), "orçamento sem resposta", "orçamentos sem resposta")
        titulo += " vencendo" if not vencidos else f" ({vencidos} já venceu)" if vencidos == 1 else f" ({vencidos} já venceram)"
        itens.append({"nivel": "aviso", "icone": "receipt", "titulo": titulo,
                      "valor": sum((o.total for o in abertos), Decimal("0")),
                      "url": url_for("orcamentos.listar", status="Aberto")})

    fornadas_hoje = Fornada.query.filter(Fornada.data == hoje, Fornada.status.in_(["Planejada", "Em andamento"])).count()
    if fornadas_hoje:
        itens.append({"nivel": "info", "icone": "bolt",
                      "titulo": _plural(fornadas_hoje, "fornada marcada para hoje", "fornadas marcadas para hoje"),
                      "url": url_for("fornadas.listar")})
    return itens


def acoes_rapidas():
    """As tarefas mais comuns do dia a dia (Lei de Hick: poucas escolhas, decisão rápida)."""
    acoes = [
        ("cash", "Nova venda", url_for("vendas.nova")),
        ("user-check", "Chamada de hoje", url_for("presencas.chamada")),
        ("receipt", "Novo orçamento", url_for("orcamentos.novo")),
        ("grid", "Entrada no estoque", url_for("estoque.listar")),
    ]
    if current_user.is_admin:
        acoes.append(("card", "Lançar despesa", url_for("despesas.nova")))
    return [{"icone": i, "rotulo": r, "url": u} for i, r, u in acoes]


def primeiros_passos():
    """Checklist de um ateliê começando (Zeigarnik: a lista pela metade puxa a pessoa a terminar).
    Devolve None quando tudo já foi feito."""
    passos = [
        ("Cadastre as peças que você vende", "Catálogo", Produto.query.count() > 0, url_for("produtos.novo")),
        ("Cadastre seus materiais (argila, esmaltes...)", "Estoque", Material.query.count() > 0, url_for("estoque.novo")),
        ("Cadastre seu forno", "Fornos", Forno.query.count() > 0, url_for("fornos.novo")),
        ("Cadastre seus alunos", "Alunos", Aluno.query.count() > 0, url_for("alunos.novo")),
        ("Registre a primeira venda", "Vendas", Venda.query.count() > 0, url_for("vendas.nova")),
    ]
    if current_user.is_admin:
        equipe = Usuario.query.filter(Usuario.atelie_id == atelie_atual(), Usuario.id != current_user.id).count()
        passos.append(("Chame sua equipe para usar o sistema", "Usuários", equipe > 0, url_for("usuarios.novo")))
    feitos = sum(1 for p in passos if p[2])
    if feitos == len(passos):
        return None
    return {
        "passos": [{"texto": t, "tela": tela, "feito": f, "url": u} for t, tela, f, u in passos],
        "feitos": feitos,
        "total": len(passos),
        "porcento": round(feitos * 100 / len(passos)),
    }
