from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Esmalte, EsmalteIngrediente
from ..models.esmalte import ATMOSFERAS
from ..utils import decimal, inteiro, texto

bp = Blueprint("esmaltes", __name__, url_prefix="/esmaltes")


def _preencher(esmalte, form):
    esmalte.nome = texto(form, "nome")
    if not esmalte.nome:
        raise ValueError("Informe o nome do esmalte.")
    esmalte.cone = texto(form, "cone")
    esmalte.temperatura = inteiro(form, "temperatura")
    esmalte.atmosfera = texto(form, "atmosfera")
    esmalte.cor = texto(form, "cor")
    esmalte.acabamento = texto(form, "acabamento")
    esmalte.observacoes = texto(form, "observacoes")

    nomes = form.getlist("ingrediente_nome")
    percentuais = form.getlist("ingrediente_percentual")
    tipos = form.getlist("ingrediente_tipo")

    novos = []
    for ordem, (nome, perc, tipo) in enumerate(zip(nomes, percentuais, tipos)):
        nome = nome.strip()
        if not nome and not perc.strip():
            continue  # linha vazia
        if not nome:
            raise ValueError(f"Ingrediente da linha {ordem + 1} está sem nome.")
        valor = decimal({"p": perc}, "p")
        if valor is None or valor <= 0:
            raise ValueError(f"Informe o percentual de '{nome}'.")
        novos.append(
            EsmalteIngrediente(nome=nome, percentual=valor, adicional=(tipo == "adicional"), ordem=ordem)
        )
    if not novos:
        raise ValueError("Adicione pelo menos um ingrediente.")

    esmalte.ingredientes.clear()
    esmalte.ingredientes.extend(novos)


def _render_form(esmalte):
    return render_template("esmaltes/form.html", esmalte=esmalte, atmosferas=ATMOSFERAS)


@bp.route("/")
def listar():
    busca = request.args.get("q", "").strip()
    query = Esmalte.query
    if busca:
        like = f"%{busca}%"
        query = query.filter(db.or_(Esmalte.nome.ilike(like), Esmalte.cor.ilike(like)))
    esmaltes = query.order_by(Esmalte.nome).all()
    return render_template("esmaltes/listar.html", esmaltes=esmaltes, busca=busca)


@bp.route("/<int:id>")
def detalhe(id):
    esmalte = db.get_or_404(Esmalte, id)
    # calculadora: quanto pesar de cada ingrediente para X gramas de base seca
    try:
        lote = decimal(request.args, "lote", 1000)
    except ValueError:
        lote = 1000
    return render_template("esmaltes/detalhe.html", esmalte=esmalte, lote=lote)


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    esmalte = Esmalte()
    if request.method == "POST":
        try:
            _preencher(esmalte, request.form)
            db.session.add(esmalte)
            db.session.commit()
            flash("Receita cadastrada.", "sucesso")
            return redirect(url_for("esmaltes.detalhe", id=esmalte.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(esmalte)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    esmalte = db.get_or_404(Esmalte, id)
    if request.method == "POST":
        try:
            _preencher(esmalte, request.form)
            db.session.commit()
            flash("Receita atualizada.", "sucesso")
            return redirect(url_for("esmaltes.detalhe", id=esmalte.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(esmalte)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    esmalte = db.get_or_404(Esmalte, id)
    db.session.delete(esmalte)
    db.session.commit()
    flash("Receita excluída.", "sucesso")
    return redirect(url_for("esmaltes.listar"))
