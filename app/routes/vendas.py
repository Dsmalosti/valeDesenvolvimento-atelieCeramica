from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Cliente, Produto, Venda
from ..models.venda import FORMAS_PAGAMENTO, STATUS_VENDA
from ..services.relatorios import fim_do_mes, inicio_do_mes, relatorio_vendas
from ..services.vendas import devolver_estoque, salvar_venda
from ..utils import data

bp = Blueprint("vendas", __name__, url_prefix="/vendas")


def _periodo():
    """Lê ?inicio=&fim= da URL; padrão = mês atual."""
    try:
        inicio = data(request.args, "inicio", inicio_do_mes())
        fim = data(request.args, "fim", fim_do_mes())
    except ValueError:
        inicio, fim = inicio_do_mes(), fim_do_mes()
    return inicio, fim


def _render_form(venda):
    clientes = Cliente.query.filter_by(ativo=True).order_by(Cliente.nome).all()
    produtos = Produto.query.filter_by(ativo=True).order_by(Produto.nome).all()
    return render_template(
        "vendas/form.html",
        venda=venda,
        clientes=clientes,
        produtos=produtos,
        formas=FORMAS_PAGAMENTO,
        status_lista=STATUS_VENDA,
    )


@bp.route("/")
def listar():
    inicio, fim = _periodo()
    status = request.args.get("status", "")
    query = Venda.query.filter(Venda.data >= inicio, Venda.data <= fim)
    if status:
        query = query.filter_by(status=status)
    vendas = query.order_by(Venda.data.desc(), Venda.id.desc()).all()
    return render_template(
        "vendas/listar.html", vendas=vendas, inicio=inicio, fim=fim, status=status, status_lista=STATUS_VENDA
    )


@bp.route("/relatorio")
def relatorio():
    inicio, fim = _periodo()
    return render_template("vendas/relatorio.html", inicio=inicio, fim=fim, **relatorio_vendas(inicio, fim))


@bp.route("/<int:id>")
def detalhe(id):
    venda = db.get_or_404(Venda, id)
    return render_template("vendas/detalhe.html", venda=venda)


@bp.route("/nova", methods=["GET", "POST"])
def nova():
    venda = Venda(data=date.today(), status="Paga")
    if request.method == "POST":
        try:
            salvar_venda(venda, request.form, nova=True)
            db.session.add(venda)
            db.session.commit()
            flash("Venda registrada.", "sucesso")
            return redirect(url_for("vendas.detalhe", id=venda.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(venda)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    venda = db.get_or_404(Venda, id)
    if request.method == "POST":
        try:
            salvar_venda(venda, request.form, nova=False)
            db.session.commit()
            flash("Venda atualizada.", "sucesso")
            return redirect(url_for("vendas.detalhe", id=venda.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(venda)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    venda = db.get_or_404(Venda, id)
    devolver_estoque(venda)
    db.session.delete(venda)
    db.session.commit()
    flash("Venda excluída e estoque devolvido.", "sucesso")
    return redirect(url_for("vendas.listar"))
