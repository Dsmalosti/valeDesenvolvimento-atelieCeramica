"""Queima de peças de terceiros (clientes ou alunos), cobrada por kg, por m³ ou valor fixo."""
from decimal import Decimal

from ..extensions import db
from .base import AtelieMixin, TimestampMixin

FORMAS_COBRANCA = [("kg", "Por peso (kg)"), ("m3", "Por volume (m³)"), ("fixo", "Valor fixo")]
STATUS_QUEIMA = ["Recebida", "Queimada", "Entregue", "Cancelada"]


class QueimaTerceiro(AtelieMixin, TimestampMixin, db.Model):
    __tablename__ = "queimas_terceiros"

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"))
    aluno_id = db.Column(db.Integer, db.ForeignKey("alunos.id"))
    fornada_id = db.Column(db.Integer, db.ForeignKey("fornadas.id"))

    data_entrada = db.Column(db.Date, nullable=False)
    tipo_queima = db.Column(db.String(30), nullable=False, default="Biscoito")
    quantidade_pecas = db.Column(db.Integer, nullable=False, default=1)
    descricao = db.Column(db.String(200))

    cobranca = db.Column(db.String(10), nullable=False, default="kg")
    peso_kg = db.Column(db.Numeric(10, 3))
    volume_m3 = db.Column(db.Numeric(8, 4))
    preco_unitario = db.Column(db.Numeric(10, 2))  # R$/kg ou R$/m³
    valor_fixo = db.Column(db.Numeric(10, 2))

    status = db.Column(db.String(20), nullable=False, default="Recebida")
    data_entrega = db.Column(db.Date)
    data_pagamento = db.Column(db.Date)
    forma_pagamento = db.Column(db.String(30))
    observacoes = db.Column(db.Text)

    cliente = db.relationship("Cliente")
    aluno = db.relationship("Aluno")
    fornada = db.relationship("Fornada", back_populates="queimas_terceiros")

    @property
    def dono(self):
        """Nome de quem trouxe as peças."""
        if self.cliente:
            return self.cliente.nome
        if self.aluno:
            return self.aluno.nome
        return "-"

    @property
    def dono_tipo(self):
        return "Aluno" if self.aluno_id else "Cliente"

    @property
    def valor(self):
        if self.status == "Cancelada":
            return Decimal("0")
        if self.cobranca == "fixo":
            return Decimal(self.valor_fixo or 0)
        base = self.peso_kg if self.cobranca == "kg" else self.volume_m3
        return Decimal(base or 0) * Decimal(self.preco_unitario or 0)

    @property
    def medida(self):
        if self.cobranca == "kg" and self.peso_kg:
            return f"{self.peso_kg:.3f} kg".replace(".", ",")
        if self.cobranca == "m3" and self.volume_m3:
            return f"{self.volume_m3:.4f} m³".replace(".", ",")
        return "valor fixo" if self.cobranca == "fixo" else "-"

    @property
    def pago(self):
        return self.data_pagamento is not None

    @property
    def custo_estimado(self):
        """Quanto esta queima custou ao ateliê, pelo custo real da fornada em que entrou."""
        f = self.fornada
        if not f:
            return None
        if self.peso_kg and f.custo_por_kg is not None:
            return Decimal(self.peso_kg) * f.custo_por_kg
        if self.volume_m3 and f.custo_por_m3 is not None:
            return Decimal(self.volume_m3) * f.custo_por_m3
        return None
