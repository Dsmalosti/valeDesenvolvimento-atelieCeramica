from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, render_template, request, url_for
from flask_login import current_user

from ..services.financeiro import FONTES, grafico, receitas_por_mes, resumo_mes
from ..services.busca import buscar
from ..services.painel import acoes_rapidas, pendencias, primeiros_passos
from ..services.relatorios import resumo_painel

bp = Blueprint("main", __name__)


@bp.route("/manifest.webmanifest")
def manifest():
    """Dados para instalar o sistema no celular (ícone na tela inicial), com o nome configurado."""
    nome = current_app.config["NOME_SISTEMA"]
    resposta = jsonify({
        "name": nome,
        "short_name": nome,
        "description": "Gestão do ateliê de cerâmica: vendas, alunos, fornadas e financeiro.",
        "lang": "pt-BR",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#F8F4EC",
        "theme_color": "#011D16",
        "icons": [
            {"src": url_for("static", filename="img/favicon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": url_for("static", filename="img/favicon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
        ],
    })
    resposta.mimetype = "application/manifest+json"
    return resposta


@bp.route("/")
def painel():
    contexto = resumo_painel()
    contexto.update(pendencias=pendencias(), acoes=acoes_rapidas(), primeiros_passos=primeiros_passos(),
                    agora_hora=(datetime.utcnow() - timedelta(hours=3)).hour)  # horário de Brasília
    if current_user.is_admin:  # gráfico de receitas só para administradores
        contexto["grafico"] = grafico(receitas_por_mes(6), altura=160)
        contexto["fontes"] = FONTES
        contexto["financas"] = resumo_mes()
    return render_template("main/painel.html", **contexto)


@bp.route("/buscar")
def busca():
    """Busca geral (Ctrl+K no teclado)."""
    consulta = request.args.get("q", "").strip()
    resultados = buscar(consulta) if consulta else []
    return render_template("main/busca.html", consulta=consulta, resultados=resultados)
