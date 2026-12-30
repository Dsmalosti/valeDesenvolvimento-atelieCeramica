from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import ItemPrecificacao, Material, Precificacao, Produto
from ..services.precificacao import custo_queima_por_kg, custos_fixos_mensais
from ..utils import decimal, inteiro, moeda, texto

bp = Blueprint("precificacao", __name__, url_prefix="/precificacao")


def _porcentagem(form, campo, rotulo):
    valor = decimal(form, campo, 0)
    if valor < 0 or valor >= 100:
        raise ValueError(f"{rotulo} precisa ficar entre 0 e 99%.")
    return valor


def _nao_negativo(form, campo, rotulo, padrao=None):
    valor = decimal(form, campo, padrao)
    if valor is not None and valor < 0:
        raise ValueError(f"{rotulo} não pode ser negativo.")
    return valor


def _ler_itens(form):
    itens = []
    for linha, (mid, qtd) in enumerate(zip(form.getlist("item_material"), form.getlist("item_quantidade")), start=1):
        mid = (mid or "").strip()
        if not mid:
            continue
        material = db.session.get(Material, int(mid)) if mid.isdigit() else None
        if material is None:
            raise ValueError(f"Material da linha {linha} não encontrado.")
        quantidade = decimal({"q": qtd}, "q")
        if quantidade is None or quantidade <= 0:
            raise ValueError(f"Informe quanto de '{material.nome}' a peça usa.")
        itens.append(ItemPrecificacao(material=material, descricao=material.nome, unidade=material.unidade,
                                      quantidade=quantidade, custo_unitario=material.custo_unitario or 0))
    return itens


def _preencher(p, form):
    p.nome = texto(form, "nome")
    if not p.nome:
        raise ValueError("Dê um nome para a peça.")
    p.produto_id = inteiro(form, "produto_id")
    if p.produto_id and not db.session.get(Produto, p.produto_id):
        raise ValueError("Peça do catálogo não encontrada.")
    p.peso_kg = _nao_negativo(form, "peso_kg", "O peso")
    p.custo_queima_kg = _nao_negativo(form, "custo_queima_kg", "O custo da queima")
    p.queimas = inteiro(form, "queimas", 0)
    if p.queimas < 0 or p.queimas > 10:
        raise ValueError("Número de queimas inválido.")
    p.horas = _nao_negativo(form, "horas", "As horas de trabalho")
    p.valor_hora = _nao_negativo(form, "valor_hora", "O valor da hora")
    p.outros_custos = _nao_negativo(form, "outros_custos", "Outros custos", 0)
    p.custo_fixo = _nao_negativo(form, "custo_fixo", "Os custos fixos por peça", 0)
    p.perda_pct = _porcentagem(form, "perda_pct", "A perda")
    p.margem_pct = _porcentagem(form, "margem_pct", "A margem")
    p.taxa_pct = _porcentagem(form, "taxa_pct", "As taxas")
    if p.margem_pct + p.taxa_pct >= 100:
        raise ValueError("Margem + taxas precisam somar menos de 100%.")
    p.preco_final = _nao_negativo(form, "preco_final", "O preço")
    p.observacoes = texto(form, "observacoes")
    itens = _ler_itens(form)
    p.itens.clear()
    p.itens.extend(itens)


def _render_form(p):
    custo_fixo_mes, inicio, fim = custos_fixos_mensais()
    queima_kg, n_fornadas = custo_queima_por_kg()
    return render_template(
        "precificacao/form.html", p=p,
        materiais=Material.query.order_by(Material.tipo, Material.nome).all(),
        produtos_opcoes=[(x.id, x.nome) for x in Produto.query.filter_by(ativo=True).order_by(Produto.nome)],
        custo_fixo_mes=custo_fixo_mes, queima_kg=queima_kg, n_fornadas=n_fornadas,
    )


@bp.route("/")
def listar():
    busca = request.args.get("q", "").strip()
    query = Precificacao.query
    if busca:
        query = query.filter(Precificacao.nome.ilike(f"%{busca}%"))
    return render_template("precificacao/listar.html", lista=query.order_by(Precificacao.nome).all(), busca=busca)


@bp.route("/<int:id>")
def detalhe(id):
    p = db.get_or_404(Precificacao, id)
    mudaram = [i for i in p.itens if i.material and (i.material.custo_unitario or 0) != i.custo_unitario]
    return render_template("precificacao/detalhe.html", p=p, mudaram=mudaram)


@bp.route("/nova", methods=["GET", "POST"])
def nova():
    queima_kg, _ = custo_queima_por_kg()
    p = Precificacao(queimas=2, custo_queima_kg=queima_kg, perda_pct=10, margem_pct=30, taxa_pct=0, outros_custos=0,
                     custo_fixo=0)
    produto = db.session.get(Produto, request.args.get("produto_id", type=int) or 0)
    if produto:
        p.produto_id, p.nome = produto.id, produto.nome
    if request.method == "POST":
        try:
            _preencher(p, request.form)
            db.session.add(p)
            db.session.commit()
            flash("Precificação salva.", "sucesso")
            return redirect(url_for("precificacao.detalhe", id=p.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(p)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    p = db.get_or_404(Precificacao, id)
    if request.method == "POST":
        try:
            _preencher(p, request.form)
            db.session.commit()
            flash("Precificação atualizada.", "sucesso")
            return redirect(url_for("precificacao.detalhe", id=p.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(p)


@bp.route("/<int:id>/atualizar-custos", methods=["POST"])
def atualizar_custos(id):
    p = db.get_or_404(Precificacao, id)
    for item in p.itens:
        if item.material:
            item.custo_unitario = item.material.custo_unitario or 0
            item.descricao, item.unidade = item.material.nome, item.material.unidade
    db.session.commit()
    flash("Custos dos materiais atualizados com os valores do estoque.", "sucesso")
    return redirect(url_for("precificacao.detalhe", id=p.id))


@bp.route("/<int:id>/aplicar", methods=["POST"])
def aplicar(id):
    """Leva custo e preço para a peça do catálogo (cria a peça se ainda não houver)."""
    p = db.get_or_404(Precificacao, id)
    if p.preco is None:
        flash("Não há preço para aplicar: confira margem e taxas.", "erro")
        return redirect(url_for("precificacao.detalhe", id=p.id))
    if p.produto:
        p.produto.custo, p.produto.preco = p.custo_total, p.preco
        msg = f"Catálogo atualizado: '{p.produto.nome}' com custo {moeda(p.custo_total)} e preço {moeda(p.preco)}."
    else:
        p.produto = Produto(nome=p.nome, preco=p.preco, custo=p.custo_total, quantidade=0, ativo=True)
        msg = f"'{p.nome}' foi criado no catálogo (com estoque 0)."
    db.session.commit()
    flash(msg, "sucesso")
    return redirect(url_for("precificacao.detalhe", id=p.id))


@bp.route("/<int:id>/duplicar", methods=["POST"])
def duplicar(id):
    o = db.get_or_404(Precificacao, id)
    copia = Precificacao(nome=f"{o.nome} (cópia)", peso_kg=o.peso_kg, custo_queima_kg=o.custo_queima_kg,
                         queimas=o.queimas, horas=o.horas, valor_hora=o.valor_hora, outros_custos=o.outros_custos,
                         custo_fixo=o.custo_fixo, perda_pct=o.perda_pct, margem_pct=o.margem_pct, taxa_pct=o.taxa_pct,
                         observacoes=o.observacoes)
    copia.itens = [ItemPrecificacao(material_id=i.material_id, descricao=i.descricao, unidade=i.unidade,
                                    quantidade=i.quantidade, custo_unitario=i.custo_unitario) for i in o.itens]
    db.session.add(copia)
    db.session.commit()
    flash("Cópia criada: ajuste o que mudar na peça nova.", "sucesso")
    return redirect(url_for("precificacao.editar", id=copia.id))


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    p = db.get_or_404(Precificacao, id)
    db.session.delete(p)
    db.session.commit()
    flash("Precificação excluída (a peça do catálogo não foi alterada).", "sucesso")
    return redirect(url_for("precificacao.listar"))
