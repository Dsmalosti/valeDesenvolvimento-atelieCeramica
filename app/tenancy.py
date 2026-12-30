"""Vários ateliês no mesmo sistema (multi-tenant).

Todas as tabelas de dados de um ateliê têm a coluna atelie_id (AtelieMixin). Este módulo garante que:

1. Toda consulta (listas, somas, contagens, busca por id, update/delete em massa) traz SÓ os registros
   do ateliê atual. Sem ateliê definido, não traz nada.
2. Todo registro novo recebe automaticamente o atelie_id do ateliê atual. Sem ateliê, a gravação é recusada.

O ateliê atual fica em flask.g (um por requisição) e é definido em seguranca.py, a partir do usuário logado.
Fora de requisições (comandos flask, testes) use `com_atelie(id)`. Para telas do dono do sistema que precisam
ver todos os ateliês (ex.: contagens na lista de ateliês) use `sem_filtro()`.
"""
from contextlib import contextmanager

from flask import g, has_app_context
from sqlalchemy import event
from sqlalchemy.orm import Session, with_loader_criteria

from .models.base import AtelieMixin


class SemAtelieError(RuntimeError):
    """Tentativa de gravar dados de ateliê sem um ateliê definido."""


def atelie_atual():
    """id do ateliê atual ou None."""
    if not has_app_context():
        return None
    return g.get("atelie_id")


def definir_atelie(atelie_id):
    g.atelie_id = atelie_id


@contextmanager
def com_atelie(atelie_id):
    """Executa um bloco como se estivesse dentro de um ateliê (comandos e testes)."""
    anterior = g.get("atelie_id")
    g.atelie_id = atelie_id
    try:
        yield
    finally:
        g.atelie_id = anterior


@contextmanager
def sem_filtro():
    """Desliga o filtro por ateliê no bloco. Use só em telas do dono do sistema."""
    anterior = g.get("atelie_sem_filtro", False)
    g.atelie_sem_filtro = True
    try:
        yield
    finally:
        g.atelie_sem_filtro = anterior


def _filtro_desligado():
    return not has_app_context() or g.get("atelie_sem_filtro", False)


@event.listens_for(Session, "do_orm_execute")
def _filtrar_por_atelie(estado):
    if _filtro_desligado():
        return
    # recarga de colunas/relacionamentos parte de um objeto que já passou pelo filtro
    if estado.is_column_load or estado.is_relationship_load:
        return
    if estado.is_select or estado.is_update or estado.is_delete:
        atelie_id = g.get("atelie_id")
        estado.statement = estado.statement.options(
            with_loader_criteria(AtelieMixin, lambda cls: cls.atelie_id == atelie_id, include_aliases=True)
        )


@event.listens_for(Session, "before_flush")
def _preencher_atelie(sessao, contexto, instancias):
    if _filtro_desligado():
        return
    atelie_id = g.get("atelie_id")
    for obj in sessao.new:
        if not isinstance(obj, AtelieMixin):
            continue
        if obj.atelie_id is None:
            if atelie_id is None:
                raise SemAtelieError(f"{type(obj).__name__} sem ateliê definido.")
            obj.atelie_id = atelie_id
        elif obj.atelie_id != atelie_id:
            raise SemAtelieError(f"{type(obj).__name__} de outro ateliê ({obj.atelie_id} ≠ {atelie_id}).")
