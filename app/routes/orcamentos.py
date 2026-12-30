from datetime import date, timedelta

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..extensions import db
from ..models import Cliente, ItemOrcamento, Orcamento, Produto
from ..models.orcamento import STATUS_ORCAMENTO
from ..utils import data, decimal, inteiro, texto

bp = Blueprint("orcamentos", __name__, url_prefix="/orcamentos")

VALIDADE_PADRAO_DIAS = 15
STATUS_EDITAVEIS = ["Aberto", "Aprovado", "Recusado"]  # "Convertido" é o sistema que marca


def _ler_itens(form):
    produtos_ids = form.getlist("item_produto")
    descricoes = form.getlist("item_descricao")
    quantidades = form.getlist("item_quantidade")
    precos = form.getlist("item_preco")
    itens = []
    for linha, (pid, desc, qtd, preco) in enumerate(zip(produtos_ids, descricoes, quantidades, precos), start=1):
        pid, desc = (pid or "").strip(), (desc or "").strip()
        if not pid and not desc:
            continue
        produto = None
        if pid:
            produto = db.session.get(Produto, int(pid)) if pid.isdigit() else None
            if produto is None:
                raise ValueError(f"Produto da linha {linha} não encontrado.")
        quantidade = inteiro({"q": qtd}, "q", 1)
        if quantidade <= 0:
            raise ValueError(f"Quantidade inválida na linha {linha}.")
        preco_unit = decimal({"p": preco}, "p")
        if preco_unit is None:
            preco_unit = produto.preco if produto else None
        if preco_unit is None or preco_unit < 0:
            raise ValueError(f"Informe o preço da linha {linha}.")
        itens.append(ItemOrcamento(produto=produto, descricao=(desc or produto.nome)[:200],
                                   quantidade=quantidade, preco_unitario=preco_unit))
    if not itens:
        raise ValueError("Adicione pelo menos um item ao orçamento.")
    return itens


def _preencher(orc, form):
    orc.cliente_id = inteiro(form, "cliente_id")
    if orc.cliente_id and not db.session.get(Cliente, orc.cliente_id):
        raise ValueError("Cliente não encontrado.")
    orc.nome_cliente = None if orc.cliente_id else texto(form, "nome_cliente")
    if not orc.cliente_id and not orc.nome_cliente:
        raise ValueError("Escolha o cliente ou escreva o nome de quem pediu o orçamento.")
    orc.contato = texto(form, "contato")
    orc.data = data(form, "data")
    if not orc.data:
        raise ValueError("Informe a data do orçamento.")
    orc.validade = data(form, "validade")
    if orc.validade and orc.validade < orc.data:
        raise ValueError("A validade não pode ser antes da data do orçamento.")
    orc.prazo_entrega = texto(form, "prazo_entrega")
    status = texto(form, "status") or "Aberto"
    if status not in STATUS_EDITAVEIS:
        raise ValueError("Situação inválida.")
    orc.status = status
    orc.desconto = decimal(form, "desconto", 0)
    if orc.desconto < 0:
        raise ValueError("O desconto não pode ser negativo.")
    orc.condicoes = texto(form, "condicoes")
    orc.observacoes = texto(form, "observacoes")
    itens = _ler_itens(form)
    orc.itens.clear()
    orc.itens.extend(itens)
    if orc.desconto > orc.subtotal:
        raise ValueError("O desconto não pode ser maior que o valor dos itens.")


def _render_form(orc):
    clientes = Cliente.query.filter_by(ativo=True).order_by(Cliente.nome).all()
    produtos = Produto.query.filter_by(ativo=True).order_by(Produto.nome).all()
    return render_template("orcamentos/form.html", orc=orc, clientes=clientes, produtos=produtos,
                           status_lista=STATUS_EDITAVEIS)


def _buscar_editavel(id):
    orc = db.get_or_404(Orcamento, id)
    if orc.status == "Convertido":
        flash("Este orçamento já virou venda e não pode mais ser alterado.", "erro")
        return orc, redirect(url_for("orcamentos.detalhe", id=orc.id))
    return orc, None


@bp.route("/")
def listar():
    status = request.args.get("status", "")
    busca = request.args.get("q", "").strip()
    query = Orcamento.query.outerjoin(Cliente, Orcamento.cliente_id == Cliente.id)
    if status:
        query = query.filter(Orcamento.status == status)
    if busca:
        like = f"%{busca}%"
        query = query.filter(db.or_(Cliente.nome.ilike(like), Orcamento.nome_cliente.ilike(like),
                                    Orcamento.observacoes.ilike(like)))
    orcamentos = query.order_by(Orcamento.data.desc(), Orcamento.id.desc()).all()
    return render_template("orcamentos/listar.html", orcamentos=orcamentos, status=status, busca=busca,
                           status_lista=STATUS_ORCAMENTO)


@bp.route("/<int:id>")
def detalhe(id):
    return render_template("orcamentos/detalhe.html", orc=db.get_or_404(Orcamento, id))


@bp.route("/<int:id>/imprimir")
def imprimir(id):
    """Versão para o cliente: imprimir ou salvar em PDF e mandar."""
    return render_template("orcamentos/imprimir.html", orc=db.get_or_404(Orcamento, id))


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    hoje = date.today()
    orc = Orcamento(data=hoje, validade=hoje + timedelta(days=VALIDADE_PADRAO_DIAS), status="Aberto",
                    cliente_id=request.args.get("cliente_id", type=int))
    if request.method == "POST":
        try:
            _preencher(orc, request.form)
            db.session.add(orc)
            db.session.commit()
            flash("Orçamento criado.", "sucesso")
            return redirect(url_for("orcamentos.detalhe", id=orc.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(orc)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    orc, bloqueio = _buscar_editavel(id)
    if bloqueio:
        return bloqueio
    if request.method == "POST":
        try:
            _preencher(orc, request.form)
            db.session.commit()
            flash("Orçamento atualizado.", "sucesso")
            return redirect(url_for("orcamentos.detalhe", id=orc.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return _render_form(orc)


@bp.route("/<int:id>/situacao", methods=["POST"])
def situacao(id):
    orc, bloqueio = _buscar_editavel(id)
    if bloqueio:
        return bloqueio
    status = request.form.get("status")
    if status not in STATUS_EDITAVEIS:
        flash("Situação inválida.", "erro")
    else:
        orc.status = status
        db.session.commit()
        flash(f"Orçamento marcado como {status.lower()}.", "sucesso")
    return redirect(url_for("orcamentos.detalhe", id=orc.id))


@bp.route("/<int:id>/duplicar", methods=["POST"])
def duplicar(id):
    orig = db.get_or_404(Orcamento, id)
    hoje = date.today()
    copia = Orcamento(cliente_id=orig.cliente_id, nome_cliente=orig.nome_cliente, contato=orig.contato,
                      data=hoje, validade=hoje + timedelta(days=VALIDADE_PADRAO_DIAS), status="Aberto",
                      prazo_entrega=orig.prazo_entrega, desconto=orig.desconto, condicoes=orig.condicoes,
                      observacoes=orig.observacoes)
    copia.itens = [ItemOrcamento(produto_id=i.produto_id, descricao=i.descricao, quantidade=i.quantidade,
                                 preco_unitario=i.preco_unitario) for i in orig.itens]
    db.session.add(copia)
    db.session.commit()
    flash(f"Cópia criada a partir do orçamento #{orig.id}.", "sucesso")
    return redirect(url_for("orcamentos.editar", id=copia.id))


@bp.route("/<int:id>/gerar-venda", methods=["POST"])
def gerar_venda(id):
    orc, bloqueio = _buscar_editavel(id)
    if bloqueio:
        return bloqueio
    if orc.status == "Recusado":
        flash("Este orçamento foi recusado. Reabra-o antes de gerar a venda.", "erro")
        return redirect(url_for("orcamentos.detalhe", id=orc.id))
    # a venda é conferida e salva na tela de venda (lá ficam a baixa do estoque e as validações)
    return redirect(url_for("vendas.nova", orcamento=orc.id))


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    orc = db.get_or_404(Orcamento, id)
    db.session.delete(orc)
    db.session.commit()
    flash("Orçamento excluído." + (" A venda gerada por ele continua registrada." if orc.venda_id else ""), "sucesso")
    return redirect(url_for("orcamentos.listar"))
