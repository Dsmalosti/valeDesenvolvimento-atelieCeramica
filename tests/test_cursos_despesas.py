"""Turmas (área Cursos), despesas que mudam conforme a categoria e fornecedor cadastrado ao digitar.

Rodar na pasta do projeto, com o venv ativo:
    python -m unittest discover -s tests -v
"""
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
_PASTA = tempfile.mkdtemp(prefix="cursos-teste-")
os.environ.setdefault("SECRET_KEY", "chave-de-teste-com-tamanho-suficiente")

from config import Config  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Aluno, Atelie, Despesa, Fornecedor, Material, Professor, Turma, Usuario  # noqa: E402
from app.tenancy import com_atelie, sem_filtro  # noqa: E402

SENHA = "senha-de-teste-123"
CSRF = "token-de-teste"


class ConfigTeste(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(_PASTA, "teste.db")
    IA_PROVEDOR = "nenhum"
    WHATSAPP_TOKEN = None


class TesteCursosDespesas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(ConfigTeste)
        with cls.app.app_context():
            db.create_all()
            a = Atelie(nome="Ateliê A", ativo=True)
            b = Atelie(nome="Ateliê B", ativo=True)
            db.session.add_all([a, b])
            db.session.flush()
            cls.atelie_a, cls.atelie_b = a.id, b.id
            ids = {}
            for chave, perfil, atelie in (("admin", "admin", a.id), ("equipe", "equipe", a.id), ("admin_b", "admin", b.id)):
                u = Usuario(nome=chave, email=f"{chave}@t.com", perfil=perfil, atelie_id=atelie, ativo=True)
                u.definir_senha(SENHA)
                db.session.add(u)
                db.session.flush()
                ids[chave] = u.id
            cls.ids = ids
            db.session.commit()
            with com_atelie(a.id):
                prof = Professor(nome="Marina Okada", ativo=True)
                db.session.add_all([prof, Material(nome="Argila branca", tipo="Argila", unidade="kg",
                                                   quantidade=Decimal("0"), estoque_minimo=Decimal("0"),
                                                   custo_unitario=Decimal("0")),
                                    Aluno(nome="Ana", ativo=True), Aluno(nome="Bruno", ativo=True),
                                    Aluno(nome="Carla", ativo=True, turma="Antiga 18h")])
                db.session.commit()
                cls.prof_id = prof.id

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.engine.dispose()
        shutil.rmtree(_PASTA, ignore_errors=True)

    def cliente(self, quem="admin"):
        c = self.app.test_client()
        with c.session_transaction() as s:
            s["_user_id"] = str(self.ids[quem])
            s["_fresh"] = True
            s["_csrf"] = CSRF
        return c

    def post(self, c, url, **dados):
        dados["csrf_token"] = CSRF
        return c.post(url, data=dados)

    def no_a(self):
        ctx = self.app.app_context()
        ctx.push()
        self.addCleanup(ctx.pop)
        atelie = com_atelie(self.atelie_a)
        atelie.__enter__()
        self.addCleanup(atelie.__exit__, None, None, None)

    # ---------- turmas ----------

    def test_turma_criar_incluir_renomear_e_tirar(self):
        c = self.cliente()
        r = self.post(c, "/turmas/nova", nome="Torno terça 19h", curso="Torno", professor_id=self.prof_id,
                      dia_semana="Terça", hora_inicio="19:00", hora_fim="21:00", vagas="2", mensalidade="350",
                      ativa="on")
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:500])
        with self.app.app_context(), com_atelie(self.atelie_a):
            turma = Turma.query.filter_by(nome="Torno terça 19h").one()
            self.assertEqual(turma.quando, "Terça · 19h às 21h")
            tid = turma.id
            ana, bruno = (Aluno.query.filter_by(nome=n).one().id for n in ("Ana", "Bruno"))
        html = c.get(f"/turmas/{tid}").get_data(as_text=True)
        self.assertIn("Incluir alunos sem turma", html)
        self.assertIn("Ana", html)

        self.post(c, f"/turmas/{tid}/incluir", aluno_id=[ana, bruno])
        with self.app.app_context(), com_atelie(self.atelie_a):
            self.assertEqual(len(Turma.query.get(tid).alunos_ativos()), 2)

        # vagas: a turma tem 2, a terceira não entra
        with self.app.app_context(), com_atelie(self.atelie_a):
            outro = Aluno(nome="Davi", ativo=True)
            db.session.add(outro)
            db.session.commit()
            davi = outro.id
        r = self.post(c, f"/turmas/{tid}/incluir", aluno_id=[davi])
        with self.app.app_context(), com_atelie(self.atelie_a):
            self.assertIsNone(db.session.get(Aluno, davi).turma)

        # renomear leva os alunos junto
        self.post(c, f"/turmas/{tid}/editar", nome="Torno terça noite", curso="Torno", dia_semana="Terça",
                  hora_inicio="19:00", hora_fim="21:00", vagas="2", mensalidade="350", ativa="on")
        with self.app.app_context(), com_atelie(self.atelie_a):
            self.assertEqual(db.session.get(Aluno, ana).turma, "Torno terça noite")

        # não exclui turma com alunos; tirar o aluno mantém o cadastro dele
        self.post(c, f"/turmas/{tid}/excluir")
        with self.app.app_context(), com_atelie(self.atelie_a):
            self.assertIsNotNone(db.session.get(Turma, tid))
        self.post(c, f"/turmas/{tid}/retirar/{ana}")
        with self.app.app_context(), com_atelie(self.atelie_a):
            self.assertIsNone(db.session.get(Aluno, ana).turma)
            self.assertTrue(db.session.get(Aluno, ana).ativo)

    def test_turma_horario_invalido_e_nome_repetido(self):
        c = self.cliente()
        self.post(c, "/turmas/nova", nome="Sábado 10h", ativa="on")
        r = self.post(c, "/turmas/nova", nome="sábado 10h", ativa="on")
        self.assertIn("Já existe uma turma", r.get_data(as_text=True))
        r = self.post(c, "/turmas/nova", nome="Domingo", hora_inicio="12:00", hora_fim="10:00", ativa="on")
        self.assertIn("depois do início", r.get_data(as_text=True))

    def test_aluno_novo_pela_turma_e_turma_digitada_vira_turma(self):
        c = self.cliente()
        self.post(c, "/turmas/nova", nome="Modelagem quinta", professor_id=self.prof_id, mensalidade="320",
                  ativa="on")
        html = c.get("/alunos/novo?turma=Modelagem quinta").get_data(as_text=True)
        self.assertRegex(html, r'<option value="Modelagem quinta"[^>]*selected')
        self.assertIn('value="320', html)
        # turma que não existia (ex.: vinda do assistente) é criada
        self.post(c, "/alunos/novo", nome="Eva", turma="Nova turma livre", ativo="on")
        with self.app.app_context(), com_atelie(self.atelie_a):
            self.assertIsNotNone(Turma.query.filter_by(nome="Nova turma livre").first())

    def test_equipe_nao_apaga_mensalidade_da_turma(self):
        self.post(self.cliente(), "/turmas/nova", nome="Esmaltação", mensalidade="300", ativa="on")
        with self.app.app_context(), com_atelie(self.atelie_a):
            tid = Turma.query.filter_by(nome="Esmaltação").one().id
        c = self.cliente("equipe")
        html = c.get(f"/turmas/{tid}/editar").get_data(as_text=True)
        self.assertNotIn('name="mensalidade"', html)
        self.post(c, f"/turmas/{tid}/editar", nome="Esmaltação", ativa="on")
        with self.app.app_context(), com_atelie(self.atelie_a):
            self.assertEqual(db.session.get(Turma, tid).mensalidade, Decimal("300"))

    def test_turma_de_outro_atelie_nao_aparece(self):
        self.post(self.cliente(), "/turmas/nova", nome="Turma só do A", ativa="on")
        html = self.cliente("admin_b").get("/turmas/").get_data(as_text=True)
        self.assertNotIn("Turma só do A", html)
        with self.app.app_context(), sem_filtro():
            tid = Turma.query.filter_by(nome="Turma só do A").one().id
        self.assertEqual(self.cliente("admin_b").get(f"/turmas/{tid}").status_code, 404)

    def test_menu_e_barra_do_celular(self):
        html = self.cliente().get("/turmas/").get_data(as_text=True)
        self.assertIn('data-grupo="Cursos"', html)
        self.assertNotIn('data-grupo="Escola"', html)
        barra = html[html.index('class="barra-inferior"'):html.index("</nav>", html.index('class="barra-inferior"'))]
        rotulos = re.findall(r"<span>([^<]+)</span>", barra)
        self.assertEqual(rotulos, ["Painel", "Cursos", "Vender", "Fornos", "Finanças"])
        barra_equipe = self.cliente("equipe").get("/turmas/").get_data(as_text=True)
        self.assertNotIn("<span>Finanças</span>", barra_equipe)

    # ---------- despesas por categoria ----------

    def test_aluguel_repetido_nos_proximos_meses(self):
        c = self.cliente()
        r = self.post(c, "/despesas/nova", categoria="Aluguel", descricao="", valor="800",
                      vencimento="2027-01-05", fornecedor="Imobiliária Centro", repetir_meses="2",
                      material_id="", quantidade="5")
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:400])
        with self.app.app_context(), com_atelie(self.atelie_a):
            contas = Despesa.query.filter_by(categoria="Aluguel").order_by(Despesa.vencimento).all()
            self.assertEqual([d.descricao for d in contas], ["Aluguel 01/2027", "Aluguel 02/2027", "Aluguel 03/2027"])
            self.assertEqual([d.vencimento for d in contas], [date(2027, 1, 5), date(2027, 2, 5), date(2027, 3, 5)])
            self.assertTrue(all(d.material_id is None and not d.paga for d in contas))
            self.assertIsNotNone(Fornecedor.query.filter_by(nome="Imobiliária Centro").first())

    def test_salario_do_professor(self):
        c = self.cliente()
        self.post(c, "/despesas/nova", categoria="Professores/salários", descricao="", valor="1200",
                  vencimento="2027-01-10", professor_id=self.prof_id)
        with self.app.app_context(), com_atelie(self.atelie_a):
            d = Despesa.query.filter_by(categoria="Professores/salários").one()
            self.assertEqual(d.fornecedor, "Marina Okada")
            self.assertEqual(d.descricao, "Pagamento Marina Okada 01/2027")
            self.assertIsNone(Fornecedor.query.filter_by(nome="Marina Okada").first())

    def test_compra_de_material_cadastra_fornecedor_novo(self):
        c = self.cliente()
        with self.app.app_context(), com_atelie(self.atelie_a):
            mid = Material.query.filter_by(nome="Argila branca").one().id
        self.post(c, "/despesas/nova", categoria="Material", descricao="", valor="100", vencimento="2027-01-02",
                  fornecedor="Barro Bom Ltda", material_id=mid, quantidade="20", dar_entrada="on")
        with self.app.app_context(), com_atelie(self.atelie_a):
            f = Fornecedor.query.filter_by(nome="Barro Bom Ltda").one()
            self.assertEqual(f.categoria, "Matérias-primas")
            self.assertEqual(Material.query.get(mid).quantidade, Decimal("20"))
        # mesmo nome com outra grafia não duplica
        self.post(c, "/despesas/nova", categoria="Material", descricao="Mais argila", valor="50",
                  vencimento="2027-01-03", fornecedor=" barro bom ltda ")
        with self.app.app_context(), com_atelie(self.atelie_a):
            self.assertEqual(Fornecedor.query.filter(db.func.lower(Fornecedor.nome) == "barro bom ltda").count(), 1)

    def test_estoque_cadastra_fornecedor_digitado(self):
        c = self.cliente()
        r = self.post(c, "/estoque/novo", nome="Esmalte azul", tipo="Esmalte", unidade="kg", quantidade="1",
                      fornecedor="Cores da Terra")
        self.assertEqual(r.status_code, 302)
        with self.app.app_context(), com_atelie(self.atelie_a):
            self.assertIsNotNone(Fornecedor.query.filter_by(nome="Cores da Terra").first())

    def test_formulario_despesa_tem_regras_por_categoria(self):
        html = self.cliente().get("/despesas/nova").get_data(as_text=True)
        self.assertIn("data-regras=", html)
        self.assertIn("Locador / imobili", html)
        self.assertIn('name="repetir_meses"', html)
        self.assertIn('data-so="professor"', html)
        self.assertIn('inputmode="decimal"', html)


if __name__ == "__main__":
    unittest.main()
