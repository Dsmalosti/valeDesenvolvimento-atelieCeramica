# Creare — sistema administrativo para ateliê de cerâmica

Sistema em Python/Flask para gerenciar um ateliê de cerâmica: vendas, clientes, catálogo, estoque,
fornadas (com custo por kg e por m³), receitas de esmaltes, alunos e professores.

## Como rodar (Windows)

```powershell
cd D:\DocDiogo\projetos\valeDesenvolvimento-atelieCeramica
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env

flask db init
flask db migrate -m "tabelas iniciais"
flask db upgrade

flask criar-admin      # cria o primeiro usuário administrador
flask run --debug
```

Acesse http://127.0.0.1:5000 e entre com o e-mail e a senha do administrador.

## Login e usuários

- Todas as páginas exigem login (Flask-Login). Só `/login` e os arquivos estáticos são públicos.
- Perfis: **Administrador** (acessa tudo, inclusive `/usuarios`) e **Equipe** (tudo menos usuários).
- O primeiro administrador é criado pelo terminal com `flask criar-admin`; os demais pela tela **Usuários**.
- Senhas guardadas com hash (werkzeug), mínimo de 8 caracteres. Cada usuário troca a própria em **Alterar senha**.
- O sistema não deixa ficar sem administrador ativo, nem o usuário desativar/excluir a si mesmo.
- Todo formulário POST leva um token CSRF (`{{ csrf_campo() }}`). Em formulários novos, use `m.botoes(...)`,
  que já inclui o token, ou coloque `{{ csrf_campo() }}` dentro do `<form>`.
- Em produção (HTTPS) coloque `COOKIE_SEGURO=1` e uma `SECRET_KEY` forte no `.env`.

Sem `DATABASE_URL` no `.env` o banco é um SQLite (`atelie.db`). Para usar PostgreSQL, preencha
`DATABASE_URL` no `.env` (já aceita o formato `postgres://` do Render).

## Visual

- Nome do sistema: `NOME_SISTEMA` no `.env` (padrão **Creare**). Aparece no menu, no login, no título das
  abas e no ícone do celular (o manifest é gerado em `/manifest.webmanifest`). Para trocar, mude só essa linha.

- Cores por tema (`TEMA` no `.env`), em `app/static/css/temas/`:
  - `verde-branco` (padrão): só Pine Green `#016030` e branco `#FDFDFD`, nos lugares do verde-dourado
    (menu verde, item ativo branco, botões e títulos verdes, login verde).
  - `pine`: Skeleton Cream `#FDFDFD`, Deep Black `#060606` e Pine Green `#016030`.
  - `verde-dourado`: as 3 cores do símbolo (verde `#011D16`, dourado `#C8A55A`, vermelho `#EA2F20`), o visual até
    30/11/2026. Cópia completa do projeto nesse estado: `D:\DocDiogo\projetos\backups-creatus\`.
  O `style.css` só usa as variáveis (`--primaria`, `--acao`, `--menu-fundo`...); um tema novo é só um arquivo novo
  em `temas/` com as mesmas variáveis (e o nome dele na lista de `app/__init__.py`).
- Tela de login (`templates/base_auth.html`): fundo verde com o símbolo e o nome em cima e o formulário num
  cartão branco no centro.
- Fontes iguais às do Annymus, hospedadas no projeto (`app/static/fonts`): Plus Jakarta Sans (texto) e
  Sora (títulos e números).
- Logo: pincel dourado sobre o verde, pintando com tinta vermelha (#EA2F20) que também molha a ponta das cerdas; na mesma construção da coroa do Annymus
  (figura apoiada numa barra). `img/favicon.svg` (com fundo, ícone da aba e do celular, PNGs e .ico gerados a
  partir dele) e `img/marca.svg` (só o desenho, usado no menu e no login).
- Menu lateral com ícones (`app/static/img/icones.svg`, o mesmo conjunto do Annymus) e grupos que abrem e
  fecham; o sistema lembra quais grupos você fechou.

## Estrutura

```
valeDesenvolvimento-atelieCeramica/
├── run.py                  # ponto de entrada (flask run)
├── config.py               # configurações (.env)
├── requirements.txt
├── app/
│   ├── __init__.py         # create_app()
│   ├── extensions.py       # db e migrate
│   ├── utils.py            # leitura de formulários + filtros (moeda, data_br, numero)
│   ├── models/             # tabelas do banco
│   │   ├── cliente.py
│   │   ├── produto.py      # catálogo
│   │   ├── material.py     # estoque de insumos
│   │   ├── pessoas.py      # Professor e Aluno
│   │   ├── forno.py        # Forno e Fornada (cálculo de custos)
│   │   ├── esmalte.py      # Esmalte e ingredientes
│   │   └── venda.py        # Venda e ItemVenda
│   ├── routes/             # um Blueprint por módulo (CRUD)
│   ├── services/
│   │   ├── vendas.py       # itens da venda + baixa/devolução de estoque
│   │   └── relatorios.py   # painel e relatório de vendas
│   ├── templates/          # HTML (Jinja) por módulo
│   └── static/css/style.css
```

## Módulos

| Módulo | Rota | O que faz |
|---|---|---|
| Painel | `/` | Vendas do mês, mensalidades previstas, próximas fornadas, materiais para repor |
| Vendas | `/vendas` | CRUD com vários produtos por venda; baixa o estoque do catálogo (devolve ao cancelar/excluir) |
| Orçamentos | `/orcamentos` | Propostas com peças do catálogo ou personalizadas, validade, condições e versão para imprimir/PDF; aprovado, vira venda (com baixa no estoque) |
| Relatório | `/vendas/relatorio` | Faturamento, ticket médio, por produto, por forma de pagamento e por dia |
| Clientes | `/clientes` | CRUD com busca |
| Catálogo | `/produtos` | CRUD com preço, custo, margem e estoque |
| Precificação | `/precificacao` | Custo real da peça (materiais do estoque, queima por kg das fornadas, mão de obra, perdas e parte dos gastos fixos) e preço sugerido pela margem e taxas; leva o preço para o catálogo |
| Estoque | `/estoque` | CRUD de materiais + entrada/saída rápida e alerta de estoque mínimo |
| Fornecedores | `/fornecedores` | Contatos, prazos, materiais e histórico de compras de cada fornecedor; sugere o nome nas compras e no estoque |
| Fornos | `/fornos` | CRUD com volume útil (m³) e potência |
| Fornadas | `/fornadas` | CRUD das queimas com custo total, custo por kg, custo por m³ e ocupação do forno |
| Queima de terceiros | `/queimas` | Peças de clientes/alunos cobradas por kg, m³ ou valor fixo, com custo real das fornadas como referência e margem |
| Esmaltes | `/esmaltes` | Receitas com ingredientes em % e calculadora de lote em gramas |
| Alunos | `/alunos` | CRUD com professor, turma, mensalidade e dia de vencimento |
| Mensalidades | `/mensalidades` | Gera as mensalidades do mês para todos os alunos ativos, registra pagamento/estorno, mostra atrasadas |
| Ficha do aluno | `/alunos/<id>` | Dados, mensalidades, consumos a receber e presenças do aluno em uma página |
| Chamada | `/presencas` | Marca quem veio na aula por data e turma; mostra quantas aulas cada aluno teve no mês |
| Consumos | `/consumos` | Argila, esmalte, queima etc. usados pelo aluno: baixa do estoque, a receber/pago, "receber tudo" |
| Professores | `/professores` | CRUD |
| Financeiro | `/financeiro` | Só admin. Receita por mês e por origem (gráfico + tabela), despesas por categoria, resultado, a receber e a pagar |
| Despesas | `/despesas` | Só admin. Contas a pagar/pagas por categoria; compra de material dá entrada no estoque; "Repetir" lança a conta no mês seguinte |

## Regras importantes

- Clientes, produtos, fornos e professores com registros vinculados não podem ser excluídos:
  o sistema pede para **desativar**.
- Venda com status **Cancelada** não mexe no estoque.
- Ao editar uma venda, o estoque antigo é devolvido e o novo é baixado.
- Custo da fornada = consumo (kWh) × preço do kWh + outros custos.
- Mensalidades: "Gerar mensalidades do mês" cria uma por aluno ativo com valor > 0, usando o valor e o dia de
  vencimento do cadastro do aluno (dia 31 em mês curto vira o último dia). Rodar de novo não duplica.
  Mudar o valor no cadastro do aluno só vale para as próximas gerações. Mensalidade paga só pode ser excluída
  depois de estornada; aluno com mensalidades, consumos ou presenças não pode ser excluído (desative).
- Consumos: escolhendo um material com "baixar do estoque" marcado, a quantidade sai do estoque; editar
  devolve a quantidade antiga e baixa a nova; excluir devolve. O valor cobrado vem preenchido com o custo
  do material, mas pode ser alterado. Sem material, serve para serviços (ex.: queima de peças).
- Queima de terceiros: o formulário mostra o custo médio por kg e por m³ das últimas 10 fornadas concluídas
  do mesmo tipo e a margem do preço digitado; sugere o último preço usado. Ligando a queima a uma fornada,
  a tela da fornada mostra a receita de terceiros e o custo real das peças. Cancelada vale R$ 0.
- Financeiro (regime de caixa): vendas "Paga" entram pela data da venda; mensalidades, consumos e queimas
  pela data de pagamento. O painel do administrador mostra o gráfico dos últimos 6 meses. Os gráficos são
  SVG gerados no próprio template (sem biblioteca externa), com cores testadas para daltonismo.
- Despesas: sem data de pagamento = a pagar. Resultado = recebido − despesas pagas no mês. Compra de material
  com "dar entrada no estoque" soma a quantidade e atualiza o custo do material (valor ÷ quantidade); editar
  acerta a diferença e excluir desfaz a entrada (bloqueado se o material já foi usado). Material que aparece
  em consumos ou compras não pode ser excluído.

## Deploy de demonstração no Render (gratuito)

O `render.yaml` cria tudo: banco PostgreSQL gratuito + serviço web gratuito (região Virginia).

1. Suba o projeto para um repositório no GitHub (o `.gitignore` já deixa de fora `venv`, `.env` e o banco).
2. No Render: **New > Blueprint**, escolha o repositório e preencha `ADMIN_EMAIL` e `ADMIN_SENHA` (mín. 8).
3. A cada início o serviço roda `flask db upgrade`, `flask garantir-admin` (cria o admin pelas variáveis, se não
   existir) e `flask dados-exemplo` (com `DADOS_EXEMPLO=1`, preenche dados fictícios só se o sistema estiver vazio).

Limites do plano gratuito: o serviço "dorme" após 15 min sem acesso (o primeiro acesso demora ~1 min), o
PostgreSQL gratuito expira em 30 dias e só pode haver um banco gratuito por conta. Para uso real, use planos pagos
(como no Annymus) e `DADOS_EXEMPLO=0`.

## Próximos passos sugeridos

- Deploy no Render (PostgreSQL, gunicorn, COOKIE_SEGURO)

