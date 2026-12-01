from decimal import Decimal

from ..extensions import db
from ..models import Aluno, Cliente, Fornada, QueimaTerceiro
from ..models.forno import TIPOS_QUEIMA
from ..models.queima import FORMAS_COBRANCA, STATUS_QUEIMA
from ..utils import data, decimal, inteiro, texto


def _media(valores):
    valores = [v for v in valores if v is not None]
    return (sum(valores, Decimal("0")) / len(valores)) if valores else None


def custos_de_referencia(tipo_queima=None, ultimas=10):
    """Custo médio por kg e por m³ das últimas fornadas concluídas (do mesmo tipo, se houver)."""
    base = Fornada.query.filter(Fornada.status == "Concluída").order_by(Fornada.data.desc())
    fornadas = base.filter(Fornada.tipo_queima == tipo_queima).limit(ultimas).all() if tipo_queima else []
    mesmo_tipo = bool(fornadas)
    if not fornadas:
        fornadas = base.limit(ultimas).all()
    return {
        "por_kg": _media([f.custo_por_kg for f in fornadas]),
        "por_m3": _media([f.custo_por_m3 for f in fornadas]),
        "fornadas": len(fornadas),
        "mesmo_tipo": mesmo_tipo,
    }


def ultimos_precos():
    """Último preço usado para cada (tipo de queima, forma de cobrança): sugestão no formulário."""
    precos = {}
    for q in QueimaTerceiro.query.filter(QueimaTerceiro.preco_unitario.isnot(None)).order_by(
        QueimaTerceiro.data_entrada.desc(), QueimaTerceiro.id.desc()
    ):
        precos.setdefault(f"{q.tipo_queima}|{q.cobranca}", str(q.preco_unitario))
    return precos


def salvar_queima(queima, form):
    # dono: "cliente:3" ou "aluno:7"
    dono = form.get("dono") or ""
    tipo_dono, _, dono_id = dono.partition(":")
    queima.cliente_id = queima.aluno_id = None
    if tipo_dono == "cliente" and dono_id.isdigit() and db.session.get(Cliente, int(dono_id)):
        queima.cliente_id = int(dono_id)
    elif tipo_dono == "aluno" and dono_id.isdigit() and db.session.get(Aluno, int(dono_id)):
        queima.aluno_id = int(dono_id)
    else:
        raise ValueError("Selecione o cliente ou aluno dono das peças.")

    queima.data_entrada = data(form, "data_entrada")
    if not queima.data_entrada:
        raise ValueError("Informe a data de entrada das peças.")
    queima.tipo_queima = form.get("tipo_queima") if form.get("tipo_queima") in TIPOS_QUEIMA else "Biscoito"
    queima.quantidade_pecas = inteiro(form, "quantidade_pecas", 1)
    if queima.quantidade_pecas < 1:
        raise ValueError("Quantidade de peças inválida.")
    queima.descricao = texto(form, "descricao")

    queima.cobranca = form.get("cobranca") if form.get("cobranca") in dict(FORMAS_COBRANCA) else "kg"
    queima.peso_kg = decimal(form, "peso_kg")
    queima.volume_m3 = decimal(form, "volume_m3")
    queima.preco_unitario = decimal(form, "preco_unitario")
    queima.valor_fixo = decimal(form, "valor_fixo")
    if queima.cobranca == "kg" and not (queima.peso_kg and queima.preco_unitario):
        raise ValueError("Na cobrança por peso, informe o peso (kg) e o preço por kg.")
    if queima.cobranca == "m3" and not (queima.volume_m3 and queima.preco_unitario):
        raise ValueError("Na cobrança por volume, informe o volume (m³) e o preço por m³.")
    if queima.cobranca == "fixo" and not queima.valor_fixo:
        raise ValueError("Informe o valor fixo da queima.")
    for campo in (queima.peso_kg, queima.volume_m3, queima.preco_unitario, queima.valor_fixo):
        if campo is not None and campo < 0:
            raise ValueError("Valores não podem ser negativos.")

    queima.fornada_id = inteiro(form, "fornada_id")
    if queima.fornada_id and not db.session.get(Fornada, queima.fornada_id):
        raise ValueError("Fornada não encontrada.")

    queima.status = form.get("status") if form.get("status") in STATUS_QUEIMA else "Recebida"
    queima.data_entrega = data(form, "data_entrega")
    if queima.status == "Entregue" and not queima.data_entrega:
        raise ValueError("Informe a data de entrega.")
    queima.observacoes = texto(form, "observacoes")
