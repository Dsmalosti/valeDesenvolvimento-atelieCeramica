from datetime import date
from decimal import Decimal

from ..extensions import db
from .base import AtelieMixin, TimestampMixin

CATEGORIAS_DESPESA = [
    "Material",
    "Aluguel",
    "Energia",
    "Água",
    "Internet/telefone",
    "Professores/salários",
    "Impostos/taxas",
    "Manutenção",
    "Marketing",
    "Embalagens/frete",
    "Outros",
]


# O formulário muda conforme a categoria (rótulo do favorecido, campos que aparecem e exemplo de descrição).
#   favorecido: rótulo do campo "Fornecedor" (None = esconde)  material: mostra "Compra de material"
#   professor: escolhe o professor  repetir: oferece lançar também nos próximos meses  data: rótulo da data
FORMULARIO_POR_CATEGORIA = {
    "Material": {"favorecido": "Fornecedor", "material": True, "data": "Data da compra",
                 "exemplo": "Ex.: Argila branca 20 kg (vazio = nome do material)"},
    "Aluguel": {"favorecido": "Locador / imobiliária", "repetir": True, "data": "Vencimento",
                "exemplo": "Ex.: Aluguel janeiro (vazio = Aluguel mm/aaaa)"},
    "Energia": {"favorecido": "Distribuidora de energia", "repetir": True, "data": "Vencimento",
                "exemplo": "Ex.: Conta de luz janeiro"},
    "Água": {"favorecido": "Companhia de água", "repetir": True, "data": "Vencimento",
             "exemplo": "Ex.: Conta de água janeiro"},
    "Internet/telefone": {"favorecido": "Operadora", "repetir": True, "data": "Vencimento",
                          "exemplo": "Ex.: Internet fibra"},
    "Professores/salários": {"favorecido": None, "professor": True, "repetir": True, "data": "Data do pagamento",
                             "exemplo": "Vazio = Pagamento + nome do professor + mês"},
    "Impostos/taxas": {"favorecido": "Órgão (Prefeitura, Receita, DAS...)", "repetir": True, "data": "Vencimento",
                       "exemplo": "Ex.: DAS MEI, IPTU parcela 3"},
    "Manutenção": {"favorecido": "Prestador do serviço", "data": "Data do serviço",
                   "exemplo": "Ex.: Troca de resistência do forno"},
    "Marketing": {"favorecido": "Empresa / plataforma", "data": "Data",
                  "exemplo": "Ex.: Impulsionamento Instagram"},
    "Embalagens/frete": {"favorecido": "Fornecedor / transportadora", "material": True, "data": "Data da compra",
                         "exemplo": "Ex.: Caixas e plástico bolha, frete da argila"},
    "Outros": {"favorecido": "Fornecedor / favorecido", "data": "Vencimento / data da compra",
               "exemplo": "Ex.: Café e limpeza"},
}


class Despesa(AtelieMixin, TimestampMixin, db.Model):
    """Conta do ateliê. Sem data de pagamento = conta a pagar."""

    __tablename__ = "despesas"

    id = db.Column(db.Integer, primary_key=True)
    descricao = db.Column(db.String(150), nullable=False)
    categoria = db.Column(db.String(40), nullable=False, default="Outros", index=True)
    valor = db.Column(db.Numeric(10, 2), nullable=False)
    vencimento = db.Column(db.Date, nullable=False, index=True)
    data_pagamento = db.Column(db.Date, index=True)
    forma_pagamento = db.Column(db.String(30))
    fornecedor = db.Column(db.String(120))
    observacoes = db.Column(db.Text)

    # compra de material: a quantidade entra no estoque
    material_id = db.Column(db.Integer, db.ForeignKey("materiais.id"))
    quantidade = db.Column(db.Numeric(12, 3))
    entrou_estoque = db.Column(db.Boolean, nullable=False, default=False)

    material = db.relationship("Material")

    @property
    def paga(self):
        return self.data_pagamento is not None

    @property
    def atrasada(self):
        return not self.paga and self.vencimento < date.today()

    @property
    def status(self):
        if self.paga:
            return "Paga"
        return "Atrasada" if self.atrasada else "A pagar"

    @property
    def custo_unitario(self):
        if not self.quantidade:
            return None
        return Decimal(self.valor) / Decimal(self.quantidade)
