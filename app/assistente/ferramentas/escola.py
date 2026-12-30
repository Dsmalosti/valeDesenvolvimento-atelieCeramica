"""Ferramentas da escola: alunos, presença e mensalidades."""
from decimal import Decimal
from types import SimpleNamespace

from ...extensions import db
from ...models import Aluno, Mensalidade, Presenca, Professor
from ...models.venda import FORMAS_PAGAMENTO
from ..datas import descrever, hoje, ler_data, ler_mes
from ..interpretador import normalizar
from ..materiais import encontrar_por_nome, fmt_moeda
from .base import Ferramenta, confirmar, escolher, mensagem, numero, primeira_maiuscula, registrar, texto


def _alunos_ativos():
    return Aluno.query.filter_by(ativo=True).order_by(Aluno.nome).all()


def resolver_aluno(nome_ferramenta, dados, campo_nome="aluno"):
    """Devolve (aluno, None) ou (None, resultado para responder)."""
    if dados.get("aluno_id"):
        aluno = db.session.get(Aluno, int(dados["aluno_id"]))
        return (aluno, None) if aluno else (None, mensagem("Esse aluno não existe mais."))
    nome = texto(dados, campo_nome)
    if not nome:
        return None, mensagem("De qual aluno?")
    candidatos = encontrar_por_nome(nome, _alunos_ativos())
    if not candidatos:
        candidatos = encontrar_por_nome(nome, Aluno.query.filter_by(ativo=False).all())
        if candidatos and len(candidatos) == 1:
            return None, mensagem(f"*{candidatos[0].nome}* está inativo. Reative o cadastro em Alunos se ele voltou.")
        return None, mensagem(f"Não achei o aluno *{nome}*. Confira o nome ou cadastre: _novo aluno {nome}_.")
    if len(candidatos) == 1:
        return candidatos[0], None
    opcoes = [(f"{a.nome}" + (f" ({a.turma})" if a.turma else ""), {"aluno_id": a.id}) for a in candidatos[:8]]
    return None, escolher(nome_ferramenta, dados, opcoes, f"Achei mais de um aluno para *{nome}*. Qual deles?")


def _turmas():
    from ...models import Turma

    cadastradas = {t.nome for t in Turma.query.filter_by(ativa=True)}
    linhas = (db.session.query(Aluno.turma)
              .filter(Aluno.ativo.is_(True), Aluno.turma.isnot(None), Aluno.turma != "")
              .distinct().all())
    return sorted(cadastradas | {t for (t,) in linhas})


# ---------- cadastrar aluno ----------

def preparar_cadastro(dados, usuario):
    nome = texto(dados, "nome", 120)
    if not nome:
        return mensagem("Qual o nome do aluno?")
    nome = primeira_maiuscula(nome)
    dados["nome"] = nome
    dia = numero(dados, "dia_vencimento")
    if dia is not None and not 1 <= int(dia) <= 31:
        return mensagem("O dia de vencimento precisa ser de 1 a 31.")
    valor = numero(dados, "mensalidade")
    if valor is not None and valor < 0:
        return mensagem("A mensalidade não pode ser negativa.")
    try:
        matricula = ler_data(dados.get("data_matricula"), hoje())
    except ValueError as e:
        return mensagem(str(e))
    dados["data_matricula"] = matricula.isoformat()

    if texto(dados, "professor") and not dados.get("professor_id"):
        professores = Professor.query.filter_by(ativo=True).order_by(Professor.nome).all()
        candidatos = encontrar_por_nome(texto(dados, "professor"), professores)
        if not candidatos:
            return mensagem(f"Não achei o professor *{texto(dados, 'professor')}*. Cadastre em Professores ou mande sem o professor.")
        if len(candidatos) > 1:
            opcoes = [(p.nome, {"professor_id": p.id}) for p in candidatos[:8]]
            return escolher("cadastrar_aluno", dados, opcoes, "Qual professor?")
        dados["professor_id"] = candidatos[0].id

    linhas = [f"Cadastrar o aluno *{nome}*?"]
    detalhes = []
    if texto(dados, "telefone"):
        detalhes.append(f"Telefone: {texto(dados, 'telefone')}")
    if texto(dados, "email"):
        detalhes.append(f"E-mail: {texto(dados, 'email')}")
    if texto(dados, "turma"):
        turma = texto(dados, "turma")
        existentes = encontrar_por_nome(turma, [SimpleNamespace(nome=t) for t in _turmas()])
        if len(existentes) == 1:
            turma = existentes[0].nome  # usa a grafia da turma que já existe
            dados["turma"] = turma
        detalhes.append(f"Turma: {turma}")
    if dados.get("professor_id"):
        professor = db.session.get(Professor, int(dados["professor_id"]))
        detalhes.append(f"Professor: {professor.nome if professor else '-'}")
    if valor:
        venc = f", vence dia {int(dia)}" if dia else ""
        detalhes.append(f"Mensalidade: {fmt_moeda(valor)}{venc}")
    detalhes.append(f"Matrícula: {matricula:%d/%m/%Y}")
    if texto(dados, "observacoes"):
        detalhes.append(f"Obs.: {texto(dados, 'observacoes')}")
    linhas += detalhes
    if not valor:
        linhas.append("(sem valor de mensalidade; dá para completar depois em Alunos)")
    parecidos = [a for a in Aluno.query.all() if normalizar(a.nome) == normalizar(nome)]
    if parecidos:
        linhas.append(f"Atenção: já existe um aluno chamado *{parecidos[0].nome}*.")
    return confirmar("cadastrar_aluno", dados, "\n".join(linhas))


def executar_cadastro(dados, usuario):
    dia = numero(dados, "dia_vencimento")
    aluno = Aluno(
        nome=dados["nome"][:120],
        telefone=texto(dados, "telefone", 30),
        email=texto(dados, "email", 120),
        turma=texto(dados, "turma", 60),
        professor_id=int(dados["professor_id"]) if dados.get("professor_id") else None,
        mensalidade=numero(dados, "mensalidade", Decimal(0)),
        dia_vencimento=int(dia) if dia else None,
        data_matricula=ler_data(dados.get("data_matricula"), hoje()),
        observacoes=texto(dados, "observacoes"),
        ativo=True,
    )
    db.session.add(aluno)
    from ...routes.turmas import garantir_turma

    garantir_turma(aluno.turma)
    resposta = f"Pronto! *{aluno.nome}* cadastrado(a)."
    if aluno.mensalidade:
        resposta += "\nA mensalidade aparece quando você gerar as mensalidades do mês (em Mensalidades)."
    return resposta


# ---------- presença ----------

def preparar_presenca(dados, usuario):
    try:
        dia = ler_data(dados.get("data"), hoje())
    except ValueError as e:
        return mensagem(str(e))
    if dia > hoje():
        return mensagem("Não dá para registrar presença em data futura.")
    dados["data"] = dia.isoformat()

    escolhidos = {}
    if dados.get("aluno_ids"):
        for i in dados["aluno_ids"]:
            aluno = db.session.get(Aluno, int(i))
            if aluno:
                escolhidos[aluno.id] = aluno
    else:
        problemas = []
        ativos = _alunos_ativos()
        turma = texto(dados, "turma")
        if turma:
            achadas = encontrar_por_nome(turma, [SimpleNamespace(nome=t) for t in _turmas()])
            if len(achadas) != 1:
                lista = ", ".join(_turmas()) or "nenhuma turma cadastrada"
                return mensagem(f"Não achei a turma *{turma}*. Turmas: {lista}.")
            for a in ativos:
                if a.turma == achadas[0].nome:
                    escolhidos[a.id] = a
        nomes = dados.get("alunos") or []
        if isinstance(nomes, str):
            nomes = [n.strip() for n in nomes.replace(" e ", ",").split(",")]
        duvidas = []
        for nome in nomes:
            if not nome:
                continue
            candidatos = encontrar_por_nome(nome, ativos)
            if len(candidatos) == 1:
                escolhidos[candidatos[0].id] = candidatos[0]
            elif not candidatos:
                problemas.append(f"Não achei *{nome}*.")
            else:
                duvidas.append((nome, candidatos))
        if not problemas and len(duvidas) == 1:
            # só um nome em dúvida: pergunta qual, mantendo os outros já achados
            nome, candidatos = duvidas[0]
            opcoes = [(a.nome + (f" ({a.turma})" if a.turma else ""), {"aluno_ids": list(escolhidos) + [a.id]})
                      for a in candidatos[:8]]
            return escolher("registrar_presenca", dados, opcoes, f"Qual *{nome}* veio?")
        problemas += [f"*{n}* pode ser: " + ", ".join(a.nome for a in c[:5]) + "." for n, c in duvidas]
        if problemas:
            return mensagem("\n".join(problemas) + "\nMande de novo com o nome completo.")
        if not escolhidos:
            return mensagem("Quem veio na aula? Mande os nomes ou a turma.")

    ja = {p.aluno_id for p in Presenca.query.filter(Presenca.data == dia, Presenca.aluno_id.in_(list(escolhidos)))}
    novos = [a for i, a in escolhidos.items() if i not in ja]
    if not novos:
        return mensagem(f"Todos já estão com presença em {descrever(dia)}.")
    dados["aluno_ids"] = [a.id for a in novos]
    linhas = [f"Registrar presença em *{descrever(dia)}* para:"] + [f"• {a.nome}" for a in sorted(novos, key=lambda a: a.nome)]
    if ja:
        linhas.append(f"({len(ja)} já estava(m) com presença nesse dia)")
    return confirmar("registrar_presenca", dados, "\n".join(linhas))


def executar_presenca(dados, usuario):
    dia = ler_data(dados["data"])
    ids = [int(i) for i in dados["aluno_ids"]]
    ja = {p.aluno_id for p in Presenca.query.filter(Presenca.data == dia, Presenca.aluno_id.in_(ids))}
    novos = [i for i in ids if i not in ja]
    for aluno_id in novos:
        db.session.add(Presenca(aluno_id=aluno_id, data=dia))
    return f"Pronto! Presença registrada para {len(novos)} aluno(s) em {dia:%d/%m/%Y}."


def presencas_do_dia(dados, usuario):
    try:
        dia = ler_data(dados.get("data"), hoje())
    except ValueError as e:
        return str(e)
    presencas = Presenca.query.filter(Presenca.data == dia).all()
    turma = texto(dados, "turma")
    nomes = sorted(p.aluno.nome for p in presencas if p.aluno and (not turma or normalizar(turma) in normalizar(p.aluno.turma or "")))
    if not nomes:
        return f"Nenhuma presença registrada em {descrever(dia)}" + (f" na turma {turma}." if turma else ".")
    return f"Presentes em {descrever(dia)}:\n" + "\n".join(f"• {n}" for n in nomes)


# ---------- mensalidades ----------

def preparar_receber(dados, usuario):
    aluno, resposta = resolver_aluno("receber_mensalidade", dados)
    if resposta:
        return resposta
    dados["aluno_id"] = aluno.id
    try:
        mes = ler_mes(dados.get("mes"))
        data_pag = ler_data(dados.get("data_pagamento"), hoje())
    except ValueError as e:
        return mensagem(str(e))
    dados["data_pagamento"] = data_pag.isoformat()

    abertas = (Mensalidade.query.filter(Mensalidade.aluno_id == aluno.id, Mensalidade.data_pagamento.is_(None))
               .order_by(Mensalidade.competencia).all())
    if mes:
        mensalidade = Mensalidade.query.filter_by(aluno_id=aluno.id, competencia=mes).first()
        if mensalidade is None:
            return mensagem(f"*{aluno.nome}* não tem mensalidade de {mes:%m/%Y}. Gere as mensalidades do mês em Mensalidades.")
        if mensalidade.paga:
            return mensagem(f"A mensalidade de {mes:%m/%Y} de *{aluno.nome}* já está paga ({mensalidade.data_pagamento:%d/%m/%Y}).")
    elif not abertas:
        return mensagem(f"*{aluno.nome}* não tem mensalidade em aberto.")
    else:
        mensalidade = abertas[0]

    valor = numero(dados, "valor_pago", Decimal(mensalidade.valor))
    if valor <= 0:
        return mensagem("O valor pago precisa ser maior que zero.")
    forma = dados.get("forma_pagamento") if dados.get("forma_pagamento") in FORMAS_PAGAMENTO else None
    dados.update({"mensalidade_id": mensalidade.id, "valor_pago": str(valor), "forma_pagamento": forma})

    linhas = [f"Receber a mensalidade de *{mensalidade.competencia:%m/%Y}* de *{aluno.nome}*?",
              f"Valor: {fmt_moeda(valor)}" + (f" (mensalidade de {fmt_moeda(mensalidade.valor)})" if valor != mensalidade.valor else ""),
              f"Pago em {data_pag:%d/%m/%Y}" + (f" · {forma}" if forma else "")]
    if mensalidade.atrasada:
        linhas.append(f"Estava atrasada {mensalidade.dias_atraso} dia(s).")
    outras = [m for m in abertas if m.id != mensalidade.id]
    if outras:
        linhas.append("Ainda fica(m) em aberto: " + ", ".join(f"{m.competencia:%m/%Y}" for m in outras))
    return confirmar("receber_mensalidade", dados, "\n".join(linhas))


def executar_receber(dados, usuario):
    mensalidade = db.session.get(Mensalidade, int(dados["mensalidade_id"]))
    if mensalidade is None:
        return "Essa mensalidade não existe mais. Nada foi alterado."
    if mensalidade.paga:
        return "Essa mensalidade já tinha sido paga. Nada foi alterado."
    mensalidade.data_pagamento = ler_data(dados["data_pagamento"])
    mensalidade.valor_pago = Decimal(dados["valor_pago"])
    mensalidade.forma_pagamento = dados.get("forma_pagamento")
    return (f"Pronto! Mensalidade de {mensalidade.competencia:%m/%Y} de *{mensalidade.aluno.nome}* "
            f"recebida: {fmt_moeda(mensalidade.valor_pago)}.")


def mensalidades_em_aberto(dados, usuario):
    query = Mensalidade.query.filter(Mensalidade.data_pagamento.is_(None))
    titulo = "Mensalidades em aberto"
    if texto(dados, "aluno"):
        aluno, resposta = resolver_aluno("mensalidades_em_aberto", dict(dados))
        if resposta:
            return resposta["texto"].replace("\n\nResponda com o número.", "\nMande o nome completo.")
        query = query.filter(Mensalidade.aluno_id == aluno.id)
        titulo += f" de {aluno.nome}"
    if dados.get("so_atrasadas") in (True, "true"):
        query = query.filter(Mensalidade.vencimento < hoje())
        titulo = titulo.replace("em aberto", "atrasadas")
    lista = query.order_by(Mensalidade.vencimento).all()
    if not lista:
        return titulo.replace("Mensalidades", "Nenhuma mensalidade") + "."
    total = sum((Decimal(m.valor) for m in lista), Decimal(0))
    linhas = []
    for m in lista[:20]:
        situacao = f"atrasada {(hoje() - m.vencimento).days} dia(s)" if m.vencimento < hoje() else f"vence {m.vencimento:%d/%m}"
        linhas.append(f"• {m.aluno.nome} · {m.competencia:%m/%Y} · {fmt_moeda(m.valor)} · {situacao}")
    if len(lista) > 20:
        linhas.append(f"... e mais {len(lista) - 20}.")
    return f"{titulo}: {len(lista)}, total {fmt_moeda(total)}\n" + "\n".join(linhas)


def buscar_aluno(dados, usuario):
    nome = texto(dados, "nome")
    candidatos = encontrar_por_nome(nome, Aluno.query.order_by(Aluno.nome).all()) if nome else []
    if not candidatos:
        return f"Não achei o aluno *{nome}*."
    if len(candidatos) > 1:
        return "Achei:\n" + "\n".join(f"• {a.nome}" + (f" ({a.turma})" if a.turma else "") for a in candidatos[:10])
    a = candidatos[0]
    inicio_mes = hoje().replace(day=1)
    aulas_mes = a.presencas.filter(Presenca.data >= inicio_mes).count()
    ultima = a.presencas.first()
    abertas = a.mensalidades.filter(Mensalidade.data_pagamento.is_(None)).all()
    linhas = [f"*{a.nome}*" + ("" if a.ativo else " (inativo)")]
    if a.turma:
        linhas.append(f"Turma: {a.turma}")
    if a.professor:
        linhas.append(f"Professor: {a.professor.nome}")
    if a.telefone:
        linhas.append(f"Telefone: {a.telefone}")
    if a.mensalidade:
        linhas.append(f"Mensalidade: {fmt_moeda(a.mensalidade)}" + (f", vence dia {a.dia_vencimento}" if a.dia_vencimento else ""))
    linhas.append(f"Aulas neste mês: {aulas_mes}" + (f" · última: {ultima.data:%d/%m}" if ultima else ""))
    if abertas:
        linhas.append("Em aberto: " + ", ".join(f"{m.competencia:%m/%Y} ({fmt_moeda(m.valor)})" for m in abertas))
    else:
        linhas.append("Mensalidades em dia.")
    return "\n".join(linhas)


# ---------- catálogo ----------

CAMPO_DATA = {"type": "string", "description": "Data no formato AAAA-MM-DD. Omita para hoje."}

registrar(Ferramenta(
    nome="cadastrar_aluno", titulo="Cadastrar aluno", area="Escola",
    descricao="Cadastra um aluno novo na escola do ateliê. Pergunte o nome se não foi dito; os outros campos são opcionais.",
    campos={
        "nome": {"type": "string", "description": "Nome do aluno, como foi dito."},
        "telefone": {"type": "string"},
        "email": {"type": "string"},
        "turma": {"type": "string", "description": "Turma/horário, ex.: 'Terça 19h'."},
        "professor": {"type": "string", "description": "Nome do professor."},
        "mensalidade": {"type": "number", "description": "Valor da mensalidade em reais."},
        "dia_vencimento": {"type": "integer", "description": "Dia do mês em que a mensalidade vence (1 a 31)."},
        "data_matricula": CAMPO_DATA,
        "observacoes": {"type": "string"},
    },
    obrigatorios=["nome"],
    preparar=preparar_cadastro, executar=executar_cadastro,
    exemplos=["novo aluno José Silva, turma de terça 19h, mensalidade 280 vencendo dia 10"],
))

registrar(Ferramenta(
    nome="registrar_presenca", titulo="Registrar presença", area="Escola",
    descricao="Marca presença na aula para um ou mais alunos (pelos nomes) ou para a turma inteira.",
    campos={
        "alunos": {"type": "array", "items": {"type": "string"}, "description": "Nomes dos alunos que vieram."},
        "turma": {"type": "string", "description": "Use quando a turma inteira veio."},
        "data": CAMPO_DATA,
    },
    preparar=preparar_presenca, executar=executar_presenca,
    exemplos=["hoje vieram Ana, José e Marcos", "a turma de terça veio toda ontem"],
))

registrar(Ferramenta(
    nome="presencas_do_dia", titulo="Quem veio na aula", area="Escola", tipo="consulta",
    descricao="Lista os alunos com presença registrada num dia (opcionalmente de uma turma).",
    campos={"data": CAMPO_DATA, "turma": {"type": "string"}},
    executar=presencas_do_dia,
    exemplos=["quem veio hoje?", "quem veio ontem na turma de terça?"],
))

registrar(Ferramenta(
    nome="receber_mensalidade", titulo="Receber mensalidade", area="Escola",
    descricao="Registra o pagamento da mensalidade de um aluno. Sem mês, usa a mensalidade em aberto mais antiga.",
    campos={
        "aluno": {"type": "string", "description": "Nome do aluno."},
        "mes": {"type": "string", "description": "Mês de referência no formato AAAA-MM. Omita se não foi dito."},
        "valor_pago": {"type": "number", "description": "Valor pago. Omita para usar o valor da mensalidade."},
        "forma_pagamento": {"type": "string", "enum": FORMAS_PAGAMENTO},
        "data_pagamento": CAMPO_DATA,
    },
    obrigatorios=["aluno"],
    preparar=preparar_receber, executar=executar_receber,
    exemplos=["o José pagou a mensalidade no pix", "Ana pagou novembro, 250 em dinheiro"],
))

registrar(Ferramenta(
    nome="mensalidades_em_aberto", titulo="Mensalidades em aberto", area="Escola", tipo="consulta",
    descricao="Mostra quem está devendo mensalidade (todas em aberto ou só as atrasadas), de todos ou de um aluno.",
    campos={
        "aluno": {"type": "string", "description": "Nome do aluno. Omita para ver todos."},
        "so_atrasadas": {"type": "boolean", "description": "true para mostrar só as que já venceram."},
    },
    executar=mensalidades_em_aberto,
    exemplos=["quem está devendo?", "a Ana está em dia?"],
))

registrar(Ferramenta(
    nome="buscar_aluno", titulo="Ficha do aluno", area="Escola", tipo="consulta",
    descricao="Resumo de um aluno: turma, professor, telefone, mensalidade, aulas no mês e pendências.",
    campos={"nome": {"type": "string", "description": "Nome do aluno."}},
    obrigatorios=["nome"],
    executar=buscar_aluno,
    exemplos=["me mostra a ficha do José", "qual o telefone da Ana?"],
))
