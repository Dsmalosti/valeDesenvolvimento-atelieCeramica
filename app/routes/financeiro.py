from flask import Blueprint, render_template, request

from ..seguranca import admin_obrigatorio
from ..services.financeiro import (
    FONTES,
    a_pagar,
    a_receber,
    despesas_por_categoria,
    fluxo_caixa,
    grafico,
    grafico_fluxo,
    previsao,
    receitas_por_mes,
    resumo_estoque,
    totais,
)

bp = Blueprint("financeiro", __name__, url_prefix="/financeiro")

PERIODOS = [6, 12, 24]


@bp.before_request
@admin_obrigatorio
def somente_admin():
    """Visão financeira completa do ateliê: só administradores."""
    return None


def _meses():
    meses = request.args.get("meses", 12, type=int)
    return meses if meses in PERIODOS else 12


@bp.route("/")
def resumo():
    meses = _meses()
    linhas = receitas_por_mes(meses)
    return render_template(
        "financeiro/resumo.html",
        aba="resumo",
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


@bp.route("/fluxo")
def fluxo():
    meses = _meses()
    linhas = receitas_por_mes(meses)
    fluxo_meses = fluxo_caixa(linhas)
    return render_template(
        "financeiro/fluxo.html",
        aba="fluxo",
        fluxo=fluxo_meses,
        totais=totais(linhas),
        previsao=previsao(30),
        grafico=grafico_fluxo(fluxo_meses),
        meses=meses,
        periodos=PERIODOS,
    )


@bp.route("/estoque")
def estoque():
    meses = _meses()
    linhas = receitas_por_mes(meses)
    return render_template(
        "financeiro/estoque.html",
        aba="estoque",
        e=resumo_estoque(linhas),
        meses=meses,
        periodos=PERIODOS,
    )
