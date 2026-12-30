from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Aluno, Presenca
from ..services.relatorios import fim_do_mes, inicio_do_mes
from ..utils import data

bp = Blueprint("presencas", __name__, url_prefix="/presencas")


def _turmas():
    from ..models import Turma

    cadastradas = {t.nome for t in Turma.query.filter_by(ativa=True)}
    linhas = (
        db.session.query(Aluno.turma)
        .filter(Aluno.ativo.is_(True), Aluno.turma.isnot(None), Aluno.turma != "")
        .distinct()
    )
    return sorted(cadastradas | {t for (t,) in linhas}, key=str.lower)


@bp.route("/", methods=["GET", "POST"])
def chamada():
    """Lista de chamada: escolhe a data (e a turma) e marca quem veio."""
    try:
        dia = data(request.values, "data", date.today())
    except ValueError:
        dia = date.today()
    turma = request.values.get("turma", "")

    query = Aluno.query.filter_by(ativo=True)
    if turma:
        query = query.filter_by(turma=turma)
    alunos = query.order_by(Aluno.nome).all()

    if request.method == "POST":
        if dia > date.today():
            flash("Não dá para registrar presença em data futura.", "erro")
            return redirect(url_for("presencas.chamada", data=dia.isoformat(), turma=turma))
        marcados = {int(i) for i in request.form.getlist("presente") if i.isdigit()}
        ids_da_lista = [a.id for a in alunos]
        existentes = {
            p.aluno_id: p
            for p in Presenca.query.filter(Presenca.data == dia, Presenca.aluno_id.in_(ids_da_lista))
        }
        for aluno_id in ids_da_lista:
            if aluno_id in marcados and aluno_id not in existentes:
                db.session.add(Presenca(aluno_id=aluno_id, data=dia))
            elif aluno_id not in marcados and aluno_id in existentes:
                db.session.delete(existentes[aluno_id])
        db.session.commit()
        flash(f"Chamada de {dia:%d/%m/%Y} salva: {len(marcados)} presente(s).", "sucesso")
        return redirect(url_for("presencas.chamada", data=dia.isoformat(), turma=turma))

    presentes = {
        aluno_id
        for (aluno_id,) in db.session.query(Presenca.aluno_id).filter(
            Presenca.data == dia, Presenca.aluno_id.in_([a.id for a in alunos])
        )
    }
    # quantas aulas cada aluno teve no mês da data escolhida
    no_mes = dict(
        db.session.query(Presenca.aluno_id, db.func.count(Presenca.id))
        .filter(Presenca.data >= inicio_do_mes(dia), Presenca.data <= fim_do_mes(dia))
        .group_by(Presenca.aluno_id)
        .all()
    )
    return render_template(
        "presencas/chamada.html",
        alunos=alunos,
        dia=dia,
        turma=turma,
        turmas=_turmas(),
        presentes=presentes,
        no_mes=no_mes,
        hoje=date.today(),
    )
