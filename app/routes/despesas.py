from datetime import date
from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Despesa, Material, Professor
from ..models.despesa import CATEGORIAS_DESPESA, FORMULARIO_POR_CATEGORIA
from ..models.venda import FORMAS_PAGAMENTO
from ..seguranca import admin_obrigatorio, url_interna
from ..services.despesas import desfazer_entrada, repetir, salvar_despesa
from ..services.mensalidades import ler_competencia
from ..services.relatorios import fim_do_mes
from ..utils import data, inteiro, texto

bp = Blueprint("despesas", __name__, url_prefix="/despesas")

STATUS = ["A pagar", "Atrasada", "Paga"]


@bp.before_request
@admin_obrigatorio
def somente_admin():
    return None


def _voltar():
    destino = request.form.get("voltar") or request.referrer
    return redirect(destino if url_interna(destino) else url_for("despesas.listar"))


def _render_form(despesa):
    materiais = Material.query.order_by(Material.tipo, Material.nome).all()
    return render_template(
        "despesas/form.html",
        despesa=despesa,
        categorias=CATEGORIAS_DESPESA,
        materiais=materiais,
        professores=Professor.query.filter_by(ativo=True).order_by(Professor.nome).all(),
        regras=FORMULARIO_POR_CATEGORIA,
        formas=FORMAS_PAGAMENTO,
        hoje=date.today(),
    )


@bp.route("/")
def listar():
    """Por padrão: contas do mês (pelo vencimento) + todas as atrasadas de meses anteriores."""
    competencia = ler_competencia(request.args.get("mes"))
    categoria = request.args.get("categoria", "")
    status = request.args.get("status", "")

    no_mes = db.and_(Despesa.vencimento >= competencia, Despesa.vencimento <= fim_do_mes(competencia))
    atrasadas_antes = db.and_(Despesa.vencimento < competencia, Despesa.data_pagamento.is_(None))
    query = Despesa.query.filter(db.or_(no_mes, atrasadas_antes))
    if categoria:
        query = query.filter(Despesa.categoria == categoria)
    despesas = query.order_by(Despesa.vencimento, Despesa.id).all()
    if status:
        despesas = [d for d in despesas if d.status == status]

    def soma(lista):
        return sum((Decimal(d.valor) for d in lista), Decimal("0"))

    return render_template(
        "despesas/listar.html",
        despesas=despesas,
        competencia=competencia,
        categoria=categoria,
        status=status,
        categorias=CATEGORIAS_DESPESA,
        status_lista=STATUS,
        formas=FORMAS_PAGAMENTO,
        total=soma(despesas),
        pago=soma([d for d in despesas if d.paga]),
        a_pagar=soma([d for d in despesas if not d.paga]),
        atrasado=soma([d for d in despesas if d.atrasada]),
    )


@bp.route("/nova", methods=["GET", "POST"])
def nova():
    fornecedor = (request.args.get("fornecedor") or "").strip() or None
    despesa = Despesa(vencimento=date.today(), fornecedor=fornecedor,
                      categoria=request.args.get("categoria", "Material" if fornecedor else "Outros"))
    if request.method == "POST":
        try:
            salvar_despesa(despesa, request.form)
            db.session.add(despesa)
            meses = 0
            if FORMULARIO_POR_CATEGORIA.get(despesa.categoria, {}).get("repetir"):
                meses = max(0, min(inteiro(request.form, "repetir_meses") or 0, 11))
            ultima = despesa
            for _ in range(meses):
                ultima = repetir(ultima)
            db.session.commit()
            extra = " e entrada no estoque feita" if despesa.entrou_estoque else ""
            if meses:
                extra += f", e também nos próximos {meses} meses" if meses > 1 else ", e também no mês seguinte"
            flash(f"Despesa lançada{extra}.", "sucesso")
            return redirect(url_for("despesas.listar", mes=despesa.vencimento.strftime("%Y-%m")))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(despesa)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    despesa = db.get_or_404(Despesa, id)
    if request.method == "POST":
        try:
            salvar_despesa(despesa, request.form)
            db.session.commit()
            flash("Despesa atualizada.", "sucesso")
            return redirect(url_for("despesas.listar", mes=despesa.vencimento.strftime("%Y-%m")))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(despesa)


@bp.route("/<int:id>/pagar", methods=["POST"])
def pagar(id):
    despesa = db.get_or_404(Despesa, id)
    despesa.data_pagamento = data(request.form, "data_pagamento", date.today())
    despesa.forma_pagamento = texto(request.form, "forma_pagamento")
    db.session.commit()
    flash(f"{despesa.descricao} marcada como paga.", "sucesso")
    return _voltar()


@bp.route("/<int:id>/estornar", methods=["POST"])
def estornar(id):
    despesa = db.get_or_404(Despesa, id)
    despesa.data_pagamento = None
    despesa.forma_pagamento = None
    db.session.commit()
    flash("Pagamento desfeito.", "sucesso")
    return _voltar()


@bp.route("/<int:id>/repetir", methods=["POST"])
def repetir_proximo_mes(id):
    despesa = db.get_or_404(Despesa, id)
    copia = repetir(despesa)
    db.session.commit()
    flash(f"{copia.descricao} lançada para {copia.vencimento:%d/%m/%Y}.", "sucesso")
    return _voltar()


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    despesa = db.get_or_404(Despesa, id)
    try:
        desfazer_entrada(despesa)
    except ValueError as e:
        db.session.rollback()
        flash(str(e), "erro")
        return _voltar()
    db.session.delete(despesa)
    db.session.commit()
    flash("Despesa excluída.", "sucesso")
    return _voltar()
