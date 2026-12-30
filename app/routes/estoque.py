from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Consumo, Despesa, ItemPrecificacao, Material
from ..models.material import TIPOS_MATERIAL, UNIDADES
from ..utils import com_proximo_passo, decimal, texto

bp = Blueprint("estoque", __name__, url_prefix="/estoque")


def _preencher(material, form):
    material.nome = texto(form, "nome")
    if not material.nome:
        raise ValueError("Informe o nome do material.")
    material.tipo = texto(form, "tipo") or "Outro"
    material.unidade = texto(form, "unidade") or "kg"
    material.quantidade = decimal(form, "quantidade", 0)
    material.estoque_minimo = decimal(form, "estoque_minimo", 0)
    material.custo_unitario = decimal(form, "custo_unitario", 0)
    material.fornecedor = texto(form, "fornecedor")
    from .fornecedores import garantir_fornecedor

    if garantir_fornecedor(material.fornecedor, "Material"):
        flash(f"{material.fornecedor} também foi cadastrado em Fornecedores.", "sucesso")
    material.observacoes = texto(form, "observacoes")


def _render_form(material):
    return render_template("estoque/form.html", material=material, tipos=TIPOS_MATERIAL, unidades=UNIDADES)


@bp.route("/")
def listar():
    tipo = request.args.get("tipo", "")
    so_baixo = request.args.get("baixo") == "1"
    query = Material.query
    if tipo:
        query = query.filter_by(tipo=tipo)
    if so_baixo:
        query = query.filter(Material.quantidade <= Material.estoque_minimo)
    materiais = query.order_by(Material.tipo, Material.nome).all()
    return render_template(
        "estoque/listar.html", materiais=materiais, tipos=TIPOS_MATERIAL, tipo=tipo, so_baixo=so_baixo
    )


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    material = Material()
    if request.method == "POST":
        try:
            _preencher(material, request.form)
            db.session.add(material)
            db.session.commit()
            flash(com_proximo_passo("Material cadastrado.", "Cadastrar outro material", url_for("estoque.novo")), "sucesso")
            return redirect(url_for("estoque.listar"))
        except ValueError as e:
            flash(str(e), "erro")
    return _render_form(material)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    material = db.get_or_404(Material, id)
    if request.method == "POST":
        try:
            _preencher(material, request.form)
            db.session.commit()
            flash("Material atualizado.", "sucesso")
            return redirect(url_for("estoque.listar"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(material)


@bp.route("/<int:id>/movimentar", methods=["POST"])
def movimentar(id):
    """Entrada (+) ou saída (-) rápida de estoque direto da listagem."""
    material = db.get_or_404(Material, id)
    try:
        qtd = decimal(request.form, "quantidade")
        if not qtd:
            raise ValueError("Informe a quantidade.")
        if request.form.get("operacao") == "saida":
            qtd = -qtd
        if material.quantidade + qtd < 0:
            raise ValueError("Saída maior que o estoque disponível.")
        material.quantidade = material.quantidade + qtd
        db.session.commit()
        flash(f"Estoque de {material.nome} atualizado.", "sucesso")
    except ValueError as e:
        db.session.rollback()
        flash(str(e), "erro")
    return redirect(url_for("estoque.listar"))


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    material = db.get_or_404(Material, id)
    if Consumo.query.filter_by(material_id=material.id).first() or Despesa.query.filter_by(material_id=material.id).first():
        flash("Este material aparece em consumos de alunos ou compras. Ele não pode ser excluído.", "erro")
        return redirect(url_for("estoque.listar"))
    if ItemPrecificacao.query.filter_by(material_id=material.id).first():
        flash("Este material é usado em precificações de peças. Tire-o de lá antes de excluir.", "erro")
        return redirect(url_for("estoque.listar"))
    db.session.delete(material)
    db.session.commit()
    flash("Material excluído.", "sucesso")
    return redirect(url_for("estoque.listar"))
