from datetime import datetime

from sqlalchemy.orm import declared_attr

from ..extensions import db


class TimestampMixin:
    criado_em = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    atualizado_em = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )


class AtelieMixin:
    """Tabelas com dados de um ateliê. O filtro e o preenchimento automáticos ficam em app/tenancy.py."""

    @declared_attr
    def atelie_id(cls):
        return db.Column(db.Integer, db.ForeignKey("atelies.id"), nullable=False, index=True)
