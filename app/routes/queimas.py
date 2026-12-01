from datetime import date
from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Aluno, Cliente, Fornada, QueimaTerceiro
from ..models.forno import TIPOS_QUEIMA
from ..models.queima import FORMAS_COBRANCA, STATUS_QUEIMA
from ..models.venda import FORMAS_PAGAMENTO
from ..services.queimas import custos_de_referencia, salvar_queima, ultimos_precos
from ..seguranca import url_interna
from ..utils import data, moeda, texto

bp = Blueprint("queimas", __name__, url_prefix="/queimas")


def _render_form(queima):
    clientes = Cliente.query.filter_by(ativo=True).order_by(Cliente.nome).all()
    alunos = Aluno.query.filter_by(ativo=True).order_by(Aluno.nome).all()
    fornadas = (
        Fornada.query.filter(Fornada.status != "Cancelada")
        .order_by(Fornada.data.desc())
        .limit(30)
        .all()
    )
    if queima.fornada and queima.fornada not in fornadas:
        fornadas.append(queima.fornada)
    referencias = {tipo: custos_de_referencia(tipo) for tipo in TIPOS_QUEIMA}
    dono = f"cliente:{queima.cliente_id}" if queima.cliente_id else (f"aluno:{queima.aluno_id}" if queima.aluno_id else "")
    return render_template(
        "queimas/form.html",
        queima=queima,
        dono=dono,
        clientes=clientes,
        alunos=alunos,
        fornadas=fornadas,
        tipos=TIPOS_QUEIMA,
        cobrancas=FORMAS_COBRANCA,
        status_lista=STATUS_QUEIMA,
        referencias=referencias,
        precos=ultimos_precos(),
    )


def _voltar():
    destino = request.referrer
    return redirect(destino if url_interna(destino) else url_for("queimas.listar"))


@bp.route("/")
def listar():
    status = request.args.get("status", "")
    pagamento = request.args.get("pagamento", "")
    query = QueimaTerceiro.query
    if status:
        query = query.filter_by(status=status)
    else:
        query = query.filter(QueimaTerceiro.status != "Cancelada")
    if pagamento == "a_receber":
        query = query.filter(QueimaTerceiro.data_pagamento.is_(None))
    elif pagamento == "pago":
        query = query.filter(QueimaTerceiro.data_pagamento.isnot(None))
    queimas = query.order_by(QueimaTerceiro.data_entrada.desc(), QueimaTerceiro.id.desc()).all()

    a_receber = sum((q.valor for q in queimas if not q.pago), Decimal("0"))
    a_entregar = sum(1 for q in queimas if q.status in ("Recebida", "Queimada"))
    return render_template(
        "queimas/listar.html",
        queimas=queimas,
        status=status,
        pagamento=pagamento,
        status_lista=STATUS_QUEIMA,
        a_receber=a_receber,
        a_entregar=a_entregar,
        formas=FORMAS_PAGAMENTO,
        referencia=custos_de_referencia(),
    )


@bp.route("/nova", methods=["GET", "POST"])
def nova():
    queima = QueimaTerceiro(data_entrada=date.today(), status="Recebida", cobranca="kg", quantidade_pecas=1)
    if request.method == "POST":
        try:
            salvar_queima(queima, request.form)
            db.session.add(queima)
            db.session.commit()
            flash(f"Queima registrada: {queima.dono}, {moeda(queima.valor)}.", "sucesso")
            return redirect(url_for("queimas.listar"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(queima)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    queima = db.get_or_404(QueimaTerceiro, id)
    if request.method == "POST":
        try:
            salvar_queima(queima, request.form)
            db.session.commit()
            flash("Queima atualizada.", "sucesso")
            return redirect(url_for("queimas.listar"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(queima)


@bp.route("/<int:id>/entregar", methods=["POST"])
def entregar(id):
    queima = db.get_or_404(QueimaTerceiro, id)
    queima.status = "Entregue"
    queima.data_entrega = date.today()
    db.session.commit()
    flash(f"Peças de {queima.dono} marcadas como entregues.", "sucesso")
    return _voltar()


@bp.route("/<int:id>/receber", methods=["POST"])
def receber(id):
    queima = db.get_or_404(QueimaTerceiro, id)
    if queima.status == "Cancelada":
        flash("Queima cancelada não pode ser recebida.", "erro")
    else:
        queima.data_pagamento = data(request.form, "data_pagamento", date.today())
        queima.forma_pagamento = texto(request.form, "forma_pagamento")
        db.session.commit()
        flash(f"Pagamento de {queima.dono} registrado.", "sucesso")
    return _voltar()


@bp.route("/<int:id>/estornar", methods=["POST"])
def estornar(id):
    queima = db.get_or_404(QueimaTerceiro, id)
    queima.data_pagamento = None
    queima.forma_pagamento = None
    db.session.commit()
    flash("Pagamento estornado.", "sucesso")
    return _voltar()


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    queima = db.get_or_404(QueimaTerceiro, id)
    if queima.pago:
        flash("Estorne o pagamento antes de excluir.", "erro")
        return redirect(url_for("queimas.listar"))
    db.session.delete(queima)
    db.session.commit()
    flash("Queima excluída.", "sucesso")
    return redirect(url_for("queimas.listar"))
