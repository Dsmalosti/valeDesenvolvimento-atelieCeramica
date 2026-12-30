"""Testes de vários ateliês no mesmo sistema (e de todas as telas).

Rodar na pasta do projeto, com o venv ativo:
    python -m unittest discover -s tests -v

Cria um banco temporário (não mexe no atelie.db) com:
    - o dono do sistema
    - Ateliê A e Ateliê B, cada um com dados de exemplo e "marcadores" (Marcador-A-..., Marcador-B-...)
e confere que um ateliê nunca vê, abre, altera ou apaga dados do outro.
"""
import json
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
_PASTA = tempfile.mkdtemp(prefix="creare-teste-")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(_PASTA, "teste.db")
os.environ.setdefault("SECRET_KEY", "chave-de-teste-com-tamanho-suficiente")

from config import Config  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import (  # noqa: E402
    Aluno, Atelie, Cliente, Consumo, Despesa, Esmalte, Fornada, Fornecedor, Forno, ItemOrcamento, ItemPrecificacao,
    Material, MensagemAssistente, Mensalidade, Orcamento, Precificacao, Produto, Professor, QueimaTerceiro, Turma,
    Usuario, Venda,
)
from app.tenancy import SemAtelieError, com_atelie, sem_filtro  # noqa: E402

SENHA = "senha-de-teste-123"
CSRF = "token-de-teste"

# blueprint -> modelo usado nas rotas /<int:id>
MODELO_DO_MODULO = {
    "alunos": Aluno, "clientes": Cliente, "consumos": Consumo, "despesas": Despesa, "esmaltes": Esmalte,
    "estoque": Material, "fornadas": Fornada, "fornos": Forno, "mensalidades": Mensalidade, "produtos": Produto,
    "professores": Professor, "queimas": QueimaTerceiro, "vendas": Venda,
    "fornecedores": Fornecedor, "orcamentos": Orcamento, "precificacao": Precificacao, "turmas": Turma,
}


class ConfigTeste(Config):
    TESTING = True
    # banco temporário sempre (outro arquivo de teste pode ter importado o config antes deste)
    SQLALCHEMY_DATABASE_URI = os.environ["DATABASE_URL"]
    IA_PROVEDOR = "nenhum"      # nunca chama IA de verdade nos testes
    ANTHROPIC_API_KEY = None
    WHATSAPP_TOKEN = None


def _marcadores(letra):
    hoje = date.today()
    db.session.add_all([
        Cliente(nome=f"Marcador-{letra}-cliente", ativo=True),
        Aluno(nome=f"Marcador-{letra}-aluno", ativo=True, mensalidade=Decimal("100")),
        Produto(nome=f"Marcador-{letra}-produto", preco=Decimal("10"), quantidade=5, ativo=True),
        Material(nome=f"Marcador-{letra}-material", tipo="Argila", unidade="kg", quantidade=Decimal("3"),
                 estoque_minimo=Decimal("10"), custo_unitario=Decimal("1")),
        Professor(nome=f"Marcador-{letra}-professor", ativo=True),
        Forno(nome=f"Marcador-{letra}-forno", ativo=True),
        Esmalte(nome=f"Marcador-{letra}-esmalte"),
        Despesa(descricao=f"Marcador-{letra}-despesa", categoria="Outros", valor=Decimal("1"), vencimento=hoje),
        Fornecedor(nome=f"Marcador-{letra}-fornecedor", ativo=True),
        Turma(nome=f"Marcador-{letra}-turma", ativa=True),
    ])
    produto = Produto.query.filter_by(nome=f"Marcador-{letra}-produto").one()
    material = Material.query.filter_by(nome=f"Marcador-{letra}-material").one()
    orc = Orcamento(nome_cliente=f"Marcador-{letra}-orcamento", data=hoje, status="Aberto")
    orc.itens = [ItemOrcamento(produto=produto, descricao=f"Marcador-{letra}-item", quantidade=1,
                               preco_unitario=Decimal("10"))]
    prec = Precificacao(nome=f"Marcador-{letra}-precificacao", produto=produto, margem_pct=Decimal("30"))
    prec.itens = [ItemPrecificacao(material=material, descricao=material.nome, unidade="kg",
                                   quantidade=Decimal("1"), custo_unitario=Decimal("1"))]
    db.session.add_all([orc, prec])
    db.session.commit()


class TesteMultiAtelie(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(ConfigTeste)
        # importante: nada de app_context aberto durante as requisições de teste
        # (senão todas compartilham o mesmo flask.g e o mesmo usuário logado)
        with cls.app.app_context():
            cls._semear()

    @classmethod
    def _semear(cls):
        db.create_all()

        from app.dados_exemplo import popular

        dono = Usuario(nome="Dono", email="dono@teste.com", perfil="superadmin", ativo=True)
        dono.definir_senha(SENHA)
        cls.a = Atelie(nome="Ateliê A", ativo=True)
        cls.b = Atelie(nome="Ateliê B", ativo=True)
        db.session.add_all([dono, cls.a, cls.b])
        db.session.flush()
        usuarios = {
            "admin_a": Usuario(nome="Admin A", email="admin.a@teste.com", perfil="admin", atelie_id=cls.a.id),
            "equipe_a": Usuario(nome="Equipe A", email="equipe.a@teste.com", perfil="equipe", atelie_id=cls.a.id,
                                whatsapp="5511911110001"),
            "admin_b": Usuario(nome="Admin B", email="admin.b@teste.com", perfil="admin", atelie_id=cls.b.id,
                               whatsapp="5511922220002"),
        }
        for u in usuarios.values():
            u.ativo = True
            u.definir_senha(SENHA)
        db.session.add_all(usuarios.values())
        db.session.commit()
        cls.ids = {"dono": dono.id, **{k: u.id for k, u in usuarios.items()}}
        cls.atelie_a, cls.atelie_b = cls.a.id, cls.b.id

        for atelie_id, letra in ((cls.atelie_a, "A"), (cls.atelie_b, "B")):
            with com_atelie(atelie_id):
                cls.resultado_popular = popular()
                _marcadores(letra)

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.engine.dispose()
        shutil.rmtree(_PASTA, ignore_errors=True)

    def banco(self):
        """Contexto para consultar o banco dentro do teste (fora das requisições)."""
        return self.app.app_context()

    # ---------- ajudantes ----------

    def cliente(self, quem, atelie_id=None):
        c = self.app.test_client()
        with c.session_transaction() as s:
            s["_user_id"] = str(self.ids[quem])
            s["_fresh"] = True
            s["_csrf"] = CSRF
            if atelie_id:
                s["atelie_id"] = atelie_id
        return c

    def post(self, c, url, **dados):
        dados["csrf_token"] = CSRF
        return c.post(url, data=dados)

    def primeiro(self, modelo, atelie_id):
        with self.banco(), com_atelie(atelie_id):
            obj = modelo.query.order_by(modelo.id).first()
            self.assertIsNotNone(obj, f"sem {modelo.__name__} no ateliê {atelie_id}")
            return obj.id

    def rotas_get_sem_parametro(self, prefixos_excluidos=()):
        for regra in self.app.url_map.iter_rules():
            if "GET" in regra.methods and not regra.arguments and regra.endpoint != "static":
                if not regra.rule.startswith(prefixos_excluidos):
                    yield regra.rule

    # ---------- telas ----------

    def test_01_todas_as_telas_abrem_sem_erro(self):
        """Cada perfil abre todas as telas (listas, formulários e páginas com id) sem erro 500."""
        perfis = [("admin_a", None), ("equipe_a", None), ("admin_b", None), ("dono", self.atelie_a), ("dono", None)]
        for quem, atelie in perfis:
            c = self.cliente(quem, atelie)
            atelie_dados = atelie or (self.atelie_b if quem == "admin_b" else self.atelie_a)
            vistos = 0
            for regra in self.app.url_map.iter_rules():
                if "GET" not in regra.methods or regra.endpoint == "static":
                    continue
                url = regra.rule
                if regra.arguments:
                    if regra.arguments != {"id"}:
                        continue
                    if regra.endpoint.startswith("atelies."):
                        url = url.replace("<int:id>", str(self.atelie_a))
                    else:
                        modelo = MODELO_DO_MODULO.get(regra.endpoint.split(".")[0])
                        if modelo is None:
                            continue
                        url = url.replace("<int:id>", str(self.primeiro(modelo, atelie_dados)))
                with self.subTest(usuario=quem, atelie=atelie, url=url):
                    r = c.get(url)
                    self.assertLess(r.status_code, 500, f"{url} deu erro {r.status_code}")
                vistos += 1
            self.assertGreater(vistos, 40)

    def test_02_dados_de_exemplo_criados_nos_dois(self):
        with self.banco(), com_atelie(self.atelie_a):
            alunos_a = Aluno.query.count()
        with self.banco(), com_atelie(self.atelie_b):
            alunos_b = Aluno.query.count()
        with self.banco(), sem_filtro():
            total = Aluno.query.count()
        self.assertGreater(alunos_a, 5)
        self.assertEqual(alunos_a, alunos_b)
        self.assertEqual(total, alunos_a + alunos_b)

    # ---------- isolamento ----------

    def test_03_um_atelie_nao_ve_dados_do_outro(self):
        for quem, proprio, outro in (("admin_a", "A", "B"), ("equipe_a", "A", "B"), ("admin_b", "B", "A")):
            c = self.cliente(quem)
            for url in self.rotas_get_sem_parametro(("/atelies",)):
                with self.subTest(usuario=quem, url=url):
                    html = c.get(url, follow_redirects=True).get_data(as_text=True)
                    self.assertNotIn(f"Marcador-{outro}-", html)
            # as listas principais mostram os marcadores do próprio ateliê
            for url in ("/clientes/", "/alunos/", "/produtos/", "/estoque/", "/professores/", "/fornecedores/",
                        "/orcamentos/", "/precificacao/"):
                html = c.get(url).get_data(as_text=True)
                self.assertIn(f"Marcador-{proprio}-", html, f"{url} não mostrou os dados de {quem}")

    def test_04_busca_nao_atravessa_atelies(self):
        c = self.cliente("admin_b")
        for url in ("/clientes/?q=Marcador", "/alunos/?q=Marcador", "/produtos/?q=Marcador",
                    "/fornecedores/?q=Marcador", "/orcamentos/?q=Marcador", "/precificacao/?q=Marcador"):
            html = c.get(url).get_data(as_text=True)
            self.assertIn("Marcador-B-", html)
            self.assertNotIn("Marcador-A-", html)

    def test_05_abrir_ou_mexer_em_id_de_outro_atelie_da_404(self):
        """Admin B tenta abrir, editar, excluir, pagar... registros do ateliê A pelo id: tudo 404 e nada muda."""
        c = self.cliente("admin_b")
        with self.banco(), sem_filtro():
            antes = {m.__name__: m.query.filter_by(atelie_id=self.atelie_a).count() for m in MODELO_DO_MODULO.values()}
        testadas = 0
        for regra in self.app.url_map.iter_rules():
            modulo = regra.endpoint.split(".")[0]
            if regra.arguments not in ({"id"}, {"aluno_id"}) or modulo == "atelies":
                continue
            modelo = Aluno if regra.arguments == {"aluno_id"} else MODELO_DO_MODULO.get(modulo)
            if modelo is None:
                continue
            id_de_a = self.primeiro(modelo, self.atelie_a)
            url = re.sub(r"<int:\w+>", str(id_de_a), regra.rule)
            for metodo in ("GET", "POST"):
                if metodo not in regra.methods:
                    continue
                with self.subTest(url=url, metodo=metodo):
                    r = c.get(url) if metodo == "GET" else self.post(c, url, nome="invasor", valor="1", quantidade="1")
                    self.assertEqual(r.status_code, 404, f"{metodo} {url} deveria dar 404 e deu {r.status_code}")
                    testadas += 1
        self.assertGreater(testadas, 30)
        with self.banco(), sem_filtro():
            depois = {m.__name__: m.query.filter_by(atelie_id=self.atelie_a).count() for m in MODELO_DO_MODULO.values()}
            self.assertEqual(antes, depois, "algum registro do ateliê A foi apagado pelo ateliê B")
            self.assertEqual(Cliente.query.filter_by(nome="invasor").count(), 0)

    def test_06_cadastro_novo_vai_para_o_atelie_de_quem_cadastrou(self):
        c = self.cliente("admin_b")
        r = self.post(c, "/clientes/novo", nome="Cliente-novo-de-B", ativo="on")
        self.assertEqual(r.status_code, 302)
        r = self.post(c, "/professores/novo", nome="Professor-novo-de-B", ativo="on")
        self.assertEqual(r.status_code, 302)
        with self.banco(), sem_filtro():
            self.assertEqual(Cliente.query.filter_by(nome="Cliente-novo-de-B").one().atelie_id, self.atelie_b)
            self.assertEqual(Professor.query.filter_by(nome="Professor-novo-de-B").one().atelie_id, self.atelie_b)
        html = self.cliente("admin_a").get("/clientes/").get_data(as_text=True)
        self.assertNotIn("Cliente-novo-de-B", html)

    def test_07_gravar_sem_atelie_e_recusado(self):
        with self.banco(), com_atelie(None):
            db.session.add(Cliente(nome="sem ateliê", ativo=True))
            with self.assertRaises(SemAtelieError):
                db.session.flush()
            db.session.rollback()
        with self.banco(), com_atelie(self.atelie_a):
            db.session.add(Cliente(nome="ateliê trocado", ativo=True, atelie_id=self.atelie_b))
            with self.assertRaises(SemAtelieError):
                db.session.flush()
            db.session.rollback()

    def test_08_somas_do_financeiro_sao_por_atelie(self):
        from app.services.financeiro import resumo_mes

        with self.banco(), com_atelie(self.atelie_a):
            ra = resumo_mes()
        with self.banco(), com_atelie(self.atelie_b):
            rb = resumo_mes()
        with self.banco(), com_atelie(self.atelie_a):
            db.session.add(Despesa(descricao="Só do A", categoria="Outros", valor=Decimal("1000"),
                                   vencimento=date.today(), data_pagamento=date.today()))
            db.session.commit()
            ra2 = resumo_mes()
        with self.banco(), com_atelie(self.atelie_b):
            rb2 = resumo_mes()
        self.assertEqual(ra2["despesas"], ra["despesas"] + Decimal("1000"))
        self.assertEqual(rb2["despesas"], rb["despesas"])

    # ---------- usuários ----------

    def test_09_usuarios_sao_por_atelie(self):
        c = self.cliente("admin_a")
        html = c.get("/usuarios/").get_data(as_text=True)
        self.assertIn("Equipe A", html)
        self.assertNotIn("Admin B", html)
        self.assertNotIn("Dono", html)
        self.assertEqual(c.get(f"/usuarios/{self.ids['admin_b']}/editar").status_code, 404)
        self.assertEqual(self.post(c, f"/usuarios/{self.ids['admin_b']}/excluir").status_code, 404)
        r = self.post(c, "/usuarios/novo", nome="Nova A", email="nova.a@teste.com", perfil="equipe", ativo="on",
                      senha=SENHA, confirmacao=SENHA)
        self.assertEqual(r.status_code, 302)
        with self.banco():
            self.assertEqual(Usuario.query.filter_by(email="nova.a@teste.com").one().atelie_id, self.atelie_a)
        # não dá para criar alguém como dono do sistema
        self.post(c, "/usuarios/novo", nome="X", email="x@teste.com", perfil="superadmin", ativo="on",
                  senha=SENHA, confirmacao=SENHA)
        with self.banco():
            self.assertIsNone(Usuario.query.filter_by(email="x@teste.com").first())

    def test_10_equipe_nao_entra_em_areas_de_admin(self):
        c = self.cliente("equipe_a")
        for url in ("/usuarios/", "/financeiro/", "/despesas/", "/atelies/"):
            r = c.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertNotIn("/login", r.headers["Location"])

    # ---------- dono do sistema ----------

    def test_11_dono_sem_atelie_vai_para_a_lista_de_atelies(self):
        c = self.cliente("dono")
        r = c.get("/alunos/")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/atelies/"))
        html = c.get("/atelies/").get_data(as_text=True)
        self.assertIn("Ateliê A", html)
        self.assertIn("Ateliê B", html)

    def test_12_dono_entra_num_atelie_e_ve_so_ele(self):
        c = self.cliente("dono")
        r = self.post(c, f"/atelies/{self.atelie_b}/acessar")
        self.assertEqual(r.status_code, 302)
        html = c.get("/clientes/").get_data(as_text=True)
        self.assertIn("Marcador-B-", html)
        self.assertNotIn("Marcador-A-", html)
        self.post(c, f"/atelies/{self.atelie_a}/acessar")
        html = c.get("/clientes/").get_data(as_text=True)
        self.assertIn("Marcador-A-", html)
        self.assertNotIn("Marcador-B-", html)
        self.post(c, "/atelies/sair")
        self.assertEqual(c.get("/clientes/").status_code, 302)

    def test_13_dono_cria_atelie_e_o_admin_novo_entra_vazio(self):
        c = self.cliente("dono")
        r = self.post(c, "/atelies/novo", nome="Ateliê C", responsavel="Carla", admin_nome="Admin C",
                      admin_email="admin.c@teste.com", admin_senha=SENHA, admin_confirmacao=SENHA)
        self.assertEqual(r.status_code, 302)
        with self.banco():
            atelie_c = Atelie.query.filter_by(nome="Ateliê C").one()
            admin_c = Usuario.query.filter_by(email="admin.c@teste.com").one()
            self.assertEqual(admin_c.atelie_id, atelie_c.id)
            self.assertEqual(admin_c.perfil, "admin")
        # login de verdade pela tela
        novo = self.app.test_client()
        with novo.session_transaction() as s:
            s["_csrf"] = CSRF
        r = self.post(novo, "/login", email="admin.c@teste.com", senha=SENHA)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/"))
        self.assertEqual(novo.get("/").status_code, 200)
        for url in ("/clientes/", "/alunos/", "/vendas/", "/estoque/"):
            html = novo.get(url).get_data(as_text=True)
            self.assertNotIn("Marcador-", html, url)
        # e-mail repetido é recusado
        self.post(c, "/atelies/novo", nome="Ateliê D", admin_nome="X", admin_email="admin.a@teste.com",
                  admin_senha=SENHA, admin_confirmacao=SENHA)
        with self.banco():
            self.assertIsNone(Atelie.query.filter_by(nome="Ateliê D").first())

    def test_14_so_o_dono_ve_a_tela_de_atelies(self):
        for quem in ("admin_a", "admin_b"):
            r = self.cliente(quem).get("/atelies/")
            self.assertEqual(r.status_code, 302, quem)

    def test_15_atelie_desativado_bloqueia_acesso(self):
        def ativar(valor):
            with self.banco():
                db.session.get(Atelie, self.atelie_b).ativo = valor
                db.session.commit()

        ativar(False)
        try:
            r = self.cliente("admin_b").get("/")
            self.assertEqual(r.status_code, 302)
            self.assertIn("/login", r.headers["Location"])
            novo = self.app.test_client()
            with novo.session_transaction() as s:
                s["_csrf"] = CSRF
            html = self.post(novo, "/login", email="admin.b@teste.com", senha=SENHA).get_data(as_text=True)
            self.assertIn("desativado", html)
        finally:
            ativar(True)
        self.assertEqual(self.cliente("admin_b").get("/").status_code, 200)

    # ---------- assistente e WhatsApp ----------

    def test_16_assistente_so_ve_o_proprio_atelie(self):
        from app.assistente.conversa import responder

        with self.app.test_request_context(), com_atelie(self.atelie_b):
            usuario_b = db.session.get(Usuario, self.ids["admin_b"])
            texto = responder(usuario_b, "quanto tem de marcador?")[0]
            repor = responder(usuario_b, "o que está acabando?")[0]
        self.assertIn("Marcador-B-material", texto)
        self.assertNotIn("Marcador-A", texto + repor)
        with self.banco(), sem_filtro():
            ultima = MensagemAssistente.query.order_by(MensagemAssistente.id.desc()).first()
        self.assertEqual(ultima.atelie_id, self.atelie_b)

    def test_17_assistente_grava_no_atelie_certo(self):
        from app.assistente.conversa import responder

        with self.app.test_request_context(), com_atelie(self.atelie_a):
            usuario_a = db.session.get(Usuario, self.ids["admin_a"])
            resumo = responder(usuario_a, "chegaram 7 kg de marcador-a-material")[0]
            self.assertIn("Marcador-A-material", resumo)
            pronto = responder(usuario_a, "sim")[0]
        self.assertIn("Pronto", pronto)
        with self.banco(), sem_filtro():
            mat_a = Material.query.filter_by(nome="Marcador-A-material").one()
            mat_b = Material.query.filter_by(nome="Marcador-B-material").one()
        self.assertEqual(mat_a.quantidade, Decimal("10"))
        self.assertEqual(mat_b.quantidade, Decimal("3"))

    def test_18_whatsapp_usa_o_atelie_do_numero(self):
        import hashlib
        import hmac

        from app.assistente import whatsapp

        enviados = []
        original = whatsapp.enviar_texto
        whatsapp.enviar_texto = lambda para, texto, *a, **k: enviados.append((para, texto)) or True
        self.app.config.update(WHATSAPP_TOKEN="t", WHATSAPP_APP_SECRET="segredo", WHATSAPP_PHONE_NUMBER_ID="1")
        try:
            def mandar(numero, texto, msg_id):
                corpo = json.dumps({"entry": [{"changes": [{"value": {"messages": [
                    {"id": msg_id, "from": numero, "type": "text", "text": {"body": texto}}]}}]}]}).encode()
                assinatura = "sha256=" + hmac.new(b"segredo", corpo, hashlib.sha256).hexdigest()
                return self.app.test_client().post("/whatsapp/webhook", data=corpo,
                                                   headers={"X-Hub-Signature-256": assinatura,
                                                            "Content-Type": "application/json"})

            self.assertEqual(mandar("5511922220002", "quanto tem de marcador?", "wamid.B1").status_code, 200)
            self.assertIn("Marcador-B-material", enviados[-1][1])
            self.assertNotIn("Marcador-A", enviados[-1][1])
            # número sem o 9 (como o WhatsApp às vezes manda) também é reconhecido
            self.assertEqual(mandar("551111110001", "quanto tem de marcador?", "wamid.A1").status_code, 200)
            self.assertIn("Marcador-A-material", enviados[-1][1])
            # a mesma mensagem reenviada pela Meta não é processada de novo
            total = len(enviados)
            mandar("5511922220002", "quanto tem de marcador?", "wamid.B1")
            self.assertEqual(len(enviados), total)
            with self.banco(), sem_filtro():
                msg = MensagemAssistente.query.filter_by(externo_id="wamid.B1").one()
            self.assertEqual(msg.atelie_id, self.atelie_b)
            # assinatura errada é recusada
            r = self.app.test_client().post("/whatsapp/webhook", data=b"{}",
                                            headers={"X-Hub-Signature-256": "sha256=errada"})
            self.assertEqual(r.status_code, 403)
        finally:
            whatsapp.enviar_texto = original
            self.app.config.update(WHATSAPP_TOKEN=None)


    # ---------- formulários e ações ----------

    def _preencher_formulario(self, html, modulo):
        """Lê os campos do formulário da página e devolve valores válidos para cada um."""
        dados = {}
        corpo = html.split('<main', 1)[-1]
        for m in re.finditer(r"<input([^>]*)>", corpo):
            attrs = m.group(1)
            nome = re.search(r'name="([^"]+)"', attrs)
            if not nome or nome.group(1) in ("csrf_token", "q"):
                continue
            nome = nome.group(1)
            tipo = (re.search(r'type="([^"]+)"', attrs) or [None, "text"])[1]
            valor = re.search(r'value="([^"]*)"', attrs)
            if tipo == "hidden":
                dados[nome] = valor.group(1) if valor else ""
            elif tipo == "checkbox":
                dados[nome] = "on"
            elif tipo == "number":
                dados[nome] = "2"
            elif tipo == "date":
                dados[nome] = date.today().isoformat()
            elif tipo == "month":
                dados[nome] = date.today().strftime("%Y-%m")
            elif tipo == "email":
                dados[nome] = f"form.{modulo}.{nome}@teste.com"
            elif tipo == "password":
                dados[nome] = SENHA
            elif tipo == "tel":
                dados[nome] = ""
            elif valor and valor.group(1):
                dados[nome] = valor.group(1)
            else:
                dados[nome] = f"Form-{modulo}-{nome}"
        for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', corpo, re.S):
            opcoes = [v for v in re.findall(r'<option value="([^"]*)"', m.group(2)) if v]
            if opcoes:
                dados[m.group(1)] = opcoes[0]
        for m in re.finditer(r'<textarea[^>]*name="([^"]+)"', corpo):
            dados[m.group(1)] = "texto de teste"
        return dados

    def test_20_todos_os_formularios_salvam_no_atelie_certo(self):
        """Preenche e envia cada formulário de cadastro e de edição (como admin B), sem erro 500."""
        c = self.cliente("admin_b")
        with self.banco(), sem_filtro():
            antes_a = {m.__name__: m.query.filter_by(atelie_id=self.atelie_a).count() for m in MODELO_DO_MODULO.values()}
        enviados = 0
        for regra in self.app.url_map.iter_rules():
            modulo = regra.endpoint.split(".")[0]
            if "POST" not in regra.methods or "GET" not in regra.methods or modulo in ("auth", "atelies", "usuarios"):
                continue
            if regra.arguments == {"id"}:
                modelo = MODELO_DO_MODULO.get(modulo)
                if modelo is None:
                    continue
                url = regra.rule.replace("<int:id>", str(self.primeiro(modelo, self.atelie_b)))
            elif not regra.arguments:
                url = regra.rule
            else:
                continue
            pagina = c.get(url)
            if pagina.status_code != 200:
                continue
            dados = self._preencher_formulario(pagina.get_data(as_text=True), modulo)
            with self.subTest(url=url):
                r = self.post(c, url, **dados)
                self.assertLess(r.status_code, 500, f"POST {url} deu {r.status_code}")
                enviados += 1
        self.assertGreater(enviados, 15)
        with self.banco(), sem_filtro():
            depois_a = {m.__name__: m.query.filter_by(atelie_id=self.atelie_a).count() for m in MODELO_DO_MODULO.values()}
            self.assertEqual(antes_a, depois_a, "formulários do ateliê B mexeram no ateliê A")
            for modelo in MODELO_DO_MODULO.values():
                errados = [o.id for o in modelo.query.filter(modelo.atelie_id.is_(None)).all()]
                self.assertEqual(errados, [], f"{modelo.__name__} sem ateliê")

    def test_21_acoes_do_proprio_atelie_funcionam(self):
        """Pagar, receber, entregar, estornar, repetir, movimentar e excluir nos registros do próprio ateliê."""
        c = self.cliente("admin_b")
        feitas = 0
        regras = sorted(self.app.url_map.iter_rules(), key=lambda r: r.rule.endswith("/excluir"))  # excluir por último
        for regra in regras:
            modulo = regra.endpoint.split(".")[0]
            if regra.methods & {"GET"} or "POST" not in regra.methods or modulo in ("atelies", "usuarios", "auth"):
                continue
            if regra.arguments not in ({"id"}, {"aluno_id"}):
                continue
            modelo = Aluno if regra.arguments == {"aluno_id"} else MODELO_DO_MODULO.get(modulo)
            if modelo is None:
                continue
            with self.banco(), com_atelie(self.atelie_b):
                obj = modelo.query.order_by(modelo.id.desc()).first()
                if obj is None:
                    continue
                obj_id = obj.id
            url = re.sub(r"<int:\w+>", str(obj_id), regra.rule)
            with self.subTest(url=url):
                r = self.post(c, url, quantidade="1", tipo="Entrada", valor="10", forma_pagamento="Pix",
                              data=date.today().isoformat(), data_pagamento=date.today().isoformat())
                self.assertLess(r.status_code, 500, f"POST {url} deu {r.status_code}")
                feitas += 1
        self.assertGreater(feitas, 10)
        # depois de tudo, as telas continuam abrindo
        for url in self.rotas_get_sem_parametro(("/atelies",)):
            with self.subTest(url=url):
                self.assertLess(c.get(url).status_code, 500)

    # ---------- orçamentos, precificação e fornecedores ----------

    def test_22_orcamento_vira_venda_e_baixa_estoque(self):
        c = self.cliente("admin_b")
        with self.banco(), com_atelie(self.atelie_b):
            prod = Produto(nome="Peça-orc-B", preco=Decimal("50"), quantidade=10, ativo=True)
            db.session.add(prod)
            db.session.commit()
            prod_id = prod.id
        # orçamento com uma peça do catálogo e uma personalizada
        r = self.post(c, "/orcamentos/novo", nome_cliente="Cliente avulso", data=date.today().isoformat(),
                      status="Aberto", desconto="5", item_produto=[str(prod_id), ""],
                      item_descricao=["", "Peça sob encomenda"], item_quantidade=["3", "1"], item_preco=["45", "100"])
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:500])
        with self.banco(), com_atelie(self.atelie_b):
            orc = Orcamento.query.order_by(Orcamento.id.desc()).first()
            self.assertEqual(orc.total, Decimal("230"))  # 3×45 + 100 − 5
            self.assertEqual(orc.itens[0].descricao, "Peça-orc-B")
            orc_id = orc.id
        self.assertIn("Peça sob encomenda", c.get(f"/orcamentos/{orc_id}/imprimir").get_data(as_text=True))
        # gerar venda abre a tela de venda já preenchida com o preço combinado
        r = self.post(c, f"/orcamentos/{orc_id}/gerar-venda")
        self.assertIn(f"/vendas/nova?orcamento={orc_id}", r.headers["Location"])
        html = c.get(f"/vendas/nova?orcamento={orc_id}").get_data(as_text=True)
        self.assertIn("Peça sob encomenda", html)
        self.assertIn('value="45.00"', html)
        # salva a venda (a peça personalizada vira a mesma peça do catálogo, por simplicidade)
        r = self.post(c, f"/vendas/nova?orcamento={orc_id}", orcamento_id=str(orc_id), data=date.today().isoformat(),
                      status="Paga", desconto="5", item_produto=[str(prod_id), str(prod_id)],
                      item_quantidade=["3", "1"], item_preco=["45", "100"])
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:800])
        with self.banco(), com_atelie(self.atelie_b):
            orc = db.session.get(Orcamento, orc_id)
            self.assertEqual(orc.status, "Convertido")
            self.assertEqual(orc.venda.total, Decimal("230"))
            self.assertEqual(db.session.get(Produto, prod_id).quantidade, 6)
            venda_id = orc.venda_id
        # convertido não edita nem vira venda de novo
        self.assertEqual(c.get(f"/orcamentos/{orc_id}/editar").status_code, 302)
        r = c.get(f"/vendas/nova?orcamento={orc_id}")
        self.assertEqual(r.status_code, 302)
        # excluir a venda devolve o estoque e o orçamento volta a ficar aprovado
        self.post(c, f"/vendas/{venda_id}/excluir")
        with self.banco(), com_atelie(self.atelie_b):
            orc = db.session.get(Orcamento, orc_id)
            self.assertEqual((orc.status, orc.venda_id), ("Aprovado", None))
            self.assertEqual(db.session.get(Produto, prod_id).quantidade, 10)
        # duplicar
        r = self.post(c, f"/orcamentos/{orc_id}/duplicar")
        self.assertEqual(r.status_code, 302)

    def test_23_orcamento_nao_usa_coisas_de_outro_atelie(self):
        c = self.cliente("admin_b")
        prod_a = self.primeiro(Produto, self.atelie_a)
        cli_a = self.primeiro(Cliente, self.atelie_a)
        orc_a = self.primeiro(Orcamento, self.atelie_a)
        with self.banco(), sem_filtro():
            antes = Orcamento.query.count()
        r = self.post(c, "/orcamentos/novo", nome_cliente="x", data=date.today().isoformat(), status="Aberto",
                      item_produto=str(prod_a), item_descricao="", item_quantidade="1", item_preco="1")
        self.assertIn("não encontrado", r.get_data(as_text=True))
        r = self.post(c, "/orcamentos/novo", cliente_id=str(cli_a), data=date.today().isoformat(), status="Aberto",
                      item_produto="", item_descricao="algo", item_quantidade="1", item_preco="1")
        self.assertIn("Cliente não encontrado", r.get_data(as_text=True))
        self.assertEqual(c.get(f"/vendas/nova?orcamento={orc_a}").status_code, 404)
        self.assertEqual(c.get(f"/orcamentos/{orc_a}/imprimir").status_code, 404)
        with self.banco(), sem_filtro():
            self.assertEqual(Orcamento.query.count(), antes)

    def test_24_precificacao_calcula_e_aplica_no_catalogo(self):
        c = self.cliente("admin_b")
        with self.banco(), com_atelie(self.atelie_b):
            argila = Material(nome="Argila-prec", tipo="Argila", unidade="kg", quantidade=Decimal("50"),
                              custo_unitario=Decimal("10"))
            db.session.add(argila)
            db.session.commit()
            argila_id = argila.id
        # 0,5 kg × 10 = 5 | queima 0,4 kg × 3 × 2 = 2,40 | 0,5 h × 40 = 20 | outros 2,60 → direto 30
        # perdas 10% = 3 | fixo 7 → custo 40 | margem 30% + taxa 10% → preço 40 / 0,6 = 66,67
        dados = dict(nome="Caneca teste", produto_id="", item_material=str(argila_id), item_quantidade="0.5",
                     peso_kg="0.4", custo_queima_kg="3", queimas="2", horas="0.5", valor_hora="40",
                     outros_custos="2.60", custo_fixo="7", perda_pct="10", margem_pct="30", taxa_pct="10")
        r = self.post(c, "/precificacao/nova", **dados)
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:500])
        with self.banco(), com_atelie(self.atelie_b):
            p = Precificacao.query.filter_by(nome="Caneca teste").one()
            self.assertEqual(p.custo_total, Decimal("40.00"))
            self.assertEqual(p.preco_sugerido, Decimal("66.67"))
            self.assertEqual(p.taxas, Decimal("6.67"))
            self.assertEqual(p.lucro, Decimal("20.00"))
            p_id = p.id
        self.assertIn("R$ 66,67", c.get(f"/precificacao/{p_id}").get_data(as_text=True))
        # sem peça no catálogo: aplicar cria a peça
        self.post(c, f"/precificacao/{p_id}/aplicar")
        with self.banco(), com_atelie(self.atelie_b):
            prod = Produto.query.filter_by(nome="Caneca teste").one()
            self.assertEqual((prod.preco, prod.custo, prod.quantidade), (Decimal("66.67"), Decimal("40.00"), 0))
            self.assertEqual(db.session.get(Precificacao, p_id).produto_id, prod.id)
            prod_id = prod.id
            # o custo da argila sobe: a tela avisa e "atualizar" refaz a conta
            db.session.get(Material, argila_id).custo_unitario = Decimal("12")
            db.session.commit()
        self.assertIn("O custo no estoque mudou", c.get(f"/precificacao/{p_id}").get_data(as_text=True))
        self.post(c, f"/precificacao/{p_id}/atualizar-custos")
        with self.banco(), com_atelie(self.atelie_b):
            self.assertEqual(db.session.get(Precificacao, p_id).custo_total, Decimal("41.10"))  # +1 de argila, +0,10 de perda
        # preço escolhido à mão vai para o catálogo
        dados.update(preco_final="70", produto_id=str(prod_id))
        self.post(c, f"/precificacao/{p_id}/editar", **dados)
        self.post(c, f"/precificacao/{p_id}/aplicar")
        with self.banco(), com_atelie(self.atelie_b):
            self.assertEqual(db.session.get(Produto, prod_id).preco, Decimal("70.00"))
        # validações
        for erro in (dict(margem_pct="60", taxa_pct="40"), dict(perda_pct="-1"), dict(item_quantidade="0")):
            r = self.post(c, "/precificacao/nova", **{**dados, **erro})
            self.assertEqual(r.status_code, 200, erro)
        # material de outro ateliê não entra; material usado não pode ser excluído
        r = self.post(c, "/precificacao/nova", **{**dados, "item_material": str(self.primeiro(Material, self.atelie_a))})
        self.assertIn("não encontrado", r.get_data(as_text=True))
        self.post(c, f"/estoque/{argila_id}/excluir")
        with self.banco(), com_atelie(self.atelie_b):
            self.assertIsNotNone(db.session.get(Material, argila_id))
        # excluir a peça do catálogo não quebra a precificação nem orçamentos
        r = self.post(c, f"/produtos/{prod_id}/excluir")
        self.assertEqual(r.status_code, 302)
        with self.banco(), com_atelie(self.atelie_b):
            self.assertIsNone(db.session.get(Precificacao, p_id).produto_id)
        self.assertEqual(c.get(f"/precificacao/{p_id}").status_code, 200)

    def test_25_fornecedores(self):
        c = self.cliente("admin_b")
        r = self.post(c, "/fornecedores/novo", nome="Barro Bom", categoria="Argila", ativo="on")
        self.assertEqual(r.status_code, 302)
        r = self.post(c, "/fornecedores/novo", nome="  barro bom ", ativo="on")
        self.assertIn("Já existe", r.get_data(as_text=True))
        with self.banco(), com_atelie(self.atelie_b):
            f_id = Fornecedor.query.filter_by(nome="Barro Bom").one().id
            db.session.add(Despesa(descricao="Compra argila", categoria="Material", valor=Decimal("300"),
                                   vencimento=date.today(), fornecedor="Barro Bom"))
            db.session.add(Material(nome="Argila do Barro Bom", tipo="Argila", unidade="kg", quantidade=1,
                                    fornecedor="barro bom"))
            db.session.commit()
        html = c.get(f"/fornecedores/{f_id}").get_data(as_text=True)
        self.assertIn("Compra argila", html)
        self.assertIn("Argila do Barro Bom", html)
        self.assertIn("R$ 300,00", c.get("/fornecedores/").get_data(as_text=True))
        # o campo "Fornecedor" das compras e do estoque sugere os cadastrados
        self.assertIn('<option value="Barro Bom">', c.get("/despesas/nova").get_data(as_text=True))
        self.assertIn('<option value="Barro Bom">', c.get("/estoque/novo").get_data(as_text=True))
        self.assertNotIn("Marcador-A-fornecedor", c.get("/estoque/novo").get_data(as_text=True))
        self.assertIn('value="Barro Bom"', c.get(f"/despesas/nova?fornecedor=Barro+Bom").get_data(as_text=True))
        # renomear leva junto as compras e os materiais
        r = self.post(c, f"/fornecedores/{f_id}/editar", nome="Barro Ótimo", ativo="on")
        self.assertEqual(r.status_code, 302)
        with self.banco(), com_atelie(self.atelie_b):
            self.assertEqual(Despesa.query.filter_by(descricao="Compra argila").one().fornecedor, "Barro Ótimo")
            self.assertEqual(Material.query.filter_by(nome="Argila do Barro Bom").one().fornecedor, "Barro Ótimo")
        # equipe vê o fornecedor, mas não os valores das compras
        with self.banco(), com_atelie(self.atelie_a):
            f_a = Fornecedor(nome="Forn-equipe", ativo=True)
            db.session.add(f_a)
            db.session.add(Despesa(descricao="Compra secreta", categoria="Material", valor=Decimal("999"),
                                   vencimento=date.today(), fornecedor="Forn-equipe"))
            db.session.commit()
            f_a_id = f_a.id
        e = self.cliente("equipe_a")
        html = e.get(f"/fornecedores/{f_a_id}").get_data(as_text=True)
        self.assertIn("Forn-equipe", html)
        self.assertNotIn("Compra secreta", html)
        self.assertNotIn("999", e.get("/fornecedores/").get_data(as_text=True))

    # ---------- criar conta (ateliê novo se cadastra sozinho) ----------

    def _anonimo(self):
        c = self.app.test_client()
        with c.session_transaction() as s:
            s["_csrf"] = CSRF
        return c

    def test_26_atelie_novo_cria_conta_pelo_login(self):
        import app.routes.auth as auth

        auth._contas_por_ip.clear()
        c = self._anonimo()
        self.assertIn("/criar-conta", c.get("/login").get_data(as_text=True))
        self.assertEqual(c.get("/criar-conta").status_code, 200)
        dados = dict(atelie="Ateliê Barro Novo", nome="Joana Lima", email="Joana@Teste.com", telefone="(11) 98888-0000",
                     senha=SENHA, confirmacao=SENHA, aceite="on")
        r = self.post(c, "/criar-conta", **dados)
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:600])
        self.assertTrue(r.headers["Location"].endswith("/"))
        with self.banco():
            u = Usuario.query.filter_by(email="joana@teste.com").one()
            self.assertEqual((u.perfil, u.ativo, u.atelie.nome, u.atelie.ativo), ("admin", True, "Ateliê Barro Novo", True))
            self.assertEqual((u.atelie.responsavel, u.atelie.telefone), ("Joana Lima", "(11) 98888-0000"))
            novo_id = u.atelie_id
        # já entra logada, no ateliê novo e vazio (nada dos outros ateliês)
        html = c.get("/").get_data(as_text=True)
        self.assertIn("Ateliê Barro Novo", html)
        for url in ("/clientes/", "/alunos/", "/produtos/", "/estoque/", "/orcamentos/", "/fornecedores/"):
            html = c.get(url).get_data(as_text=True)
            self.assertNotIn("Marcador-", html, url)
        self.assertEqual(c.get("/usuarios/").status_code, 200)  # é administradora
        self.assertEqual(c.get("/atelies/").status_code, 302)   # mas não é dona do sistema
        # o cadastro dela vai para o ateliê dela
        self.post(c, "/clientes/novo", nome="Cliente da Joana", ativo="on")
        with self.banco(), sem_filtro():
            self.assertEqual(Cliente.query.filter_by(nome="Cliente da Joana").one().atelie_id, novo_id)
        # o dono do sistema vê o ateliê novo na lista
        self.assertIn("Ateliê Barro Novo", self.cliente("dono").get("/atelies/").get_data(as_text=True))
        # logado, /criar-conta só leva ao painel
        self.assertEqual(c.get("/criar-conta").status_code, 302)

    def test_27_criar_conta_valida_e_protege(self):
        import app.routes.auth as auth

        auth._contas_por_ip.clear()
        base = dict(atelie="Ateliê X", nome="Fulano", email="fulano.x@teste.com", senha=SENHA, confirmacao=SENHA,
                    aceite="on")
        with self.banco():
            usuarios_antes, atelies_antes = Usuario.query.count(), Atelie.query.count()
        casos = {
            "e-mail já usado": dict(email="admin.a@teste.com"),
            "senha diferente": dict(confirmacao="outra-senha-123"),
            "senha curta": dict(senha="123", confirmacao="123"),
            "sem nome do ateliê": dict(atelie="  "),
            "sem seu nome": dict(nome=""),
            "e-mail inválido": dict(email="sem-arroba"),
            "sem aceite": dict(aceite=""),
        }
        for caso, mudanca in casos.items():
            with self.subTest(caso=caso):
                r = self.post(self._anonimo(), "/criar-conta", **{**base, **mudanca})
                self.assertEqual(r.status_code, 200, caso)
                self.assertIn('class="alerta erro"', r.get_data(as_text=True), caso)
        # robô (preencheu o campo escondido) não cria nada
        r = self.post(self._anonimo(), "/criar-conta", **{**base, "site": "http://spam"})
        self.assertEqual(r.status_code, 302)
        # sem o token do formulário também não
        self.app.test_client().post("/criar-conta", data=base)
        with self.banco():
            self.assertEqual((Usuario.query.count(), Atelie.query.count()), (usuarios_antes, atelies_antes))
        # não dá para se cadastrar como dono do sistema nem num ateliê que já existe
        r = self.post(self._anonimo(), "/criar-conta", **{**base, "perfil": "superadmin", "atelie_id": str(self.atelie_a)})
        self.assertEqual(r.status_code, 302)
        with self.banco():
            u = Usuario.query.filter_by(email="fulano.x@teste.com").one()
            self.assertEqual(u.perfil, "admin")
            self.assertNotIn(u.atelie_id, (self.atelie_a, self.atelie_b))
        # limite de contas por conexão
        for i in range(6):
            r = self.post(self._anonimo(), "/criar-conta", **{**base, "email": f"lote{i}@teste.com"})
        self.assertIn("Muitas contas", r.get_data(as_text=True))
        auth._contas_por_ip.clear()
        # com o cadastro fechado, a opção some
        self.app.config["CADASTRO_ABERTO"] = False
        try:
            self.assertNotIn("/criar-conta", self._anonimo().get("/login").get_data(as_text=True))
            self.assertEqual(self._anonimo().get("/criar-conta").status_code, 404)
        finally:
            self.app.config["CADASTRO_ABERTO"] = True

    # ---------- leis de UX: busca geral, painel e próximos passos ----------

    def test_28_busca_geral_sem_acento_e_so_do_proprio_atelie(self):
        with self.banco(), com_atelie(self.atelie_b):
            cli = Cliente(nome="José Ávila Cerâmicas", telefone="(11) 97654-3210", ativo=True)
            db.session.add(cli)
            db.session.commit()
            venda_b = Venda.query.order_by(Venda.id).first().id
        with self.banco(), com_atelie(self.atelie_a):
            db.session.add(Cliente(nome="José Ávila do A", ativo=True))
            db.session.commit()
        c = self.cliente("admin_b")
        html = c.get("/buscar?q=jose avila").get_data(as_text=True)
        self.assertIn("José Ávila Cerâmicas", html)          # sem acento acha com acento
        self.assertNotIn("José Ávila do A", html)              # nunca de outro ateliê
        self.assertIn("José Ávila Cerâmicas", c.get("/buscar?q=JOSÉ").get_data(as_text=True))
        self.assertIn("José Ávila Cerâmicas", c.get("/buscar?q=97654").get_data(as_text=True))  # pedaço do telefone
        self.assertIn(f"Venda #{venda_b}", c.get(f"/buscar?q=%23{venda_b}").get_data(as_text=True))
        html = c.get("/buscar?q=marcador").get_data(as_text=True)
        for tipo in ("cliente", "aluno", "produto", "material", "fornecedor", "professor", "precificacao", "turma"):
            self.assertIn(f"Marcador-B-{tipo}", html)
        self.assertNotIn("Marcador-A-", html)
        # nome de tela leva até ela; equipe não vê telas de administrador
        self.assertIn("Despesas e contas", c.get("/buscar?q=despesa").get_data(as_text=True))
        self.assertNotIn("Despesas e contas", self.cliente("equipe_a").get("/buscar?q=despesa").get_data(as_text=True))
        self.assertIn("Nada encontrado", c.get("/buscar?q=xyzxyz").get_data(as_text=True))
        self.assertEqual(c.get("/buscar").status_code, 200)
        self.assertIn('id="busca-geral"', c.get("/clientes/").get_data(as_text=True))

    def test_29_painel_mostra_o_que_precisa_de_atencao(self):
        from datetime import timedelta

        hoje = date.today()
        with self.banco(), com_atelie(self.atelie_b):
            db.session.add(Despesa(descricao="Conta vencida B", categoria="Outros", valor=Decimal("77"),
                                   vencimento=hoje - timedelta(days=3)))
            db.session.add(Orcamento(nome_cliente="Orc vencendo", data=hoje, validade=hoje + timedelta(days=1),
                                     status="Aberto", itens=[ItemOrcamento(descricao="x", quantidade=1,
                                                                            preco_unitario=Decimal("10"))]))
            db.session.commit()
        html = self.cliente("admin_b").get("/").get_data(as_text=True)
        self.assertIn("Precisa de atenção", html)
        self.assertIn("vencida", html)                     # conta vencida (admin)
        self.assertIn("abaixo do mínimo", html)            # material marcador: 3 kg com mínimo 10
        self.assertIn("orçamento", html.lower())
        self.assertIn("Nova venda", html)                  # ações rápidas
        self.assertIn("Lançar despesa", html)
        # equipe não vê contas a pagar nem "Lançar despesa"
        html = self.cliente("equipe_a").get("/").get_data(as_text=True)
        self.assertNotIn("Lançar despesa", html)
        self.assertNotIn("conta vencida", html.lower())
        # a lista de mensalidades atrasadas do painel mostra todos os meses
        html = self.cliente("admin_b").get("/mensalidades/?status=Atrasada").get_data(as_text=True)
        self.assertIn("Mensalidades atrasadas", html)
        with self.banco(), com_atelie(self.atelie_b):
            atrasadas = Mensalidade.query.filter(Mensalidade.data_pagamento.is_(None),
                                                 Mensalidade.vencimento < hoje).all()
        self.assertEqual(html.count('class="alerta-linha"'), len(atrasadas))

    def test_30_atelie_novo_ve_primeiros_passos_e_tudo_em_dia(self):
        import app.routes.auth as auth

        auth._contas_por_ip.clear()
        c = self._anonimo()
        self.post(c, "/criar-conta", atelie="Ateliê Passos", nome="Rita", email="rita@teste.com",
                  senha=SENHA, confirmacao=SENHA, aceite="on")
        html = c.get("/").get_data(as_text=True)
        self.assertIn("Primeiros passos", html)
        self.assertIn("0 de 6 feitos", html)
        self.assertIn("Tudo em dia", html)
        # cadastrar um produto avança a lista e a mensagem já oferece o próximo passo
        r = self.post(c, "/produtos/novo", nome="Caneca Rita", preco="10", custo="2", quantidade="1", ativo="on")
        html = c.get(r.headers["Location"]).get_data(as_text=True)
        self.assertIn("Calcular o preço certo desta peça", html)
        self.assertIn("1 de 6 feitos", c.get("/").get_data(as_text=True))
        # ateliê com tudo feito não vê a lista
        self.assertNotIn("Primeiros passos", self.cliente("admin_a").get("/").get_data(as_text=True))

    def test_31_proximo_passo_depois_de_salvar(self):
        c = self.cliente("admin_b")
        r = self.post(c, "/clientes/novo", nome="Cliente com próximo passo", ativo="on")
        html = c.get(r.headers["Location"]).get_data(as_text=True)
        self.assertIn("Fazer um orçamento para ele", html)
        self.assertIn('class="proximo"', html)
        with self.banco(), com_atelie(self.atelie_b):
            cli_id = Cliente.query.filter_by(nome="Cliente com próximo passo").one().id
        self.assertIn(f"/orcamentos/novo?cliente_id={cli_id}", html)
        self.assertIn(f'<option value="{cli_id}" selected', c.get(f"/orcamentos/novo?cliente_id={cli_id}").get_data(as_text=True))
        self.assertIn("js/ux.js", html)

    # ---------- segurança básica (LGPD): cookies, cabeçalhos, sessão e senha ----------

    def test_32_cabecalhos_de_seguranca_e_paginas_sem_cache(self):
        c = self.cliente("admin_a")
        r = c.get("/clientes/")
        for nome in ("Content-Security-Policy", "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"):
            self.assertIn(nome, r.headers, nome)
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["Cache-Control"], "no-store")   # "voltar" depois de sair não mostra dados
        r = self._anonimo().get("/login")
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")
        self.assertNotEqual(r.headers.get("Cache-Control"), "no-store")
        self.assertIn("Strict-Transport-Security", c.get("/", base_url="https://localhost").headers)

    def test_33_cookies_httponly_e_nada_sensivel_no_navegador(self):
        auth = __import__("app.routes.auth", fromlist=["x"])
        auth._erros_login.clear()
        c = self.app.test_client()
        with c.session_transaction() as s:
            s["_csrf"] = CSRF
        r = self.post(c, "/login", email="admin.a@teste.com", senha=SENHA, lembrar="on")
        self.assertEqual(r.status_code, 302)
        cookies = r.headers.getlist("Set-Cookie")
        self.assertTrue(cookies)
        for ck in cookies:
            self.assertIn("HttpOnly", ck, ck)
            self.assertIn("SameSite=Lax", ck, ck)
        # nenhuma chave, token ou senha nas páginas e scripts que vão para o navegador
        segredos = [v for k, v in self.app.config.items() if v and isinstance(v, str) and len(v) >= 12 and
                    any(p in k for p in ("SECRET", "TOKEN", "CHAVE", "API_KEY", "SENHA"))]
        self.assertTrue(segredos)
        for url in ("/", "/clientes/", "/assistente/", "/static/js/ux.js", "/static/js/assistente.js"):
            with c.get(url) as r:
                corpo = r.get_data(as_text=True)
            for segredo in segredos:
                self.assertNotIn(segredo, corpo, url)
        import pathlib
        for js in pathlib.Path(RAIZ, "app", "static", "js").glob("*.js"):
            texto = js.read_text(encoding="utf-8")
            self.assertNotIn("sessionStorage.setItem('token", texto)
            self.assertNotRegex(texto, r"localStorage\.setItem\([^)]*(token|senha|cpf|password)", js.name)

    def test_34_senha_errada_bloqueia_depois_de_5_tentativas(self):
        auth = __import__("app.routes.auth", fromlist=["x"])
        auth._erros_login.clear()
        c = self.app.test_client()
        with c.session_transaction() as s:
            s["_csrf"] = CSRF
        for _ in range(5):
            r = self.post(c, "/login", email="equipe.a@teste.com", senha="errada-123")
            self.assertIn("incorretos", r.get_data(as_text=True))
        # mesmo com a senha certa, espera o bloqueio
        r = self.post(c, "/login", email="equipe.a@teste.com", senha=SENHA)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Muitas tentativas", r.get_data(as_text=True))
        # outro e-mail não é afetado
        r = self.post(c, "/login", email="admin.b@teste.com", senha=SENHA)
        self.assertEqual(r.status_code, 302)
        auth._erros_login.clear()
        r = self.post(self._anonimo(), "/login", email="equipe.a@teste.com", senha=SENHA)
        self.assertEqual(r.status_code, 302)

    def test_35_sessao_parada_expira_e_sair_limpa_tudo(self):
        import time as _t

        c = self.cliente("admin_a")
        self.assertEqual(c.get("/clientes/").status_code, 200)
        with c.session_transaction() as s:
            s["_ultimo_uso"] = int(_t.time()) - 3 * 3600   # 3 h parado
        r = c.get("/clientes/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])
        with c.session_transaction() as s:
            self.assertNotIn("_user_id", s)
        # sair apaga a sessão inteira (inclusive o ateliê escolhido pelo dono do sistema)
        d = self.cliente("dono", self.atelie_a)
        self.post(d, "/logout")
        with d.session_transaction() as s:
            self.assertNotIn("atelie_id", s)
            self.assertNotIn("_user_id", s)
        self.assertEqual(d.get("/clientes/").status_code, 302)

    def test_36_producao_nao_sobe_com_chave_padrao(self):
        import app as pacote

        class ConfigProducao(ConfigTeste):
            TESTING = False
            SECRET_KEY = "troque-esta-chave-em-producao"

        antes = pacote.EM_PRODUCAO
        pacote.EM_PRODUCAO = True
        try:
            with self.assertRaises(RuntimeError):
                create_app(ConfigProducao)
        finally:
            pacote.EM_PRODUCAO = antes

    # ---------- celular ----------

    def test_37_layout_de_celular(self):
        c = self.cliente("admin_a")
        html = c.get("/clientes/").get_data(as_text=True)
        self.assertIn("viewport-fit=cover", html)
        self.assertIn('class="barra-mobile"', html)            # topo com o botão do menu
        self.assertIn('class="barra-inferior"', html)          # atalhos embaixo
        self.assertIn('id="menu-lateral"', html)
        self.assertIn("/vendas/nova", html.split('class="barra-inferior"')[1])
        # dono sem ateliê aberto não tem atalhos de ateliê embaixo
        self.assertNotIn('class="barra-inferior"', self.cliente("dono").get("/atelies/").get_data(as_text=True))
        css = c.get("/static/css/style.css").get_data(as_text=True)
        for trecho in ("@media (max-width: 800px)", "table.em-cartoes", "env(safe-area-inset-bottom)", "font-size: 16px !important"):
            self.assertIn(trecho, css)

    # ---------- comandos ----------

    def test_17b_dono_troca_de_atelie_com_pendencia_no_assistente(self):
        """O dono deixa uma confirmação pendente no ateliê A, entra no B e usa o assistente: não pode quebrar."""
        from app.assistente.conversa import responder

        for atelie in (self.atelie_a, self.atelie_b):
            with self.app.test_request_context(), com_atelie(atelie):
                dono = db.session.get(Usuario, self.ids["dono"])
                letra = "A" if atelie == self.atelie_a else "B"
                resumo = responder(dono, f"usei 1 kg de marcador-{letra}-material")[0]
                self.assertIn(f"Marcador-{letra}-material", resumo)
                self.assertNotIn("erro", resumo.lower())
        with self.app.test_request_context(), com_atelie(self.atelie_b):
            dono = db.session.get(Usuario, self.ids["dono"])
            self.assertIn("Pronto", responder(dono, "sim")[0])
        with self.banco(), sem_filtro():
            # a baixa pendente no A foi substituída (não confirmada): o A continua com 10 kg (3 + 7 do teste 17)
            self.assertEqual(Material.query.filter_by(nome="Marcador-A-material").one().quantidade, Decimal("10"))
            self.assertEqual(Material.query.filter_by(nome="Marcador-B-material").one().quantidade, Decimal("2"))

    def test_19_comandos_criar_atelie_e_dados_exemplo(self):
        runner = self.app.test_cli_runner()
        r = runner.invoke(args=["criar-atelie", "--nome", "Ateliê CLI", "--admin-nome", "Admin CLI",
                                "--admin-email", "admin.cli@teste.com", "--admin-senha", SENHA])
        self.assertEqual(r.exit_code, 0, r.output)
        with self.banco():
            atelie = Atelie.query.filter_by(nome="Ateliê CLI").one()
            self.assertEqual(Usuario.query.filter_by(email="admin.cli@teste.com").one().atelie_id, atelie.id)

        r = runner.invoke(args=["tornar-dono", "--email", "admin.cli@teste.com"])
        self.assertEqual(r.exit_code, 0, r.output)
        with self.banco():
            promovido = Usuario.query.filter_by(email="admin.cli@teste.com").one()
            self.assertTrue(promovido.is_superadmin)
            self.assertIsNone(promovido.atelie_id)

        # garantir-admin: cria o dono do sistema ou promove o usuário de ADMIN_EMAIL
        os.environ.update(ADMIN_EMAIL="equipe.a@teste.com", ADMIN_SENHA=SENHA)
        try:
            r = runner.invoke(args=["garantir-admin"])
            self.assertIn("agora é o dono", r.output)
            os.environ.update(ADMIN_EMAIL="novo.dono@teste.com")
            r = runner.invoke(args=["garantir-admin"])
            self.assertIn("criado", r.output)
            with self.banco():
                self.assertTrue(Usuario.query.filter_by(email="novo.dono@teste.com").one().is_superadmin)
                equipe = Usuario.query.filter_by(email="equipe.a@teste.com").one()
                equipe.perfil, equipe.atelie_id = "equipe", self.atelie_a  # devolve para os outros testes
                db.session.commit()
        finally:
            for chave in ("ADMIN_EMAIL", "ADMIN_SENHA"):
                os.environ.pop(chave, None)

        os.environ["DADOS_EXEMPLO"] = "1"
        try:
            r = runner.invoke(args=["dados-exemplo"])
            self.assertEqual(r.exit_code, 0, r.output)
            with self.banco():
                exemplo = Atelie.query.filter_by(nome="Ateliê Exemplo").one()
                with com_atelie(exemplo.id):
                    self.assertGreater(Aluno.query.count(), 5)
            r = runner.invoke(args=["dados-exemplo"])  # de novo: não duplica
            self.assertIn("já tem dados", r.output)
        finally:
            os.environ.pop("DADOS_EXEMPLO", None)


class TesteMigracao(unittest.TestCase):
    """Banco antigo (de um ateliê só) atualizado para vários ateliês sem perder nada."""

    def test_migracao_leva_os_dados_para_o_primeiro_atelie(self):
        from flask_migrate import upgrade
        from sqlalchemy import text

        pasta = tempfile.mkdtemp(prefix="creare-mig-")
        try:
            url = "sqlite:///" + os.path.join(pasta, "antigo.db")
            app = create_app(type("C", (ConfigTeste,), {"SQLALCHEMY_DATABASE_URI": url}))
            diretorio = os.path.join(RAIZ, "migrations")
            with app.app_context():
                upgrade(directory=diretorio, revision="7c3e9a51b2d4")  # versão de um ateliê só
                with db.engine.begin() as con:
                    con.execute(text("INSERT INTO usuarios (nome,email,senha_hash,perfil,ativo,criado_em,atualizado_em) "
                                     "VALUES ('Ana','ana@x.com','x','admin',1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"))
                    con.execute(text("INSERT INTO alunos (nome,ativo,mensalidade,criado_em,atualizado_em) "
                                     "VALUES ('Aluno antigo',1,100,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"))
                upgrade(directory=diretorio)
                with db.engine.connect() as con:
                    atelies = con.execute(text("SELECT id, nome FROM atelies")).all()
                    aluno = con.execute(text("SELECT atelie_id FROM alunos")).scalar()
                    usuario = con.execute(text("SELECT atelie_id FROM usuarios")).scalar()
                self.assertEqual(len(atelies), 1)
                self.assertEqual(aluno, atelies[0][0])
                self.assertEqual(usuario, atelies[0][0])
                db.session.remove()
                db.engine.dispose()
        finally:
            shutil.rmtree(pasta, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
