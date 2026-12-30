"""Turmas dos cursos: dia, horário, professor, vagas e os alunos de cada uma."""
from datetime import date, datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func

from ..extensions import db
from ..models import Aluno, Presenca, Professor, Turma
from ..models.turma import DIAS_SEMANA
from ..services.relatorios import inicio_do_mes
from ..utils import checkbox, com_proximo_passo, decimal, inteiro, texto

bp = Blueprint("turmas", __name__, url_prefix="/turmas")


def garantir_turma(nome):
    """Turma escrita num aluno (pelo formulário ou pelo assistente) que ainda não existe: cria."""
    nome = (nome or "").strip()[:60]
    if nome and not Turma.query.filter(func.lower(Turma.nome) == nome.lower()).first():
        db.session.add(Turma(nome=nome, ativa=True))


def nomes_turmas():
    return [t.nome for t in Turma.query.filter_by(ativa=True).order_by(Turma.nome)]


def _hora(form, campo):
    valor = (form.get(campo) or "").strip()
    if not valor:
        return None
    try:
        return datetime.strptime(valor[:5], "%H:%M").time()
    except ValueError:
        raise ValueError("Horário inválido (use hh:mm).")


def _preencher(turma, form):
    nome = texto(form, "nome")
    if not nome:
        raise ValueError("Informe o nome da turma. Ex.: Torno terça 19h")
    repetida = Turma.query.filter(func.lower(Turma.nome) == nome.lower())
    if turma.id:
        repetida = repetida.filter(Turma.id != turma.id)
    if repetida.first():
        raise ValueError(f"Já existe uma turma chamada '{nome}'.")
    antigo = turma.nome
    turma.nome = nome[:60]
    turma.curso = texto(form, "curso")
    turma.professor_id = inteiro(form, "professor_id")
    dia = form.get("dia_semana") or None
    turma.dia_semana = dia if dia in DIAS_SEMANA else None
    turma.hora_inicio = _hora(form, "hora_inicio")
    turma.hora_fim = _hora(form, "hora_fim")
    if turma.hora_inicio and turma.hora_fim and turma.hora_fim <= turma.hora_inicio:
        raise ValueError("O horário de término precisa ser depois do início.")
    turma.vagas = inteiro(form, "vagas")
    if turma.vagas is not None and turma.vagas < 0:
        raise ValueError("Vagas não pode ser negativo.")
    if current_user.is_admin:  # a equipe não vê valores: não mexe na mensalidade
        turma.mensalidade = decimal(form, "mensalidade")
    turma.observacoes = texto(form, "observacoes")
    turma.ativa = checkbox(form, "ativa")
    if antigo and antigo != turma.nome:
        # renomeou: os alunos continuam na turma
        Aluno.query.filter_by(turma=antigo).update({"turma": turma.nome}, synchronize_session=False)


def _render_form(turma):
    professores = Professor.query.filter_by(ativo=True).order_by(Professor.nome).all()
    return render_template("turmas/form.html", turma=turma, professores=professores, dias=DIAS_SEMANA)


def _contagem_alunos():
    return dict(db.session.query(Aluno.turma, func.count(Aluno.id))
                .filter(Aluno.ativo.is_(True), Aluno.turma.isnot(None)).group_by(Aluno.turma).all())


@bp.route("/")
def listar():
    status = request.args.get("status", "ativas")
    query = Turma.query
    if status == "ativas":
        query = query.filter_by(ativa=True)
    elif status == "encerradas":
        query = query.filter_by(ativa=False)
    ordem_dia = {d: i for i, d in enumerate(DIAS_SEMANA)}
    turmas = sorted(query.all(), key=lambda t: (ordem_dia.get(t.dia_semana, 9), t.hora_inicio or datetime.min.time(),
                                                t.nome.lower()))
    sem_turma = Aluno.query.filter(Aluno.ativo.is_(True),
                                   db.or_(Aluno.turma.is_(None), Aluno.turma == "")).count()
    return render_template("turmas/listar.html", turmas=turmas, status=status, alunos=_contagem_alunos(),
                           sem_turma=sem_turma)


@bp.route("/<int:id>")
def detalhe(id):
    turma = db.get_or_404(Turma, id)
    alunos = turma.alunos_ativos()
    hoje = date.today()
    aulas_mes = dict(
        db.session.query(Presenca.aluno_id, func.count(Presenca.id))
        .filter(Presenca.aluno_id.in_([a.id for a in alunos] or [0]), Presenca.data >= inicio_do_mes(hoje))
        .group_by(Presenca.aluno_id).all()
    )
    sem_turma = (Aluno.query.filter(Aluno.ativo.is_(True), db.or_(Aluno.turma.is_(None), Aluno.turma == ""))
                 .order_by(Aluno.nome).all())
    return render_template("turmas/detalhe.html", turma=turma, alunos=alunos, aulas_mes=aulas_mes,
                           sem_turma=sem_turma)


@bp.route("/nova", methods=["GET", "POST"])
def nova():
    turma = Turma(ativa=True)
    if request.method == "POST":
        try:
            _preencher(turma, request.form)
            db.session.add(turma)
            db.session.commit()
            flash(com_proximo_passo("Turma criada.", "Matricular um aluno nela",
                                    url_for("alunos.novo", turma=turma.nome)), "sucesso")
            return redirect(url_for("turmas.detalhe", id=turma.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(turma)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    turma = db.get_or_404(Turma, id)
    if request.method == "POST":
        try:
            _preencher(turma, request.form)
            db.session.commit()
            flash("Turma atualizada.", "sucesso")
            return redirect(url_for("turmas.detalhe", id=turma.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(turma)


@bp.route("/<int:id>/incluir", methods=["POST"])
def incluir(id):
    """Coloca alunos que estão sem turma nesta turma."""
    turma = db.get_or_404(Turma, id)
    ids = [int(i) for i in request.form.getlist("aluno_id") if i.isdigit()]
    alunos = Aluno.query.filter(Aluno.id.in_(ids or [0])).all()
    if turma.vagas and len(turma.alunos_ativos()) + len(alunos) > turma.vagas:
        flash(f"A turma tem {turma.vagas} vagas; com esses alunos passaria do limite.", "erro")
        return redirect(url_for("turmas.detalhe", id=turma.id))
    for aluno in alunos:
        aluno.turma = turma.nome
    db.session.commit()
    flash(f"{len(alunos)} aluno(s) incluído(s) na turma." if alunos else "Escolha pelo menos um aluno.",
          "sucesso" if alunos else "erro")
    return redirect(url_for("turmas.detalhe", id=turma.id))


@bp.route("/<int:id>/retirar/<int:aluno_id>", methods=["POST"])
def retirar(id, aluno_id):
    turma = db.get_or_404(Turma, id)
    aluno = db.get_or_404(Aluno, aluno_id)
    if aluno.turma == turma.nome:
        aluno.turma = None
        db.session.commit()
        flash(f"{aluno.nome} saiu da turma (continua cadastrado como aluno).", "sucesso")
    return redirect(url_for("turmas.detalhe", id=turma.id))


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    turma = db.get_or_404(Turma, id)
    if Aluno.query.filter_by(turma=turma.nome, ativo=True).first():
        flash("A turma ainda tem alunos ativos. Retire os alunos ou marque a turma como encerrada.", "erro")
        return redirect(url_for("turmas.detalhe", id=turma.id))
    Aluno.query.filter_by(turma=turma.nome).update({"turma": None}, synchronize_session=False)
    db.session.delete(turma)
    db.session.commit()
    flash("Turma excluída.", "sucesso")
    return redirect(url_for("turmas.listar"))
