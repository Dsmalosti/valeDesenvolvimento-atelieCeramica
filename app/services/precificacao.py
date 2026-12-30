"""Números do próprio ateliê que ajudam a preencher a precificação."""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from ..models import Despesa, Fornada

MESES_MEDIA = 3


def _inicio_mes(d, meses_atras):
    total = d.year * 12 + (d.month - 1) - meses_atras
    return date(total // 12, total % 12 + 1, 1)


def custos_fixos_mensais(hoje=None):
    """Média por mês das despesas dos últimos 3 meses fechados, sem as compras de material
    (material entra na peça pelo que ela usa). Devolve (média, início, fim) ou (None, início, fim)."""
    hoje = hoje or date.today()
    inicio = _inicio_mes(hoje, MESES_MEDIA)
    fim = _inicio_mes(hoje, 0)  # até o fim do mês passado
    despesas = Despesa.query.filter(Despesa.vencimento >= inicio, Despesa.vencimento < fim,
                                    Despesa.categoria != "Material").all()
    if not despesas:
        return None, inicio, fim
    total = sum((Decimal(d.valor) for d in despesas), Decimal("0"))
    return (total / MESES_MEDIA).quantize(Decimal("0.01"), ROUND_HALF_UP), inicio, fim


def custo_queima_por_kg():
    """Custo médio de queima por kg nas fornadas concluídas que têm peso e custo informados."""
    fornadas = Fornada.query.filter(Fornada.status == "Concluída", Fornada.peso_total_kg > 0).all()
    peso = sum((Decimal(f.peso_total_kg) for f in fornadas if f.custo_total), Decimal("0"))
    custo = sum((f.custo_total for f in fornadas if f.custo_total), Decimal("0"))
    if not peso:
        return None, 0
    return (custo / peso).quantize(Decimal("0.01"), ROUND_HALF_UP), len(fornadas)
