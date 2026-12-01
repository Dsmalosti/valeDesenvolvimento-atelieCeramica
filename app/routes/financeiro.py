from flask import Blueprint, render_template, request

from ..seguranca import admin_obrigatorio
from ..services.financeiro import (
    FONTES,
    a_pagar,
    a_receber,
    despesas_por_categoria,
    grafico,
    receitas_por_mes,
    totais,
)

bp = Blueprint("financeiro", __name__, url_prefix="/financeiro")

PERIODOS = [6, 12, 24]


@bp.before_request
@admin_obrigatorio
def somente_admin():
    """Visão financeira completa do ateliê: só administradores."""
    return None


@bp.route("/")
def resumo():
    meses = request.args.get("meses", 12, type=int)
    if meses not in PERIODOS:
        meses = 12
    linhas = receitas_por_mes(meses)
    return render_template(
        "financeiro/resumo.html",
        linhas=linhas,
        totais=totais(linhas),
        receber=a_receber(),
        pagar=a_pagar(),
        por_categoria=despesas_por_categoria(linhas),
        grafico=grafico(linhas),
        fontes=FONTES,
        meses=meses,
        periodos=PERIODOS,
    )
