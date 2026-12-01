from datetime import date, datetime
from decimal import Decimal

from ..extensions import db
from ..models import Aluno, Mensalidade
from ..models.mensalidade import vencimento_no_mes


def ler_competencia(texto, padrao=None):
    """'2026-11' -> date(2026, 11, 1). Sem texto, usa o mês atual."""
    if texto:
        try:
            return datetime.strptime(texto, "%Y-%m").date()
        except ValueError:
            pass
    return padrao or date.today().replace(day=1)


def gerar_mensalidades(competencia):
    """Cria a mensalidade do mês para cada aluno ativo com valor > 0 que ainda não tem.

    Retorna (quantidade criada, quantidade que já existia).
    """
    alunos = Aluno.query.filter(Aluno.ativo.is_(True), Aluno.mensalidade > 0).all()
    ja_tem = {
        aluno_id
        for (aluno_id,) in db.session.query(Mensalidade.aluno_id).filter(Mensalidade.competencia == competencia)
    }
    criadas = 0
    for aluno in alunos:
        if aluno.id in ja_tem:
            continue
        db.session.add(
            Mensalidade(
                aluno=aluno,
                competencia=competencia,
                valor=aluno.mensalidade,
                vencimento=vencimento_no_mes(competencia, aluno.dia_vencimento),
            )
        )
        criadas += 1
    db.session.commit()
    return criadas, len(ja_tem)


def resumo(mensalidades):
    total = sum((Decimal(m.valor) for m in mensalidades), Decimal("0"))
    recebido = sum((Decimal(m.valor_pago or m.valor) for m in mensalidades if m.paga), Decimal("0"))
    atrasadas = [m for m in mensalidades if m.atrasada]
    return {
        "previsto": total,
        "recebido": recebido,
        "em_aberto": sum((Decimal(m.valor) for m in mensalidades if not m.paga), Decimal("0")),
        "atrasado": sum((Decimal(m.valor) for m in atrasadas), Decimal("0")),
        "qtd_total": len(mensalidades),
        "qtd_pagas": sum(1 for m in mensalidades if m.paga),
        "qtd_atrasadas": len(atrasadas),
    }


def mensalidades_atrasadas(limite=None):
    query = (
        Mensalidade.query.filter(Mensalidade.data_pagamento.is_(None), Mensalidade.vencimento < date.today())
        .order_by(Mensalidade.vencimento)
    )
    return query.limit(limite).all() if limite else query.all()
