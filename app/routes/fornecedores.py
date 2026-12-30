from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import func

from ..extensions import db
from ..models import Despesa, Fornecedor, Material
from ..models.fornecedor import CATEGORIAS_FORNECEDOR
from ..utils import checkbox, texto

bp = Blueprint("fornecedores", __name__, url_prefix="/fornecedores")


def nomes_fornecedores():
    """Para as sugestões do campo "Fornecedor" em compras e materiais."""
    return [f.nome for f in Fornecedor.query.filter_by(ativo=True).order_by(Fornecedor.nome)]


CATEGORIA_POR_DESPESA = {"Material": "Matérias-primas", "Manutenção": "Fornos e manutenção",
                         "Embalagens/frete": "Embalagens"}


def garantir_fornecedor(nome, categoria_despesa=None):
    """Nome digitado numa compra ou material que ainda não está em Fornecedores: cadastra na hora.
    Devolve True se criou um fornecedor novo."""
    nome = (nome or "").strip()
    if not nome:
        return False
    if Fornecedor.query.filter(_do_fornecedor(Fornecedor.nome, nome)).first():
        return False
    db.session.add(Fornecedor(nome=nome[:120], ativo=True,
                              categoria=CATEGORIA_POR_DESPESA.get(categoria_despesa)))
    return True


def _do_fornecedor(coluna, nome):
    return func.lower(func.trim(coluna)) == nome.strip().lower()


def _preencher(fornecedor, form):
    fornecedor.nome = texto(form, "nome")
    if not fornecedor.nome:
        raise ValueError("Informe o nome do fornecedor.")
    repetido = Fornecedor.query.filter(_do_fornecedor(Fornecedor.nome, fornecedor.nome))
    if fornecedor.id:
        repetido = repetido.filter(Fornecedor.id != fornecedor.id)
    if repetido.first():
        raise ValueError(f"Já existe um fornecedor chamado '{fornecedor.nome}'.")
    fornecedor.categoria = texto(form, "categoria")
    fornecedor.contato = texto(form, "contato")
    fornecedor.telefone = texto(form, "telefone")
    fornecedor.email = texto(form, "email")
    fornecedor.documento = texto(form, "documento")
    fornecedor.site = texto(form, "site")
    fornecedor.endereco = texto(form, "endereco")
    fornecedor.prazo_entrega = texto(form, "prazo_entrega")
    fornecedor.observacoes = texto(form, "observacoes")
    fornecedor.ativo = checkbox(form, "ativo")


def _compras_por_fornecedor():
    """{nome em minúsculas: (quantidade de compras, total)} de todas as despesas com fornecedor."""
    linhas = (
        db.session.query(func.lower(func.trim(Despesa.fornecedor)), func.count(Despesa.id), func.sum(Despesa.valor))
        .filter(Despesa.fornecedor.isnot(None))
        .group_by(func.lower(func.trim(Despesa.fornecedor)))
        .all()
    )
    return {nome: (qtd, total or Decimal("0")) for nome, qtd, total in linhas}


@bp.route("/")
def listar():
    busca = request.args.get("q", "").strip()
    categoria = request.args.get("categoria", "")
    query = Fornecedor.query
    if busca:
        like = f"%{busca}%"
        query = query.filter(db.or_(Fornecedor.nome.ilike(like), Fornecedor.contato.ilike(like),
                                    Fornecedor.telefone.ilike(like), Fornecedor.observacoes.ilike(like)))
    if categoria:
        query = query.filter_by(categoria=categoria)
    fornecedores = query.order_by(Fornecedor.ativo.desc(), Fornecedor.nome).all()
    return render_template("fornecedores/listar.html", fornecedores=fornecedores, busca=busca,
                           categoria=categoria, categorias=CATEGORIAS_FORNECEDOR, compras=_compras_por_fornecedor())


@bp.route("/<int:id>")
def detalhe(id):
    fornecedor = db.get_or_404(Fornecedor, id)
    compras = (Despesa.query.filter(_do_fornecedor(Despesa.fornecedor, fornecedor.nome))
               .order_by(Despesa.vencimento.desc()).all())
    materiais = (Material.query.filter(_do_fornecedor(Material.fornecedor, fornecedor.nome))
                 .order_by(Material.nome).all())
    total = sum((Decimal(d.valor) for d in compras), Decimal("0"))
    return render_template("fornecedores/detalhe.html", fornecedor=fornecedor, compras=compras,
                           materiais=materiais, total=total)


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    fornecedor = Fornecedor(ativo=True)
    if request.method == "POST":
        try:
            _preencher(fornecedor, request.form)
            db.session.add(fornecedor)
            db.session.commit()
            flash("Fornecedor cadastrado.", "sucesso")
            return redirect(url_for("fornecedores.detalhe", id=fornecedor.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return render_template("fornecedores/form.html", fornecedor=fornecedor, categorias=CATEGORIAS_FORNECEDOR)


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
def editar(id):
    fornecedor = db.get_or_404(Fornecedor, id)
    if request.method == "POST":
        nome_antigo = fornecedor.nome
        try:
            _preencher(fornecedor, request.form)
            if fornecedor.nome != nome_antigo:
                # renomeou: as compras e os materiais continuam ligados a ele
                for modelo in (Despesa, Material):
                    for obj in modelo.query.filter(_do_fornecedor(modelo.fornecedor, nome_antigo)):
                        obj.fornecedor = fornecedor.nome
            db.session.commit()
            flash("Fornecedor atualizado.", "sucesso")
            return redirect(url_for("fornecedores.detalhe", id=fornecedor.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "erro")
    return render_template("fornecedores/form.html", fornecedor=fornecedor, categorias=CATEGORIAS_FORNECEDOR)


@bp.route("/<int:id>/excluir", methods=["POST"])
def excluir(id):
    fornecedor = db.get_or_404(Fornecedor, id)
    db.session.delete(fornecedor)
    db.session.commit()
    flash("Fornecedor excluído. As compras antigas continuam com o nome dele.", "sucesso")
    return redirect(url_for("fornecedores.listar"))
