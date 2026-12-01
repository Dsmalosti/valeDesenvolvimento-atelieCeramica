from datetime import date
from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Aluno, Consumo, Material
from ..models.venda import FORMAS_PAGAMENTO
from ..services.consumos import devolver_estoque, salvar_consumo
from ..services.mensalidades import ler_competencia
from ..services.relatorios import fim_do_mes
from ..utils import data, texto

bp = Blueprint("consumos", __name__, url_prefix="/consumos")


def _voltar(consumo=None):
    if (request.values.get("voltar") == "aluno") and consumo:
        return redirect(url_for("alunos.ficha", id=consumo.aluno_id))
    return redirect(url_for("consumos.listar"))


def _render_form(consumo):
    alunos = Aluno.query.filter_by(ativo=True).order_by(Aluno.nome).all()
    if consumo.aluno and consumo.aluno not in alunos:
        alunos.append(consumo.aluno)
    materiais = Material.query.order_by(Material.tipo, Material.nome).all()
    return render_template("consumos/form.html", consumo=consumo, alunos=alunos, materiais=materiais)


@bp.route("/")
def listar():
    status = request.args.get("status", "")
    aluno_id = request.args.get("aluno_id", type=int)
    mes = request.args.get("mes", "")

    query = Consumo.query.join(Aluno)
    if aluno_id:
        query = query.filter(Consumo.aluno_id == aluno_id)
    if mes:
        inicio = ler_competencia(mes)
        query = query.filter(Consumo.data >= inicio, Consumo.data <= fim_do_mes(inicio))
    if status == "A receber":
        query = query.filter(Consumo.data_pagamento.is_(None))
    elif status == "Pago":
        query = query.filter(Consumo.data_pagamento.isnot(None))
    consumos = query.order_by(Consumo.data.desc(), Consumo.id.desc()).all()

    a_receber = sum((c.total for c in consumos if not c.pago), Decimal("0"))
    recebido = sum((c.total for c in consumos if c.pago), Decimal("0"))
    alunos = Aluno.query.order_by(Aluno.nome).all()
    return render_template(
        "consumos/listar.html",
        consumos=consumos,
        alunos=alunos,
        aluno_id=aluno_id,
        mes=mes,
        status=status,
        a_receber=a_receber,
        recebido=recebido,
        formas=FORMAS_PAGAMENTO,
    )


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    consumo = Consumo(data=date.today(), quantidade=1, aluno_id=request.args.get("aluno_id", type=int))
    if consumo.aluno_id:
        consumo.aluno = db.session.get(Aluno, consumo.aluno_id)
    if request.method == "POST":
        try:
            salvar_consumo(consumo, request.form)
            db.session.add(consumo)
            db.session.commit()
            flash("Consumo lançado.", "sucesso")
            return _voltar(consumo)
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(consumo)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    consumo = db.get_or_404(Consumo, id)
    if request.method == "POST":
        try:
            salvar_consumo(consumo, request.form)
            db.session.commit()
            flash("Consumo atualizado.", "sucesso")
            return _voltar(consumo)
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(consumo)


@bp.route("/<int:id>/receber", methods=["POST"])
def receber(id):
    consumo = db.get_or_404(Consumo, id)
    try:
        consumo.data_pagamento = data(request.form, "data_pagamento", date.today())
        consumo.forma_pagamento = texto(request.form, "forma_pagamento")
        db.session.commit()
        flash(f"Pagamento de {consumo.descricao} registrado.", "sucesso")
    except ValueError as e:
        db.session.rollback()
        flash(str(e), "erro")
    return _voltar(consumo)


@bp.route("/receber-tudo/<int:aluno_id>", methods=["POST"])
def receber_tudo(aluno_id):
    """Quita de uma vez todos os consumos em aberto de um aluno."""
    aluno = db.get_or_404(Aluno, aluno_id)
    pendentes = aluno.consumos.filter(Consumo.data_pagamento.is_(None)).all()
    forma = texto(request.form, "forma_pagamento")
    for c in pendentes:
        c.data_pagamento = date.today()
        c.forma_pagamento = forma
    total = sum((c.total for c in pendentes), Decimal("0"))
    db.session.commit()
    flash(f"{len(pendentes)} consumo(s) de {aluno.nome} quitado(s), total de R$ {total:.2f}.", "sucesso")
    if request.form.get("voltar") == "aluno":
        return redirect(url_for("alunos.ficha", id=aluno.id))
    return redirect(url_for("consumos.listar", aluno_id=aluno.id))


@bp.route("/<int:id>/estornar", methods=["POST"])
def estornar(id):
    consumo = db.get_or_404(Consumo, id)
    consumo.data_pagamento = None
    consumo.forma_pagamento = None
    db.session.commit()
    flash("Pagamento estornado.", "sucesso")
    return _voltar(consumo)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    consumo = db.get_or_404(Consumo, id)
    if consumo.pago:
        flash("Estorne o pagamento antes de excluir este consumo.", "erro")
        return _voltar(consumo)
    resposta = _voltar(consumo)
    mensagem = "Consumo excluído e estoque devolvido." if consumo.baixou_estoque else "Consumo excluído."
    devolver_estoque(consumo)
    db.session.delete(consumo)
    db.session.commit()
    flash(mensagem, "sucesso")
    return resposta
