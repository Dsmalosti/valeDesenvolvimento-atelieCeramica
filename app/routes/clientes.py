from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Cliente, QueimaTerceiro
from ..utils import checkbox, com_proximo_passo, texto

bp = Blueprint("clientes", __name__, url_prefix="/clientes")


def _preencher(cliente, form):
    cliente.nome = texto(form, "nome")
    if not cliente.nome:
        raise ValueError("Informe o nome do cliente.")
    cliente.email = texto(form, "email")
    cliente.telefone = texto(form, "telefone")
    cliente.documento = texto(form, "documento")
    cliente.endereco = texto(form, "endereco")
    cliente.observacoes = texto(form, "observacoes")
    cliente.ativo = checkbox(form, "ativo")


@bp.route("/")
def listar():
    busca = request.args.get("q", "").strip()
    query = Cliente.query
    if busca:
        like = f"%{busca}%"
        query = query.filter(
            db.or_(Cliente.nome.ilike(like), Cliente.email.ilike(like), Cliente.telefone.ilike(like))
        )
    clientes = query.order_by(Cliente.nome).all()
    return render_template("clientes/listar.html", clientes=clientes, busca=busca)


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    cliente = Cliente(ativo=True)
    if request.method == "POST":
        try:
            _preencher(cliente, request.form)
            db.session.add(cliente)
            db.session.commit()
            flash(com_proximo_passo("Cliente cadastrado.", "Fazer um orçamento para ele",
                                    url_for("orcamentos.novo", cliente_id=cliente.id)), "sucesso")
            return redirect(url_for("clientes.listar"))
        except ValueError as e:
            flash(str(e), "erro")
    return render_template("clientes/form.html", cliente=cliente)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    cliente = db.get_or_404(Cliente, id)
    if request.method == "POST":
        try:
            _preencher(cliente, request.form)
            db.session.commit()
            flash("Cliente atualizado.", "sucesso")
            return redirect(url_for("clientes.listar"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return render_template("clientes/form.html", cliente=cliente)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    cliente = db.get_or_404(Cliente, id)
    if cliente.vendas.count() or QueimaTerceiro.query.filter_by(cliente_id=cliente.id).first():
        flash("Este cliente tem vendas ou queimas registradas. Desative-o em vez de excluir.", "erro")
        return redirect(url_for("clientes.listar"))
    db.session.delete(cliente)
    db.session.commit()
    flash("Cliente excluído.", "sucesso")
    return redirect(url_for("clientes.listar"))
