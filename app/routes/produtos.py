from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import ItemOrcamento, ItemVenda, Precificacao, Produto
from ..utils import checkbox, com_proximo_passo, decimal, inteiro, texto

bp = Blueprint("produtos", __name__, url_prefix="/produtos")


def _preencher(produto, form):
    produto.nome = texto(form, "nome")
    if not produto.nome:
        raise ValueError("Informe o nome do produto.")
    produto.categoria = texto(form, "categoria")
    produto.descricao = texto(form, "descricao")
    produto.preco = decimal(form, "preco", 0)
    produto.custo = decimal(form, "custo", 0)
    produto.quantidade = inteiro(form, "quantidade", 0)
    if produto.preco < 0 or produto.custo < 0 or produto.quantidade < 0:
        raise ValueError("Preço, custo e quantidade não podem ser negativos.")
    produto.ativo = checkbox(form, "ativo")


@bp.route("/")
def listar():
    busca = request.args.get("q", "").strip()
    query = Produto.query
    if busca:
        like = f"%{busca}%"
        query = query.filter(db.or_(Produto.nome.ilike(like), Produto.categoria.ilike(like)))
    produtos = query.order_by(Produto.nome).all()
    return render_template("produtos/listar.html", produtos=produtos, busca=busca)


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    produto = Produto(ativo=True)
    if request.method == "POST":
        try:
            _preencher(produto, request.form)
            db.session.add(produto)
            db.session.commit()
            flash(com_proximo_passo("Produto cadastrado.", "Calcular o preço certo desta peça",
                                    url_for("precificacao.nova", produto_id=produto.id)), "sucesso")
            return redirect(url_for("produtos.listar"))
        except ValueError as e:
            flash(str(e), "erro")
    return render_template("produtos/form.html", produto=produto)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    produto = db.get_or_404(Produto, id)
    if request.method == "POST":
        try:
            _preencher(produto, request.form)
            db.session.commit()
            flash("Produto atualizado.", "sucesso")
            return redirect(url_for("produtos.listar"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return render_template("produtos/form.html", produto=produto)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    produto = db.get_or_404(Produto, id)
    if ItemVenda.query.filter_by(produto_id=produto.id).first():
        flash("Este produto aparece em vendas. Desative-o em vez de excluir.", "erro")
        return redirect(url_for("produtos.listar"))
    # orçamentos e precificações guardam a descrição: só perdem a ligação com o catálogo
    for item in ItemOrcamento.query.filter_by(produto_id=produto.id):
        item.produto_id = None
    for prec in Precificacao.query.filter_by(produto_id=produto.id):
        prec.produto_id = None
    db.session.delete(produto)
    db.session.commit()
    flash("Produto excluído.", "sucesso")
    return redirect(url_for("produtos.listar"))
