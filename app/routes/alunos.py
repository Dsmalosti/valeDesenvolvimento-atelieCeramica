from datetime import date
from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Aluno, Consumo, Presenca, Professor, QueimaTerceiro, Turma
from ..models.venda import FORMAS_PAGAMENTO
from ..utils import checkbox, com_proximo_passo, data, decimal, inteiro, texto

bp = Blueprint("alunos", __name__, url_prefix="/alunos")


def _preencher(aluno, form):
    aluno.nome = texto(form, "nome")
    if not aluno.nome:
        raise ValueError("Informe o nome do aluno.")
    aluno.email = texto(form, "email")
    aluno.telefone = texto(form, "telefone")
    aluno.data_nascimento = data(form, "data_nascimento")
    aluno.professor_id = inteiro(form, "professor_id")
    aluno.turma = (texto(form, "turma") or "")[:60] or None
    from .turmas import garantir_turma

    garantir_turma(aluno.turma)
    aluno.mensalidade = decimal(form, "mensalidade", 0)
    aluno.dia_vencimento = inteiro(form, "dia_vencimento")
    if aluno.dia_vencimento is not None and not 1 <= aluno.dia_vencimento <= 31:
        raise ValueError("O dia de vencimento deve estar entre 1 e 31.")
    aluno.data_matricula = data(form, "data_matricula")
    aluno.observacoes = texto(form, "observacoes")
    aluno.ativo = checkbox(form, "ativo")


def _render_form(aluno):
    professores = Professor.query.filter_by(ativo=True).order_by(Professor.nome).all()
    turmas = Turma.query.filter_by(ativa=True).order_by(Turma.nome).all()
    return render_template("alunos/form.html", aluno=aluno, professores=professores, turmas=turmas)


@bp.route("/")
def listar():
    busca = request.args.get("q", "").strip()
    status = request.args.get("status", "ativos")
    query = Aluno.query
    if busca:
        query = query.filter(Aluno.nome.ilike(f"%{busca}%"))
    if status == "ativos":
        query = query.filter_by(ativo=True)
    elif status == "inativos":
        query = query.filter_by(ativo=False)
    alunos = query.order_by(Aluno.nome).all()
    return render_template("alunos/listar.html", alunos=alunos, busca=busca, status=status)


@bp.route("/<int:id>")
def ficha(id):
    """Visão geral do aluno: dados, presenças, mensalidades e consumos."""
    aluno = db.get_or_404(Aluno, id)
    hoje = date.today()
    inicio = hoje.replace(day=1)
    consumos_pendentes = aluno.consumos.filter(Consumo.data_pagamento.is_(None)).all()
    return render_template(
        "alunos/ficha.html",
        aluno=aluno,
        turma=Turma.query.filter_by(nome=aluno.turma).first() if aluno.turma else None,
        presencas_mes=aluno.presencas.filter(Presenca.data >= inicio).count(),
        ultimas_presencas=aluno.presencas.limit(10).all(),
        mensalidades=aluno.mensalidades.limit(6).all(),
        consumos_pendentes=consumos_pendentes,
        total_pendente=sum((c.total for c in consumos_pendentes), Decimal("0")),
        ultimos_consumos=aluno.consumos.limit(10).all(),
        formas=FORMAS_PAGAMENTO,
    )


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    aluno = Aluno(ativo=True)
    turma = Turma.query.filter_by(nome=request.args.get("turma", "")).first()
    if turma:  # "Matricular aluno" a partir da turma: já vem com turma, professor e mensalidade
        aluno.turma = turma.nome
        aluno.professor_id = turma.professor_id
        aluno.mensalidade = turma.mensalidade
        aluno.data_matricula = date.today()
    if request.method == "POST":
        try:
            _preencher(aluno, request.form)
            db.session.add(aluno)
            db.session.commit()
            flash(com_proximo_passo("Aluno cadastrado.", "Cadastrar outro aluno", url_for("alunos.novo")), "sucesso")
            return redirect(url_for("alunos.ficha", id=aluno.id))
        except ValueError as e:
            flash(str(e), "erro")
    return _render_form(aluno)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    aluno = db.get_or_404(Aluno, id)
    if request.method == "POST":
        try:
            _preencher(aluno, request.form)
            db.session.commit()
            flash("Aluno atualizado.", "sucesso")
            return redirect(url_for("alunos.ficha", id=aluno.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(aluno)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    aluno = db.get_or_404(Aluno, id)
    tem_historico = (
        aluno.mensalidades.count()
        or aluno.consumos.count()
        or aluno.presencas.count()
        or QueimaTerceiro.query.filter_by(aluno_id=aluno.id).first()
    )
    if tem_historico:
        flash("Este aluno tem mensalidades, consumos, presenças ou queimas registrados. Desative-o em vez de excluir.", "erro")
        return redirect(url_for("alunos.listar"))
    db.session.delete(aluno)
    db.session.commit()
    flash("Aluno excluído.", "sucesso")
    return redirect(url_for("alunos.listar"))
