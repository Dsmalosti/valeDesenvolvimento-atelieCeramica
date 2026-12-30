"""Catálogo de ferramentas do assistente. Importar este pacote registra todas."""
from . import escola, estoque, financeiro, vendas  # noqa: F401  (registram as ferramentas)
from .base import REGISTRO, Ferramenta

AREAS = ["Escola", "Vendas", "Estoque", "Financeiro"]


def disponiveis(usuario):
    """Ferramentas que este usuário pode usar, na ordem do catálogo."""
    return [f for f in REGISTRO.values() if f.pode_usar(usuario)]


def por_area():
    return [(area, [f for f in REGISTRO.values() if f.area == area]) for area in AREAS]


__all__ = ["REGISTRO", "Ferramenta", "AREAS", "disponiveis", "por_area"]
