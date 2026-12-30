from ..extensions import db
from .base import AtelieMixin, TimestampMixin

DIAS_SEMANA = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


class Turma(AtelieMixin, TimestampMixin, db.Model):
    """Uma turma de curso (ex.: "Torno — terça 19h"). Os alunos ficam ligados pelo nome da turma
    (Aluno.turma), igual aos fornecedores nas compras: renomear a turma renomeia nos alunos."""

    __tablename__ = "turmas"
    __table_args__ = (db.UniqueConstraint("atelie_id", "nome", name="uq_turma_atelie_nome"),)

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(60), nullable=False)
    curso = db.Column(db.String(80))            # torno, modelagem, esmaltação...
    professor_id = db.Column(db.Integer, db.ForeignKey("professores.id"))
    dia_semana = db.Column(db.String(20))
    hora_inicio = db.Column(db.Time)
    hora_fim = db.Column(db.Time)
    vagas = db.Column(db.Integer)
    mensalidade = db.Column(db.Numeric(10, 2))  # sugerida para quem se matricula na turma
    observacoes = db.Column(db.Text)
    ativa = db.Column(db.Boolean, default=True, nullable=False)

    professor = db.relationship("Professor")

    @property
    def horario(self):
        if not self.hora_inicio:
            return ""
        texto = self.hora_inicio.strftime("%Hh%M").replace("h00", "h")
        if self.hora_fim:
            texto += " às " + self.hora_fim.strftime("%Hh%M").replace("h00", "h")
        return texto

    @property
    def quando(self):
        return " · ".join(p for p in (self.dia_semana, self.horario) if p)

    def alunos_ativos(self):
        from .pessoas import Aluno

        return Aluno.query.filter_by(turma=self.nome, ativo=True).order_by(Aluno.nome).all()

    def __repr__(self):
        return f"<Turma {self.nome}>"
