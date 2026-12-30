from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Aluno, Mensalidade
from ..models.mensalidade import vencimento_no_mes
from ..models.venda import FORMAS_PAGAMENTO
from ..services.mensalidades import gerar_mensalidades, ler_competencia, resumo
from ..utils import data, decimal, inteiro, texto

bp = Blueprint("mensalidades", __name__, url_prefix="/mensalidades")

STATUS = ["Em aberto", "Atrasada", "Paga"]


def _voltar(mensalidade=None):
    """Volta para a lista de onde o usuário veio (mês ou aluno)."""
    origem = request.form.get("voltar") or request.args.get("voltar")
    if origem == "ficha" and mensalidade:
        return redirect(url_for("alunos.ficha", id=mensalidade.aluno_id))
    if origem == "aluno" and mensalidade:
        return redirect(url_for("mensalidades.listar", aluno_id=mensalidade.aluno_id))
    if origem == "atrasadas":
        return redirect(url_for("mensalidades.listar", status="Atrasada"))
    mes = mensalidade.competencia.strftime("%Y-%m") if mensalidade else None
    return redirect(url_for("mensalidades.listar", mes=mes))


@bp.route("/")
def listar():
    status = request.args.get("status", "")
    aluno_id = request.args.get("aluno_id", type=int)
    aluno = db.session.get(Aluno, aluno_id) if aluno_id else None

    query = Mensalidade.query.join(Aluno)
    if aluno:
        competencia = None
        query = query.filter(Mensalidade.aluno_id == aluno.id).order_by(Mensalidade.competencia.desc())
    elif status == "Atrasada" and not request.args.get("mes"):
        # vindo do painel: todas as atrasadas, de qualquer mês
        competencia = None
        query = query.filter(Mensalidade.data_pagamento.is_(None), Mensalidade.vencimento < date.today()) \
            .order_by(Mensalidade.vencimento, Aluno.nome)
    else:
        competencia = ler_competencia(request.args.get("mes"))
        query = query.filter(Mensalidade.competencia == competencia).order_by(Aluno.nome)

    mensalidades = query.all()
    totais = resumo(mensalidades)
    if status:
        mensalidades = [m for m in mensalidades if m.status == status]

    return render_template(
        "mensalidades/listar.html",
        mensalidades=mensalidades,
        totais=totais,
        competencia=competencia,
        aluno=aluno,
        status=status,
        status_lista=STATUS,
    )


@bp.route("/gerar", methods=["POST"])
def gerar():
    competencia = ler_competencia(request.form.get("mes"))
    criadas, existentes = gerar_mensalidades(competencia)
    if criadas:
        flash(f"{criadas} mensalidade(s) gerada(s) para {competencia:%m/%Y}.", "sucesso")
    else:
        flash(
            f"Nenhuma mensalidade nova para {competencia:%m/%Y}: "
            f"{existentes} já existia(m) e os demais alunos ativos estão sem valor de mensalidade.",
            "erro" if not existentes else "sucesso",
        )
    return redirect(url_for("mensalidades.listar", mes=competencia.strftime("%Y-%m")))


@bp.route("/nova", methods=["GET", "POST"])
def nova():
    """Lança uma mensalidade avulsa (ex.: aluno que entrou no meio do mês)."""
    alunos = Aluno.query.filter_by(ativo=True).order_by(Aluno.nome).all()
    aluno_id = request.values.get("aluno_id", type=int)
    competencia = ler_competencia(request.values.get("mes"))
    aluno = db.session.get(Aluno, aluno_id) if aluno_id else None
    mensalidade = Mensalidade(
        aluno_id=aluno_id,
        competencia=competencia,
        valor=aluno.mensalidade if aluno else None,
        vencimento=vencimento_no_mes(competencia, aluno.dia_vencimento if aluno else None),
    )

    if request.method == "POST":
        try:
            mensalidade.aluno_id = inteiro(request.form, "aluno_id")
            if not mensalidade.aluno_id or not db.session.get(Aluno, mensalidade.aluno_id):
                raise ValueError("Selecione o aluno.")
            mensalidade.valor = decimal(request.form, "valor")
            if mensalidade.valor is None or mensalidade.valor <= 0:
                raise ValueError("Informe o valor.")
            mensalidade.vencimento = data(request.form, "vencimento")
            if not mensalidade.vencimento:
                raise ValueError("Informe o vencimento.")
            mensalidade.observacoes = texto(request.form, "observacoes")
            if Mensalidade.query.filter_by(aluno_id=mensalidade.aluno_id, competencia=competencia).first():
                raise ValueError(f"Este aluno já tem mensalidade em {competencia:%m/%Y}. Edite a existente.")
            db.session.add(mensalidade)
            db.session.commit()
            flash("Mensalidade lançada.", "sucesso")
            return _voltar(mensalidade)
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")

    return render_template("mensalidades/form.html", mensalidade=mensalidade, alunos=alunos, competencia=competencia)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    mensalidade = db.get_or_404(Mensalidade, id)
    if request.method == "POST":
        try:
            mensalidade.valor = decimal(request.form, "valor")
            if mensalidade.valor is None or mensalidade.valor <= 0:
                raise ValueError("Informe o valor.")
            mensalidade.vencimento = data(request.form, "vencimento")
            if not mensalidade.vencimento:
                raise ValueError("Informe o vencimento.")
            mensalidade.observacoes = texto(request.form, "observacoes")
            db.session.commit()
            flash("Mensalidade atualizada.", "sucesso")
            return _voltar(mensalidade)
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return render_template(
        "mensalidades/form.html", mensalidade=mensalidade, alunos=[mensalidade.aluno], competencia=mensalidade.competencia
    )


@bp.route("/<int:id>/receber", methods=["GET", "POST"])
def receber(id):
    mensalidade = db.get_or_404(Mensalidade, id)
    if mensalidade.paga:
        flash("Esta mensalidade já está paga.", "erro")
        return _voltar(mensalidade)
    if request.method == "POST":
        try:
            mensalidade.data_pagamento = data(request.form, "data_pagamento")
            if not mensalidade.data_pagamento:
                raise ValueError("Informe a data do pagamento.")
            mensalidade.valor_pago = decimal(request.form, "valor_pago", mensalidade.valor)
            if mensalidade.valor_pago <= 0:
                raise ValueError("O valor pago precisa ser maior que zero.")
            mensalidade.forma_pagamento = texto(request.form, "forma_pagamento")
            db.session.commit()
            flash(f"Pagamento de {mensalidade.aluno.nome} registrado.", "sucesso")
            return _voltar(mensalidade)
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return render_template("mensalidades/receber.html", mensalidade=mensalidade, formas=FORMAS_PAGAMENTO, hoje=date.today())


@bp.route("/<int:id>/estornar", methods=["POST"])
def estornar(id):
    """Desfaz um pagamento lançado por engano."""
    mensalidade = db.get_or_404(Mensalidade, id)
    mensalidade.data_pagamento = None
    mensalidade.valor_pago = None
    mensalidade.forma_pagamento = None
    db.session.commit()
    flash("Pagamento estornado. A mensalidade voltou a ficar em aberto.", "sucesso")
    return _voltar(mensalidade)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    mensalidade = db.get_or_404(Mensalidade, id)
    if mensalidade.paga:
        flash("Estorne o pagamento antes de excluir esta mensalidade.", "erro")
        return _voltar(mensalidade)
    resposta = _voltar(mensalidade)  # monta antes de apagar o registro
    db.session.delete(mensalidade)
    db.session.commit()
    flash("Mensalidade excluída.", "sucesso")
    return resposta
