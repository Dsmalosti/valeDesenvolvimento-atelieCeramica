"""Busca geral (Ctrl+K): procura em todos os cadastros do ateliê de uma vez.

Aceita o jeito que a pessoa digitar (Lei de Postel): sem acento, maiúsculas ou minúsculas,
pedaço do nome, telefone sem pontuação, "#12" ou "12" para venda/orçamento pelo número.
O filtro por ateliê é automático (app/tenancy.py), então só aparecem dados do ateliê atual.
"""
import re
import unicodedata

from flask import url_for
from flask_login import current_user

from ..models import Aluno, Cliente, Fornecedor, Material, Orcamento, Precificacao, Produto, Professor, Venda, Turma

LIMITE_POR_GRUPO = 8


def normalizar(texto):
    """'Cerâmica JOSÉ' -> 'ceramica jose'."""
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


def _so_digitos(texto):
    return re.sub(r"\D", "", texto or "")


def _bate(termos, *campos, digitos=None):
    texto = normalizar(" ".join(c for c in campos if c))
    if all(t in texto for t in termos):
        return True
    return bool(digitos) and any(digitos in _so_digitos(c) for c in campos if c)


def _grupo(titulo, itens):
    return {"titulo": titulo, "itens": itens[:LIMITE_POR_GRUPO], "mais": max(0, len(itens) - LIMITE_POR_GRUPO)}


def buscar(consulta):
    consulta = (consulta or "").strip()
    termos = normalizar(consulta).split()
    if not termos:
        return []
    digitos = _so_digitos(consulta)
    digitos = digitos if len(digitos) >= 4 else None  # telefone: pelo menos 4 números
    numero = int(consulta.lstrip("#")) if consulta.lstrip("#").isdigit() else None

    grupos = []

    def procurar(titulo, modelo, campos, rotulo, link, detalhe=None, ordem=None):
        achados = []
        for obj in modelo.query.order_by(ordem if ordem is not None else modelo.id).all():
            if _bate(termos, *[getattr(obj, c) for c in campos], digitos=digitos):
                achados.append({"rotulo": rotulo(obj), "detalhe": detalhe(obj) if detalhe else "", "url": link(obj)})
        if achados:
            grupos.append(_grupo(titulo, achados))

    procurar("Clientes", Cliente, ("nome", "email", "telefone", "documento"), lambda c: c.nome,
             lambda c: url_for("clientes.editar", id=c.id), lambda c: c.telefone or c.email or "", Cliente.nome)
    procurar("Turmas", Turma, ("nome", "curso"), lambda t: t.nome,
             lambda t: url_for("turmas.detalhe", id=t.id), lambda t: t.quando or t.curso or "", Turma.nome)
    procurar("Alunos", Aluno, ("nome", "email", "telefone", "turma"), lambda a: a.nome,
             lambda a: url_for("alunos.ficha", id=a.id), lambda a: a.turma or a.telefone or "", Aluno.nome)
    procurar("Catálogo", Produto, ("nome", "categoria", "descricao"), lambda p: p.nome,
             lambda p: url_for("produtos.editar", id=p.id), lambda p: f"{p.quantidade} em estoque", Produto.nome)
    procurar("Estoque", Material, ("nome", "tipo", "fornecedor"), lambda m: m.nome,
             lambda m: url_for("estoque.editar", id=m.id), lambda m: m.tipo, Material.nome)
    procurar("Fornecedores", Fornecedor, ("nome", "contato", "telefone", "categoria", "observacoes"),
             lambda f: f.nome, lambda f: url_for("fornecedores.detalhe", id=f.id), lambda f: f.categoria or "",
             Fornecedor.nome)
    procurar("Professores", Professor, ("nome", "email", "telefone", "especialidade"), lambda p: p.nome,
             lambda p: url_for("professores.editar", id=p.id), lambda p: p.especialidade or "", Professor.nome)
    procurar("Precificação", Precificacao, ("nome",), lambda p: p.nome,
             lambda p: url_for("precificacao.detalhe", id=p.id), ordem=Precificacao.nome)

    # orçamentos e vendas: pelo número ou pelo nome do cliente
    orcamentos = [o for o in Orcamento.query.order_by(Orcamento.id.desc()).all()
                  if o.id == numero or _bate(termos, o.para_quem, o.contato, digitos=digitos)]
    if orcamentos:
        grupos.append(_grupo("Orçamentos", [
            {"rotulo": f"Orçamento #{o.id} · {o.para_quem}", "detalhe": o.status,
             "url": url_for("orcamentos.detalhe", id=o.id)} for o in orcamentos]))
    vendas = [v for v in Venda.query.order_by(Venda.id.desc()).all()
              if v.id == numero or (v.cliente and _bate(termos, v.cliente.nome))]
    if vendas:
        grupos.append(_grupo("Vendas", [
            {"rotulo": f"Venda #{v.id} · {v.cliente.nome if v.cliente else 'Consumidor'}",
             "detalhe": v.data.strftime("%d/%m/%Y"), "url": url_for("vendas.detalhe", id=v.id)} for v in vendas]))

    # telas do sistema pelo nome ("despesas", "chamada"...): atalho para quem não acha no menu
    telas = [(n, e) for n, e, admin in TELAS if not admin or current_user.is_admin]
    achadas = [{"rotulo": n, "detalhe": "tela do sistema", "url": url_for(e)} for n, e in telas
               if all(t in normalizar(n) for t in termos)]
    if achadas:
        grupos.insert(0, _grupo("Ir para", achadas))
    return grupos


TELAS = [
    ("Painel", "main.painel", False), ("Vendas", "vendas.listar", False), ("Nova venda", "vendas.nova", False),
    ("Relatório de vendas", "vendas.relatorio", False), ("Orçamentos", "orcamentos.listar", False),
    ("Novo orçamento", "orcamentos.novo", False), ("Clientes", "clientes.listar", False),
    ("Catálogo de produtos", "produtos.listar", False), ("Precificação de peças", "precificacao.listar", False),
    ("Alunos", "alunos.listar", False), ("Chamada (presenças)", "presencas.chamada", False),
    ("Mensalidades", "mensalidades.listar", False), ("Consumos dos alunos", "consumos.listar", False),
    ("Professores", "professores.listar", False), ("Fornadas", "fornadas.listar", False),
    ("Queima de terceiros", "queimas.listar", False), ("Fornos", "fornos.listar", False),
    ("Esmaltes", "esmaltes.listar", False), ("Estoque de materiais", "estoque.listar", False),
    ("Fornecedores", "fornecedores.listar", False), ("Assistente", "assistente.conversa", False),
    ("Financeiro", "financeiro.resumo", True), ("Fluxo de caixa", "financeiro.fluxo", True),
    ("Despesas e contas", "despesas.listar", True), ("Usuários e equipe", "usuarios.listar", True),
]
