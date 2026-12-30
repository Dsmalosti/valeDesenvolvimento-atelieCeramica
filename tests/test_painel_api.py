"""Testes da API do painel central (app/painel_api.py).

Rodar na pasta do projeto, com o venv ativo:
    python -m unittest discover -s tests -v
"""
import os
import shutil
import sys
import tempfile
import time
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
_PASTA = tempfile.mkdtemp(prefix="painel-api-teste-")
os.environ.setdefault("SECRET_KEY", "chave-de-teste-com-tamanho-suficiente")

from config import Config  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Aluno, Atelie, Usuario  # noqa: E402
from app.painel_api import assinatura  # noqa: E402
from app.tenancy import com_atelie  # noqa: E402

CHAVE = "chave-do-painel-central-com-mais-de-32-caracteres"


class ConfigTeste(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(_PASTA, "teste.db")
    PAINEL_CENTRAL_CHAVE = CHAVE
    IA_PROVEDOR = "nenhum"
    WHATSAPP_TOKEN = None


class TestePainelApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(ConfigTeste)
        with cls.app.app_context():
            db.create_all()
            a = Atelie(nome="Ateliê Azul", ativo=True, responsavel="Ana")
            b = Atelie(nome="Ateliê Barro", ativo=True)
            db.session.add_all([a, b])
            db.session.flush()
            u = Usuario(nome="Admin", email="admin@azul.com", perfil="admin", atelie_id=a.id, ativo=True)
            u.definir_senha("senha-de-teste-123")
            db.session.add(u)
            db.session.commit()
            with com_atelie(a.id):
                db.session.add(Aluno(nome="Aluno 1", ativo=True))
                db.session.commit()
            cls.id_a, cls.id_b = a.id, b.id

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.remove()
            db.engine.dispose()
        shutil.rmtree(_PASTA, ignore_errors=True)

    def chamar(self, metodo, caminho, chave=CHAVE, data=None, assinar=True):
        data = str(int(time.time()) if data is None else data)
        cabecalhos = {"X-Painel-Data": data}
        if assinar:
            cabecalhos["X-Painel-Assinatura"] = assinatura(chave, metodo, caminho, data, b"")
        return self.app.test_client().open(caminho, method=metodo, headers=cabecalhos)

    def test_status(self):
        r = self.chamar("GET", "/api/painel/status")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json["banco"], "ok")
        self.assertEqual(r.headers["Cache-Control"], "no-store")

    def test_sem_assinatura_recusa(self):
        self.assertEqual(self.chamar("GET", "/api/painel/clientes", assinar=False).status_code, 401)
        self.assertEqual(self.app.test_client().get("/api/painel/clientes").status_code, 401)

    def test_chave_errada_recusa(self):
        r = self.chamar("GET", "/api/painel/clientes", chave="outra-chave-qualquer-com-mais-de-32-letras")
        self.assertEqual(r.status_code, 401)

    def test_assinatura_vencida_recusa(self):
        r = self.chamar("GET", "/api/painel/status", data=int(time.time()) - 3600)
        self.assertEqual(r.status_code, 401)

    def test_assinatura_de_outra_rota_nao_serve(self):
        data = str(int(time.time()))
        cab = {"X-Painel-Data": data,
               "X-Painel-Assinatura": assinatura(CHAVE, "GET", "/api/painel/status", data)}
        r = self.app.test_client().post(f"/api/painel/clientes/{self.id_b}/bloquear", headers=cab)
        self.assertEqual(r.status_code, 401)

    def test_numeros(self):
        r = self.chamar("GET", "/api/painel/numeros")
        cartoes = {c["rotulo"]: c["valor"] for c in r.json["cartoes"]}
        self.assertEqual(cartoes["Alunos ativos"], 1)
        self.assertEqual(cartoes["Usuários ativos"], 1)

    def test_clientes_e_bloqueio(self):
        r = self.chamar("GET", "/api/painel/clientes")
        nomes = [c["nome"] for c in r.json["clientes"]]
        self.assertEqual(nomes, ["Ateliê Azul", "Ateliê Barro"])
        azul = r.json["clientes"][0]
        self.assertEqual(azul["detalhes"]["Usuários"], 1)
        self.assertEqual(azul["detalhes"]["Alunos ativos"], 1)

        r = self.chamar("POST", f"/api/painel/clientes/{self.id_b}/bloquear")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json["cliente"]["ativo"])
        r = self.chamar("POST", f"/api/painel/clientes/{self.id_b}/ativar")
        self.assertTrue(r.json["cliente"]["ativo"])
        self.assertEqual(self.chamar("POST", "/api/painel/clientes/9999/ativar").status_code, 404)

    def test_desligada_sem_chave(self):
        self.app.config["PAINEL_CENTRAL_CHAVE"] = ""
        try:
            self.assertEqual(self.chamar("GET", "/api/painel/status").status_code, 404)
        finally:
            self.app.config["PAINEL_CENTRAL_CHAVE"] = CHAVE


if __name__ == "__main__":
    unittest.main()
