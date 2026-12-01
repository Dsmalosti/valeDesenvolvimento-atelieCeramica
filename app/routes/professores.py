from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Professor
from ..utils import checkbox, decimal, texto

bp = Blueprint("professores", __name__, url_prefix="/professores")


def _preencher(professor, form):
    professor.nome = texto(form, "nome")
    if not professor.nome:
        raise ValueError("Informe o nome do professor.")
    professor.email = texto(form, "email")
    professor.telefone = texto(form, "telefone")
    professor.especialidade = texto(form, "especialidade")
    professor.valor_hora = decimal(form, "valor_hora")
    professor.ativo = checkbox(form, "ativo")


@bp.route("/")
def listar():
    professores = Professor.query.order_by(Professor.nome).all()
    return render_template("professores/listar.html", professores=professores)


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    professor = Professor(ativo=True)
    if request.method == "POST":
        try:
            _preencher(professor, request.form)
            db.session.add(professor)
            db.session.commit()
            flash("Professor cadastrado.", "sucesso")
            return redirect(url_for("professores.listar"))
        except ValueError as e:
            flash(str(e), "erro")
    return render_template("professores/form.html", professor=professor)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    professor = db.get_or_404(Professor, id)
    if request.method == "POST":
        try:
            _preencher(professor, request.form)
            db.session.commit()
            flash("Professor atualizado.", "sucesso")
            return redirect(url_for("professores.listar"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return render_template("professores/form.html", professor=professor)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    professor = db.get_or_404(Professor, id)
    if professor.alunos.count():
        flash("Este professor tem alunos vinculados. Troque o professor dos alunos ou desative-o.", "erro")
        return redirect(url_for("professores.listar"))
    db.session.delete(professor)
    db.session.commit()
    flash("Professor excluído.", "sucesso")
    return redirect(url_for("professores.listar"))
