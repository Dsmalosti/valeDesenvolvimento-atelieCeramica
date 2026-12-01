from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Fornada, Forno
from ..models.forno import STATUS_FORNADA, TIPOS_QUEIMA
from ..utils import data, decimal, inteiro, texto

bp = Blueprint("fornadas", __name__, url_prefix="/fornadas")


def _preencher(fornada, form):
    fornada.forno_id = inteiro(form, "forno_id")
    if not fornada.forno_id or not db.session.get(Forno, fornada.forno_id):
        raise ValueError("Selecione o forno.")
    fornada.data = data(form, "data")
    if not fornada.data:
        raise ValueError("Informe a data da queima.")
    fornada.tipo_queima = texto(form, "tipo_queima") or "Biscoito"
    fornada.status = texto(form, "status") or "Planejada"
    fornada.temperatura = inteiro(form, "temperatura")
    fornada.peso_total_kg = decimal(form, "peso_total_kg")
    fornada.volume_ocupado_m3 = decimal(form, "volume_ocupado_m3")
    fornada.consumo_kwh = decimal(form, "consumo_kwh")
    fornada.preco_kwh = decimal(form, "preco_kwh")
    fornada.outros_custos = decimal(form, "outros_custos", 0)
    fornada.observacoes = texto(form, "observacoes")


def _render_form(fornada):
    fornos = Forno.query.filter_by(ativo=True).order_by(Forno.nome).all()
    if not fornos:
        flash("Cadastre um forno antes de registrar fornadas.", "erro")
    return render_template(
        "fornadas/form.html", fornada=fornada, fornos=fornos, tipos=TIPOS_QUEIMA, status_lista=STATUS_FORNADA
    )


@bp.route("/")
def listar():
    status = request.args.get("status", "")
    query = Fornada.query
    if status:
        query = query.filter_by(status=status)
    fornadas = query.order_by(Fornada.data.desc(), Fornada.id.desc()).all()
    return render_template("fornadas/listar.html", fornadas=fornadas, status=status, status_lista=STATUS_FORNADA)


@bp.route("/<int:id>")
def detalhe(id):
    fornada = db.get_or_404(Fornada, id)
    return render_template("fornadas/detalhe.html", fornada=fornada)


@bp.route("/nova", methods=["GET", "POST"])
def nova():
    fornada = Fornada(data=date.today(), status="Planejada")
    if request.method == "POST":
        try:
            _preencher(fornada, request.form)
            db.session.add(fornada)
            db.session.commit()
            flash("Fornada registrada.", "sucesso")
            return redirect(url_for("fornadas.detalhe", id=fornada.id))
        except ValueError as e:
            flash(str(e), "erro")
    return _render_form(fornada)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    fornada = db.get_or_404(Fornada, id)
    if request.method == "POST":
        try:
            _preencher(fornada, request.form)
            db.session.commit()
            flash("Fornada atualizada.", "sucesso")
            return redirect(url_for("fornadas.detalhe", id=fornada.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(fornada)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    fornada = db.get_or_404(Fornada, id)
    for queima in fornada.queimas_terceiros:  # as peças continuam registradas, só perdem o vínculo
        queima.fornada_id = None
    db.session.delete(fornada)
    db.session.commit()
    flash("Fornada excluída.", "sucesso")
    return redirect(url_for("fornadas.listar"))
