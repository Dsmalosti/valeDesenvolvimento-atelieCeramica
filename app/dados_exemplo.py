"""Dados de demonstração (fictícios) para mostrar o sistema funcionando.

Roda pelo comando `flask dados-exemplo` (só com DADOS_EXEMPLO=1) e só preenche se o sistema estiver vazio:
rodar de novo não duplica nada. As datas são sempre relativas a hoje (últimos 6 meses).
"""
import random
from datetime import date, timedelta
from decimal import Decimal as D

from .extensions import db
from .models import (
    Turma,
    Aluno,
    Cliente,
    Consumo,
    Despesa,
    Esmalte,
    EsmalteIngrediente,
    Fornada,
    Fornecedor,
    Forno,
    ItemOrcamento,
    ItemPrecificacao,
    ItemVenda,
    Material,
    Mensalidade,
    Orcamento,
    Precificacao,
    Presenca,
    Produto,
    Professor,
    QueimaTerceiro,
    Venda,
)
from .models.mensalidade import vencimento_no_mes


def _inicio_mes(d, meses_atras=0):
    """Dia 1 do mês `meses_atras` meses antes de d (negativo = meses à frente)."""
    total = d.year * 12 + (d.month - 1) - meses_atras
    return date(total // 12, total % 12 + 1, 1)


def popular():
    if Cliente.query.count() or Aluno.query.count() or Produto.query.count():
        return "dados-exemplo: o sistema já tem dados; nada foi alterado."

    rnd = random.Random(42)
    hoje = date.today()
    meses = [_inicio_mes(hoje, i) for i in range(5, -1, -1)]  # 6 meses, do mais antigo ao atual

    # ---------- pessoas ----------
    profs = [
        Professor(nome="Marina Okada", email="marina@exemplo.com", telefone="(11) 98888-1001",
                  especialidade="Torno", valor_hora=D("85"), ativo=True),
        Professor(nome="Rafael Lins", email="rafael@exemplo.com", telefone="(11) 98888-1002",
                  especialidade="Modelagem manual e esmaltação", valor_hora=D("75"), ativo=True),
    ]
    db.session.add_all(profs)

    nomes_alunos = ["Ana Souza", "Bruno Carvalho", "Carla Mendes", "Daniel Prado", "Elisa Rocha",
                    "Felipe Nunes", "Gabriela Lima", "Helena Duarte", "Igor Martins", "Juliana Alves"]
    turmas = ["Terça 19h", "Quinta 19h", "Sábado 10h"]
    from datetime import time

    db.session.add_all([
        Turma(nome="Terça 19h", curso="Torno", professor=profs[0], dia_semana="Terça", hora_inicio=time(19),
              hora_fim=time(21), vagas=6, mensalidade=D("350"), ativa=True),
        Turma(nome="Quinta 19h", curso="Modelagem manual", professor=profs[1], dia_semana="Quinta",
              hora_inicio=time(19), hora_fim=time(21), vagas=8, mensalidade=D("320"), ativa=True),
        Turma(nome="Sábado 10h", curso="Torno", professor=profs[0], dia_semana="Sábado", hora_inicio=time(10),
              hora_fim=time(12, 30), vagas=6, mensalidade=D("380"), ativa=True),
    ])
    alunos = []
    for i, nome in enumerate(nomes_alunos):
        a = Aluno(nome=nome, email=nome.split()[0].lower() + "@exemplo.com", telefone=f"(11) 97777-20{i:02d}",
                  professor=profs[i % 2], turma=turmas[i % 3], mensalidade=D(rnd.choice(["320", "350", "380"])),
                  dia_vencimento=rnd.choice([5, 10, 15]), data_matricula=meses[0] + timedelta(days=rnd.randint(0, 20)),
                  ativo=i != 9)
        alunos.append(a)
    db.session.add_all(alunos)

    clientes = [Cliente(nome=n, email=e, telefone=t, ativo=True) for n, e, t in [
        ("Café Raiz", "contato@caferaiz.exemplo", "(11) 3333-1000"),
        ("Patrícia Gomes", "patricia@exemplo.com", "(11) 96666-3001"),
        ("Restaurante Brasa", "compras@brasa.exemplo", "(11) 3333-2000"),
        ("Lucas Ferreira", "lucas@exemplo.com", "(11) 96666-3002"),
        ("Studio Verde", "oi@studioverde.exemplo", "(11) 3333-3000"),
        ("Renata Castro", "renata@exemplo.com", "(11) 96666-3003"),
    ]]
    db.session.add_all(clientes)

    # ---------- catálogo e estoque ----------
    produtos = [Produto(nome=n, categoria=c, preco=D(p), custo=D(cu), quantidade=q, ativo=True) for n, c, p, cu, q in [
        ("Caneca esmaltada 300 ml", "Caneca", "85", "28", 24),
        ("Prato raso 26 cm", "Prato", "120", "42", 18),
        ("Tigela de cerâmica", "Tigela", "95", "30", 20),
        ("Vaso médio torneado", "Vaso", "180", "55", 9),
        ("Jogo de 4 xícaras", "Xícara", "260", "90", 6),
        ("Travessa oval", "Travessa", "210", "70", 7),
    ]]
    db.session.add_all(produtos)

    materiais = {m.nome: m for m in [
        Material(nome="Argila branca (grés)", tipo="Argila", unidade="kg", quantidade=D("85"), estoque_minimo=D("30"), custo_unitario=D("9.50"), fornecedor="Cerâmica Paulista"),
        Material(nome="Argila vermelha", tipo="Argila", unidade="kg", quantidade=D("22"), estoque_minimo=D("25"), custo_unitario=D("6.80"), fornecedor="Cerâmica Paulista"),
        Material(nome="Feldspato potássico", tipo="Matéria-prima", unidade="kg", quantidade=D("12"), estoque_minimo=D("5"), custo_unitario=D("14"), fornecedor="Minérios SP"),
        Material(nome="Sílica (quartzo)", tipo="Matéria-prima", unidade="kg", quantidade=D("10"), estoque_minimo=D("5"), custo_unitario=D("8"), fornecedor="Minérios SP"),
        Material(nome="Óxido de cobalto", tipo="Óxido", unidade="g", quantidade=D("180"), estoque_minimo=D("100"), custo_unitario=D("0.45"), fornecedor="Minérios SP"),
        Material(nome="Esmalte transparente pronto", tipo="Esmalte", unidade="L", quantidade=D("3"), estoque_minimo=D("2"), custo_unitario=D("65"), fornecedor="Esmaltes Brasil"),
        Material(nome="Papel de seda e caixas", tipo="Embalagem", unidade="un", quantidade=D("40"), estoque_minimo=D("20"), custo_unitario=D("3.50")),
    ]}
    db.session.add_all(materiais.values())

    # ---------- fornos e fornadas ----------
    forno_grande = Forno(nome="Forno elétrico grande", tipo="Elétrico", volume_m3=D("0.1800"), potencia_kw=D("11"), temperatura_max=1300, ativo=True)
    forno_teste = Forno(nome="Forno de teste", tipo="Elétrico", volume_m3=D("0.0400"), potencia_kw=D("3.5"), temperatura_max=1280, ativo=True)
    db.session.add_all([forno_grande, forno_teste])

    fornadas = []
    for mes in meses:
        for tipo, temp, dia in (("Biscoito", 950, 6), ("Esmalte", 1240, 20)):
            data = mes + timedelta(days=dia)
            if data > hoje:
                fornadas.append(Fornada(forno=forno_grande, data=data, tipo_queima=tipo, temperatura=temp, status="Planejada"))
                continue
            peso = D(rnd.randint(38, 62))
            fornadas.append(Fornada(
                forno=forno_grande, data=data, tipo_queima=tipo, temperatura=temp, status="Concluída",
                peso_total_kg=peso, volume_ocupado_m3=D(str(round(rnd.uniform(0.11, 0.16), 4))),
                consumo_kwh=D(rnd.randint(55, 85)) if tipo == "Biscoito" else D(rnd.randint(85, 115)),
                preco_kwh=D("0.92"), outros_custos=D("12")))
    db.session.add_all(fornadas)
    concluidas = [f for f in fornadas if f.status == "Concluída"]

    # ---------- esmaltes ----------
    for nome, cor, cone, temp, acab, ingr in [
        ("Azul cobalto brilhante", "Azul", "6", 1220, "Brilhante",
         [("Feldspato potássico", "40"), ("Sílica", "30"), ("Caulim", "15"), ("Wollastonita", "15"), ("Óxido de cobalto", "1.5", True)]),
        ("Branco acetinado", "Branco", "6", 1220, "Acetinado",
         [("Feldspato potássico", "35"), ("Sílica", "25"), ("Caulim", "20"), ("Dolomita", "20"), ("Óxido de estanho", "5", True)]),
        ("Celadon", "Verde claro", "10", 1280, "Brilhante",
         [("Feldspato potássico", "45"), ("Sílica", "30"), ("Carbonato de cálcio", "15"), ("Caulim", "10"), ("Óxido de ferro", "1", True)]),
    ]:
        db.session.add(Esmalte(
            nome=nome, cor=cor, cone=cone, temperatura=temp, atmosfera="Oxidação", acabamento=acab,
            ingredientes=[EsmalteIngrediente(nome=n, percentual=D(p), adicional=bool(extra), ordem=i)
                          for i, (n, p, *extra) in enumerate(ingr)]))

    # ---------- vendas (pagas, últimos 6 meses) ----------
    formas = ["Pix", "Pix", "Cartão de crédito", "Dinheiro", "Cartão de débito"]
    for mes in meses:
        for _ in range(rnd.randint(4, 8)):
            data = mes + timedelta(days=rnd.randint(0, 27))
            if data > hoje:
                continue
            itens = []
            for produto in rnd.sample(produtos, rnd.randint(1, 3)):
                itens.append(ItemVenda(produto=produto, quantidade=rnd.randint(1, 3), preco_unitario=produto.preco))
            db.session.add(Venda(cliente=rnd.choice(clientes + [None]), data=data, forma_pagamento=rnd.choice(formas),
                                 status="Paga", desconto=D("0"), itens=itens))
    # uma venda pendente para aparecer em "a receber"
    db.session.add(Venda(cliente=clientes[0], data=hoje, forma_pagamento="Pix", status="Pendente", desconto=D("0"),
                         itens=[ItemVenda(produto=produtos[0], quantidade=6, preco_unitario=produtos[0].preco)]))

    # ---------- mensalidades e presenças ----------
    for aluno in alunos:
        for mes in meses:
            if mes < aluno.data_matricula.replace(day=1):
                continue
            venc = vencimento_no_mes(mes, aluno.dia_vencimento)
            m = Mensalidade(aluno=aluno, competencia=mes, valor=aluno.mensalidade, vencimento=venc)
            atual = mes == meses[-1]
            # quase tudo pago; algumas do mês atual em aberto e uma atrasada
            if not atual or rnd.random() < 0.5:
                if not (aluno is alunos[3] and mes == meses[-2]):
                    m.data_pagamento = min(venc + timedelta(days=rnd.randint(-3, 4)), hoje)
                    m.valor_pago = aluno.mensalidade
                    m.forma_pagamento = rnd.choice(["Pix", "Pix", "Dinheiro"])
            db.session.add(m)
        # presenças: uma aula por semana nas últimas 6 semanas
        if aluno.ativo:
            for semana in range(6):
                d = hoje - timedelta(days=7 * semana + rnd.randint(0, 2))
                if rnd.random() < 0.85:
                    db.session.add(Presenca(aluno=aluno, data=d))

    # ---------- consumos dos alunos ----------
    argila = materiais["Argila branca (grés)"]
    for aluno in alunos[:6]:
        for _ in range(2):
            d = hoje - timedelta(days=rnd.randint(1, 40))
            qtd = D(rnd.choice(["1.5", "2", "3"]))
            pago = rnd.random() < 0.6
            db.session.add(Consumo(aluno=aluno, data=d, material=argila, descricao=argila.nome, quantidade=qtd, unidade="kg",
                                   valor_unitario=D("15"), baixou_estoque=False,
                                   data_pagamento=d if pago else None, forma_pagamento="Pix" if pago else None))
    db.session.add(Consumo(aluno=alunos[1], data=hoje - timedelta(days=3), descricao="Queima de 4 peças", quantidade=D("4"),
                           unidade="peça", valor_unitario=D("12"), baixou_estoque=False))

    # ---------- queimas de terceiros ----------
    for i, cliente in enumerate([clientes[1], clientes[3], clientes[5], clientes[4]]):
        fornada = concluidas[-1 - i] if len(concluidas) > i else None
        pago = i < 2
        db.session.add(QueimaTerceiro(
            cliente=cliente, fornada=fornada, data_entrada=(fornada.data if fornada else hoje) - timedelta(days=4),
            tipo_queima=fornada.tipo_queima if fornada else "Biscoito", quantidade_pecas=rnd.randint(3, 10),
            descricao="Peças de modelagem manual", cobranca="kg", peso_kg=D(str(rnd.randint(3, 9))), preco_unitario=D("18"),
            status="Entregue" if pago else "Queimada", data_entrega=hoje - timedelta(days=2) if pago else None,
            data_pagamento=hoje - timedelta(days=2) if pago else None, forma_pagamento="Pix" if pago else None))

    # ---------- despesas ----------
    for mes in meses:
        for descricao, categoria, valor, dia in (
            ("Aluguel do ateliê", "Aluguel", "2400", 5),
            ("Conta de energia", "Energia", str(rnd.randint(380, 560)), 12),
            ("Internet", "Internet/telefone", "120", 15),
            ("Professores (aulas do mês)", "Professores/salários", "3200", 5),
        ):
            venc = mes + timedelta(days=dia - 1)
            paga = venc <= hoje
            db.session.add(Despesa(descricao=descricao, categoria=categoria, valor=D(valor), vencimento=venc,
                                   data_pagamento=venc if paga else None, forma_pagamento="Pix" if paga else None,
                                   entrou_estoque=False))
        if mes != meses[-1]:
            db.session.add(Despesa(descricao="Compra de argila branca", categoria="Material", valor=D("475"),
                                   vencimento=mes + timedelta(days=8), data_pagamento=mes + timedelta(days=8),
                                   forma_pagamento="Pix", fornecedor="Cerâmica Paulista", entrou_estoque=False))

    # contas em aberto, para aparecerem em "a pagar"
    db.session.add(Despesa(descricao="Manutenção do forno (resistências)", categoria="Manutenção", valor=D("680"),
                           vencimento=hoje + timedelta(days=7), fornecedor="Fornos Técnica", entrou_estoque=False))
    db.session.add(Despesa(descricao="Aluguel do ateliê", categoria="Aluguel", valor=D("2400"),
                           vencimento=_inicio_mes(hoje, -1) + timedelta(days=4), entrou_estoque=False))

    # ---------- fornecedores ----------
    db.session.add_all([
        Fornecedor(nome="Cerâmica Paulista", categoria="Argila", contato="Sérgio", telefone="(11) 4002-1000",
                   email="vendas@ceramicapaulista.exemplo", prazo_entrega="3 dias úteis", ativo=True,
                   observacoes="Argilas de grés e vermelha em sacos de 15 kg. Entrega grátis acima de 300 kg."),
        Fornecedor(nome="Minérios SP", categoria="Matérias-primas", contato="Ana Paula", telefone="(11) 4002-2000",
                   site="@minerios.sp", prazo_entrega="5 dias úteis", ativo=True,
                   observacoes="Feldspato, sílica, caulim e óxidos. Pedido mínimo R$ 150."),
        Fornecedor(nome="Esmaltes Brasil", categoria="Esmaltes e óxidos", telefone="(11) 4002-3000",
                   site="esmaltesbrasil.exemplo", prazo_entrega="7 dias", ativo=True),
        Fornecedor(nome="Fornos Técnica", categoria="Fornos e manutenção", contato="Jorge", telefone="(11) 4002-4000",
                   ativo=True, observacoes="Manutenção de fornos elétricos, troca de resistências e termopares."),
    ])

    # ---------- precificação ----------
    argila_b = materiais["Argila branca (grés)"]
    esmalte_t = materiais["Esmalte transparente pronto"]
    embalagem = materiais["Papel de seda e caixas"]
    for prod, kg_argila, litros_esmalte, peso, horas, preco in (
        (produtos[0], "0.5", "0.04", "0.35", "0.5", None),
        (produtos[1], "1.2", "0.08", "0.9", "0.75", "120"),
    ):
        prec = Precificacao(nome=prod.nome, produto=prod, peso_kg=D(peso), custo_queima_kg=D("3.20"), queimas=2,
                            horas=D(horas), valor_hora=D("40"), outros_custos=D("0"), custo_fixo=D("6.50"),
                            perda_pct=D("10"), margem_pct=D("30"), taxa_pct=D("4"),
                            preco_final=D(preco) if preco else None)
        prec.itens = [ItemPrecificacao(material=m, descricao=m.nome, unidade=m.unidade, quantidade=D(q),
                                       custo_unitario=m.custo_unitario)
                      for m, q in ((argila_b, kg_argila), (esmalte_t, litros_esmalte), (embalagem, "1"))]
        db.session.add(prec)

    # ---------- orçamentos ----------
    o1 = Orcamento(cliente=clientes[0], data=hoje - timedelta(days=3), validade=hoje + timedelta(days=12),
                   status="Aberto", prazo_entrega="30 dias após a aprovação",
                   condicoes="50% na aprovação e 50% na entrega.\nEntrega em São Paulo inclusa.")
    o1.itens = [ItemOrcamento(produto=produtos[0], descricao="Caneca esmaltada 300 ml com logo do café",
                              quantidade=40, preco_unitario=D("78")),
                ItemOrcamento(descricao="Pires personalizado (sob encomenda)", quantidade=40, preco_unitario=D("35"))]
    o2 = Orcamento(nome_cliente="Marcos Vieira", contato="(11) 95555-4004", data=hoje - timedelta(days=10),
                   validade=hoje + timedelta(days=5), status="Aprovado", desconto=D("20"),
                   condicoes="Pagamento na retirada (Pix ou cartão).")
    o2.itens = [ItemOrcamento(produto=produtos[1], descricao=produtos[1].nome, quantidade=6, preco_unitario=D("120")),
                ItemOrcamento(produto=produtos[2], descricao=produtos[2].nome, quantidade=6, preco_unitario=D("95"))]
    o3 = Orcamento(cliente=clientes[2], data=hoje - timedelta(days=40), validade=hoje - timedelta(days=25),
                   status="Recusado", observacoes="Achou caro; voltar a oferecer no fim do ano.")
    o3.itens = [ItemOrcamento(produto=produtos[5], descricao=produtos[5].nome, quantidade=10, preco_unitario=D("210"))]
    db.session.add_all([o1, o2, o3])

    db.session.commit()
    return "dados-exemplo: sistema preenchido com dados de demonstração."
