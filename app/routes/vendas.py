from datetime import date
from types import SimpleNamespace

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Cliente, Orcamento, Produto, Venda
from ..models.venda import FORMAS_PAGAMENTO, STATUS_VENDA
from ..services.relatorios import fim_do_mes, inicio_do_mes, relatorio_vendas
from ..services.vendas import devolver_estoque, salvar_venda
from ..utils import com_proximo_passo, data

bp = Blueprint("vendas", __name__, url_prefix="/vendas")


def _periodo():
    """Lê ?inicio=&fim= da URL; padrão = mês atual."""
    try:
        inicio = data(request.args, "inicio", inicio_do_mes())
        fim = data(request.args, "fim", fim_do_mes())
    except ValueError:
        inicio, fim = inicio_do_mes(), fim_do_mes()
    return inicio, fim


def _render_form(venda, orcamento=None):
    clientes = Cliente.query.filter_by(ativo=True).order_by(Cliente.nome).all()
    produtos = Produto.query.filter_by(ativo=True).order_by(Produto.nome).all()
    return render_template(
        "vendas/form.html",
        venda=venda,
        clientes=clientes,
        produtos=produtos,
        formas=FORMAS_PAGAMENTO,
        status_lista=STATUS_VENDA,
        orcamento=orcamento,
        itens_orcamento=_itens_do_orcamento(orcamento) if orcamento and request.method == "GET" else None,
    )


def _orcamento_da_venda():
    """Orçamento que está virando venda (?orcamento=<id> na tela ou campo orcamento_id no formulário)."""
    orc_id = request.values.get("orcamento", type=int) or request.form.get("orcamento_id", type=int)
    if not orc_id:
        return None
    orc = db.get_or_404(Orcamento, orc_id)
    if orc.status == "Convertido":
        return "convertido"
    return orc


def _itens_do_orcamento(orc):
    """Linhas da venda já preenchidas com os itens do orçamento (os preços combinados com o cliente)."""
    return [SimpleNamespace(produto_id=i.produto_id, quantidade=i.quantidade, preco_unitario=i.preco_unitario,
                            descricao=i.descricao) for i in orc.itens]


@bp.route("/")
def listar():
    inicio, fim = _periodo()
    status = request.args.get("status", "")
    query = Venda.query.filter(Venda.data >= inicio, Venda.data <= fim)
    if status:
        query = query.filter_by(status=status)
    vendas = query.order_by(Venda.data.desc(), Venda.id.desc()).all()
    return render_template(
        "vendas/listar.html", vendas=vendas, inicio=inicio, fim=fim, status=status, status_lista=STATUS_VENDA
    )


@bp.route("/relatorio")
def relatorio():
    inicio, fim = _periodo()
    return render_template("vendas/relatorio.html", inicio=inicio, fim=fim, **relatorio_vendas(inicio, fim))


@bp.route("/<int:id>")
def detalhe(id):
    venda = db.get_or_404(Venda, id)
    return render_template("vendas/detalhe.html", venda=venda)


@bp.route("/nova", methods=["GET", "POST"])
def nova():
    orcamento = _orcamento_da_venda()
    if orcamento == "convertido":
        flash("Este orçamento já virou venda.", "erro")
        return redirect(url_for("orcamentos.listar"))
    venda = Venda(data=date.today(), status="Paga")
    if orcamento:
        venda.cliente_id = orcamento.cliente_id
        venda.desconto = orcamento.desconto
        venda.observacoes = f"Orçamento #{orcamento.id}" + (f" · {orcamento.nome_cliente}" if orcamento.nome_cliente else "")
    if request.method == "POST":
        try:
            salvar_venda(venda, request.form, nova=True)
            db.session.add(venda)
            if orcamento:
                db.session.flush()
                orcamento.status = "Convertido"
                orcamento.venda_id = venda.id
            db.session.commit()
            flash(com_proximo_passo("Venda registrada" + (f" a partir do orçamento #{orcamento.id}." if orcamento else "."),
                                    "Registrar outra venda", url_for("vendas.nova")), "sucesso")
            return redirect(url_for("vendas.detalhe", id=venda.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(venda, orcamento)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    venda = db.get_or_404(Venda, id)
    if request.method == "POST":
        try:
            salvar_venda(venda, request.form, nova=False)
            db.session.commit()
            flash("Venda atualizada.", "sucesso")
            return redirect(url_for("vendas.detalhe", id=venda.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(venda)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    venda = db.get_or_404(Venda, id)
    devolver_estoque(venda)
    for orc in Orcamento.query.filter_by(venda_id=venda.id):
        orc.venda_id = None
        orc.status = "Aprovado"  # o orçamento volta a poder virar venda
    db.session.delete(venda)
    db.session.commit()
    flash("Venda excluída e estoque devolvido.", "sucesso")
    return redirect(url_for("vendas.listar"))
