from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Forno
from ..models.forno import TIPOS_FORNO
from ..utils import checkbox, decimal, inteiro, texto

bp = Blueprint("fornos", __name__, url_prefix="/fornos")


def _preencher(forno, form):
    forno.nome = texto(form, "nome")
    if not forno.nome:
        raise ValueError("Informe o nome do forno.")
    forno.tipo = texto(form, "tipo") or "Elétrico"
    forno.volume_m3 = decimal(form, "volume_m3")
    forno.potencia_kw = decimal(form, "potencia_kw")
    forno.temperatura_max = inteiro(form, "temperatura_max")
    forno.observacoes = texto(form, "observacoes")
    forno.ativo = checkbox(form, "ativo")


def _render_form(forno):
    return render_template("fornos/form.html", forno=forno, tipos=TIPOS_FORNO)


@bp.route("/")
def listar():
    fornos = Forno.query.order_by(Forno.nome).all()
    return render_template("fornos/listar.html", fornos=fornos)


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    forno = Forno(ativo=True)
    if request.method == "POST":
        try:
            _preencher(forno, request.form)
            db.session.add(forno)
            db.session.commit()
            flash("Forno cadastrado.", "sucesso")
            return redirect(url_for("fornos.listar"))
        except ValueError as e:
            flash(str(e), "erro")
    return _render_form(forno)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    forno = db.get_or_404(Forno, id)
    if request.method == "POST":
        try:
            _preencher(forno, request.form)
            db.session.commit()
            flash("Forno atualizado.", "sucesso")
            return redirect(url_for("fornos.listar"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(forno)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    forno = db.get_or_404(Forno, id)
    if forno.fornadas.count():
        flash("Este forno tem fornadas registradas. Desative-o em vez de excluir.", "erro")
        return redirect(url_for("fornos.listar"))
    db.session.delete(forno)
    db.session.commit()
    flash("Forno excluído.", "sucesso")
    return redirect(url_for("fornos.listar"))
