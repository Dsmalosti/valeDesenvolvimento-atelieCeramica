"""Como uma ferramenta do assistente é descrita.

Cada ferramenta tem:
    nome         identificador usado pela IA (ex.: cadastrar_aluno)
    titulo       nome para pessoas (ex.: "Cadastrar aluno")
    descricao    quando usar; a IA lê este texto para escolher a ferramenta
    campos       o que ela precisa, no formato JSON Schema (tipo + descrição de cada campo)
    obrigatorios campos sem os quais a IA deve perguntar antes de chamar
    tipo         "consulta" (responde na hora) ou "acao" (mostra resumo e espera o SIM)
    so_admin     True = só administradores podem usar
    area         agrupamento na tela (Escola, Vendas, Financeiro, Estoque)

Funções:
    preparar(dados, usuario) → resultado   (só ações) monta o resumo para confirmar
    executar(dados, usuario) → texto        grava (ações) ou responde (consultas)

O resultado de preparar() é um destes (use as funções abaixo para montar):
    mensagem(texto)                                   só responde (falta dado, erro...)
    confirmar(nome, dados, texto)                     guarda e pede SIM/NÃO
    escolher(nome, dados, opcoes, pergunta)           pergunta "qual deles?" com números
"""
from decimal import Decimal, InvalidOperation

RODAPE_CONFIRMAR = "\n\nResponda *SIM* para confirmar ou *NÃO* para cancelar."


class Ferramenta:
    def __init__(self, nome, titulo, descricao, campos=None, obrigatorios=(), tipo="acao", so_admin=False,
                 area="Geral", preparar=None, executar=None, exemplos=()):
        self.nome = nome
        self.titulo = titulo
        self.descricao = descricao
        self.campos = campos or {}
        self.obrigatorios = list(obrigatorios)
        self.tipo = tipo
        self.so_admin = so_admin
        self.area = area
        self.preparar = preparar
        self.executar = executar
        self.exemplos = list(exemplos)

    def pode_usar(self, usuario):
        return usuario.is_admin or not self.so_admin

    def schema(self):
        """Formato que a API do Claude espera em "tools"."""
        return {
            "name": self.nome,
            "description": self.descricao,
            "input_schema": {"type": "object", "properties": self.campos, "required": self.obrigatorios},
        }

    def lista_campos(self):
        """Para a tela de catálogo: [(nome, tipo, descrição, obrigatório)]."""
        saida = []
        for nome, spec in self.campos.items():
            tipo = spec.get("type", "")
            if spec.get("enum"):
                tipo = " | ".join(str(v) for v in spec["enum"])
            elif tipo == "array":
                tipo = "lista"
            saida.append((nome, tipo, spec.get("description", ""), nome in self.obrigatorios))
        return saida


REGISTRO = {}


def registrar(ferramenta):
    REGISTRO[ferramenta.nome] = ferramenta
    return ferramenta


# ---------- resultados de preparar() ----------

def mensagem(texto):
    return {"tipo": "mensagem", "texto": texto}


def confirmar(nome, dados, texto):
    return {"tipo": "confirmar", "plano": {"ferramenta": nome, "dados": limpar(dados)}, "texto": texto + RODAPE_CONFIRMAR}


def escolher(nome, dados, opcoes, pergunta):
    """opcoes: lista de (rótulo, {campos a preencher em dados se escolhida})."""
    linhas = [f"{i}) {rotulo}" for i, (rotulo, _) in enumerate(opcoes, 1)]
    return {
        "tipo": "escolher",
        "pendencia": {"ferramenta": nome, "dados": limpar(dados), "opcoes": [limpar(o) for _, o in opcoes]},
        "texto": pergunta + "\n" + "\n".join(linhas) + "\n\nResponda com o número.",
    }


# ---------- ajudantes para ler os campos ----------

def limpar(dados):
    """Deixa os dados prontos para guardar em JSON (Decimal → texto)."""
    if isinstance(dados, dict):
        return {k: limpar(v) for k, v in dados.items() if v is not None}
    if isinstance(dados, list):
        return [limpar(v) for v in dados]
    if isinstance(dados, Decimal):
        return str(dados)
    return dados


def numero(dados, campo, padrao=None):
    valor = dados.get(campo)
    if valor in (None, ""):
        return padrao
    try:
        if isinstance(valor, str):
            valor = valor.replace("R$", "").strip()
            if "," in valor:
                valor = valor.replace(".", "").replace(",", ".")
        resultado = Decimal(str(valor))
    except InvalidOperation:
        raise ValueError(f"O valor de '{campo}' não é um número: {valor}")
    return resultado


def texto(dados, campo, limite=None):
    valor = dados.get(campo)
    if valor is None:
        return None
    valor = str(valor).strip()
    if not valor:
        return None
    return valor[:limite] if limite else valor


def sim(dados, campo):
    valor = dados.get(campo)
    if isinstance(valor, str):
        return valor.strip().lower() in ("true", "sim", "1", "yes")
    return bool(valor)


def primeira_maiuscula(nome):
    """'jose da silva' → 'Jose da Silva' (mantém 'da', 'de', 'do' minúsculos)."""
    pequenas = {"da", "de", "do", "das", "dos", "e"}
    partes = []
    for i, p in enumerate((nome or "").split()):
        if p.isupper() or p.islower():
            p = p.lower() if (i and p.lower() in pequenas) else p[:1].upper() + p[1:].lower()
        partes.append(p)
    return " ".join(partes)
