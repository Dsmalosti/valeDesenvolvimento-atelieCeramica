"""Ateliês (clientes do sistema): só o dono do sistema acessa."""
from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from sqlalchemy import func

from ..atelies import criar_atelie_com_admin
from ..extensions import db
from ..models import Aluno, Atelie, Usuario, Venda
from ..seguranca import CHAVE_SESSAO_ATELIE, superadmin_obrigatorio
from ..tenancy import sem_filtro
from ..utils import checkbox, texto

bp = Blueprint("atelies", __name__, url_prefix="/atelies")


@bp.before_request
@superadmin_obrigatorio
def somente_dono():
    return None


def _contagem(modelo):
    """{atelie_id: quantidade} de um modelo, somando todos os ateliês."""
    with sem_filtro():
        linhas = db.session.query(modelo.atelie_id, func.count(modelo.id)).group_by(modelo.atelie_id).all()
    return dict(linhas)


@bp.route("/")
def listar():
    atelies = Atelie.query.order_by(Atelie.nome).all()
    usuarios = dict(
        db.session.query(Usuario.atelie_id, func.count(Usuario.id)).filter(Usuario.atelie_id.isnot(None))
        .group_by(Usuario.atelie_id).all()
    )
    return render_template(
        "atelies/listar.html",
        atelies=atelies,
        usuarios=usuarios,
        alunos=_contagem(Aluno),
        vendas=_contagem(Venda),
        atual=session.get(CHAVE_SESSAO_ATELIE),
        agora=datetime.utcnow(),
    )


def _dados_basicos(form):
    return {
        "responsavel": texto(form, "responsavel"),
        "telefone": texto(form, "telefone"),
        "email": (texto(form, "email") or "").lower() or None,
        "observacoes": texto(form, "observacoes"),
    }


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    atelie = Atelie(ativo=True)
    admin = {"nome": "", "email": ""}
    if request.method == "POST":
        admin = {"nome": texto(request.form, "admin_nome") or "", "email": texto(request.form, "admin_email") or ""}
        senha = request.form.get("admin_senha") or ""
        try:
            if senha != (request.form.get("admin_confirmacao") or ""):
                raise ValueError("A confirmação não confere com a senha do administrador.")
            atelie = criar_atelie_com_admin(
                texto(request.form, "nome"), admin["nome"], admin["email"], senha, **_dados_basicos(request.form)
            )
            flash(f"Ateliê {atelie.nome} criado. O administrador já pode entrar com {admin['email']}.", "sucesso")
            return redirect(url_for("atelies.listar"))
        except ValueError as e:
            db.session.rollback()
            atelie = Atelie(ativo=True, nome=texto(request.form, "nome"), **_dados_basicos(request.form))
            flash(str(e), "erro")
    return render_template("atelies/form.html", atelie=atelie, admin=admin)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    atelie = db.get_or_404(Atelie, id)
    if request.method == "POST":
        nome = texto(request.form, "nome")
        if not nome:
            flash("Informe o nome do ateliê.", "erro")
        else:
            atelie.nome = nome[:120]
            atelie.ativo = checkbox(request.form, "ativo")
            for campo, valor in _dados_basicos(request.form).items():
                setattr(atelie, campo, valor)
            db.session.commit()
            flash("Ateliê atualizado." + ("" if atelie.ativo else " O acesso dos usuários dele está bloqueado."), "sucesso")
            return redirect(url_for("atelies.listar"))
    return render_template("atelies/form.html", atelie=atelie, admin=None)


@bp.route("/<int:id>/acessar", methods=["POST"])
def acessar(id):
    atelie = db.get_or_404(Atelie, id)
    session[CHAVE_SESSAO_ATELIE] = atelie.id
    flash(f"Você está no ateliê {atelie.nome}.", "sucesso")
    return redirect(url_for("main.painel"))


@bp.route("/sair", methods=["POST"])
def sair():
    session.pop(CHAVE_SESSAO_ATELIE, None)
    return redirect(url_for("atelies.listar"))
