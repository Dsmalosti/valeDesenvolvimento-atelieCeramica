# Assistente do ateliê (site e WhatsApp)

O assistente entende mensagens como "hoje vieram Ana e Marcos" ou "chegaram 20 kg de argila branca, paguei 190"
e faz a ação no sistema. Ele sempre mostra um resumo e só grava depois do **SIM**.

## O que ele faz

O catálogo completo, com os campos de cada ferramenta, fica no site em **Assistente → Ver tudo o que ele sabe fazer**
(`/assistente/ferramentas`).

| Área | Ferramenta | Tipo | Exemplo |
|---|---|---|---|
| Escola | `cadastrar_aluno` | ação | novo aluno José Silva, turma de terça 19h, mensalidade 280 dia 10 |
| Escola | `registrar_presenca` | ação | hoje vieram Ana, José e Marcos / a turma de terça veio toda |
| Escola | `presencas_do_dia` | consulta | quem veio ontem? |
| Escola | `receber_mensalidade` | ação | o José pagou a mensalidade no pix |
| Escola | `mensalidades_em_aberto` | consulta | quem está devendo? |
| Escola | `buscar_aluno` | consulta | ficha do José |
| Vendas | `lancar_venda` | ação | vendi 2 canecas grandes para a Marina no pix |
| Vendas | `vendas_do_periodo` | consulta | quanto vendi hoje? |
| Estoque | `entrada_estoque` | ação | chegaram 20 kg de argila branca, paguei 190 |
| Estoque | `saida_estoque` | ação | usei 2,5 kg de argila branca |
| Estoque | `consultar_estoque` | consulta | quanto tem de argila? |
| Estoque | `materiais_para_repor` | consulta | o que está acabando? |
| Financeiro (admin) | `lancar_despesa` | ação | conta de luz de 320, vence dia 15 |
| Financeiro (admin) | `resumo_financeiro` | consulta | como está o financeiro? |
| Financeiro (admin) | `contas_a_pagar` | consulta | quais contas tenho para pagar? |

- **Ações** mostram um resumo e só gravam depois do **SIM** (vale por 15 minutos). **Consultas** respondem na hora.
- Nomes parecidos ou com erro de digitação são encontrados; se houver mais de um, ele mostra uma lista numerada.
- Usuários da equipe não veem nem usam as ferramentas marcadas como admin.
- **Sem IA**, todas funcionam no modo simples, com frases diretas como as dos exemplos.

## Como está organizado

```
app/assistente/
  ferramentas/        o catálogo: um arquivo por área
    base.py           o que é uma ferramenta (nome, descrição, campos, tipo, só admin) e o registro
    escola.py  vendas.py  estoque.py  financeiro.py
  conversa.py         recebe a mensagem, cuida do SIM/NÃO/número e chama a IA ou as regras
  ia.py               provedores de IA (Claude e os compatíveis com OpenAI) com "tool use"
  regras.py           modo simples: entende frases diretas sem IA, para todas as ferramentas
  interpretador.py    regras de estoque (quantidades, unidades, valores) e SIM/NÃO/número
  materiais.py        achar pelo nome, converter unidades, formatar números
  datas.py            "hoje" no horário de Brasília, leitura de datas
  whatsapp.py         assinatura, leitura e envio de mensagens do WhatsApp
```

A IA recebe o catálogo de ferramentas, o histórico recente da conversa e a lista de alunos, turmas, peças e materiais.
Ela só escolhe a ferramenta e preenche os campos. Quem confere e grava é o código do sistema.

### Para criar uma ferramenta nova

1. No arquivo da área, escreva `preparar(dados, usuario)` (monta o resumo com `confirmar(...)`, ou pergunta com
   `mensagem(...)`/`escolher(...)`) e `executar(dados, usuario)` (grava e devolve o texto). Consultas só precisam de `executar`.
2. Registre com `registrar(Ferramenta(nome=..., titulo=..., descricao=..., campos=..., obrigatorios=..., tipo=..., so_admin=..., area=...))`.
3. Pronto: ela aparece para a IA e na tela do catálogo. Capriche na `descricao`: é por ela que a IA decide quando usar.
4. Para funcionar também no modo simples (sem IA), crie em `regras.py` uma função que reconheça a frase e devolva
   `("nome_da_ferramenta", {campos})`, e coloque-a na lista `RECONHECEDORES`.

## 1. Atualizar o banco

```
flask db upgrade
```

Cria as tabelas `assistente_mensagens` e `assistente_pendencias` e o campo WhatsApp do usuário. No Render isso já roda sozinho no deploy.

## 2. (Opcional) Ligar uma IA

**Sem IA** o assistente funciona no *modo simples* (`app/assistente/regras.py`): grátis, sem chave, entende
frases diretas para todas as ferramentas (ex.: "hoje vieram Ana e Marcos", "o José pagou a mensalidade no pix").

**Com IA** ele entende frases soltas ("o Zé começou hoje na turma de terça"). Escolha um provedor no `.env`:

```
IA_PROVEDOR=gemini        # claude | gemini | groq | openrouter | deepseek | ollama | openai
IA_CHAVE=sua-chave
IA_MODELO=                # opcional: vazio usa o padrão abaixo
```

| Provedor | Onde pegar a chave | Custo | Modelo padrão |
|---|---|---|---|
| `gemini` | aistudio.google.com → Get API key | plano grátis com limite diário, sem cartão | `gemini-flash-latest` |
| `groq` | console.groq.com → API Keys | plano grátis com limite diário, sem cartão | `openai/gpt-oss-120b` |
| `openrouter` | openrouter.ai → Keys | modelos terminados em `:free` são grátis (com limite) | obrigatório informar |
| `claude` | console.anthropic.com | pago (mínimo US$ 5; cerca de US$ 1 a cada mil mensagens) | `claude-haiku-5-5` |
| `deepseek` | platform.deepseek.com | pago (barato); dados processados na China | `deepseek-chat` |
| `ollama` | não precisa (roda no seu PC) | grátis; precisa de PC forte; não roda no Render grátis | `qwen3:8b` |
| `openai` | platform.openai.com | pago | obrigatório informar |

- Os nomes de modelos mudam com o tempo: se der erro de modelo, copie o nome exato do painel do provedor para `IA_MODELO`.
- Se a IA falhar (sem crédito, limite do plano grátis, fora do ar), o assistente usa o modo simples automaticamente.
- A tela do assistente mostra qual IA está ligada. Erros da IA aparecem no terminal do `flask run`.
- `ANTHROPIC_API_KEY` sozinha (configuração antiga) continua ligando o Claude.
- O assistente envia nomes de alunos e valores para o provedor escolhido. Confira os termos de uso de dados
  (planos grátis podem usar os dados para melhorar os modelos) e a LGPD antes de usar com dados reais.

## 3. (Opcional) Ligar o WhatsApp

Usa a **WhatsApp Cloud API**, oficial da Meta. Não use bibliotecas que conectam pelo WhatsApp Web: o número pode ser banido.

1. Em https://developers.facebook.com crie um app do tipo **Business** e adicione o produto **WhatsApp**.
   A Meta dá um número de teste; para usar o número do ateliê é preciso verificar a empresa.
2. Anote:
   - **Phone number ID** (em WhatsApp → API Setup) → `WHATSAPP_PHONE_NUMBER_ID`
   - **Token de acesso**. O temporário dura 24 h; para produção, crie um usuário do sistema no Business Manager com token permanente → `WHATSAPP_TOKEN`
   - **App secret** (em Configurações do app → Básico) → `WHATSAPP_APP_SECRET`
3. Invente uma senha qualquer → `WHATSAPP_VERIFY_TOKEN`.
4. Coloque as quatro variáveis no `.env` / Render e faça o deploy.
5. Em WhatsApp → Configuration → Webhook:
   - Callback URL: `https://SEU-SITE.onrender.com/whatsapp/webhook`
   - Verify token: o mesmo de `WHATSAPP_VERIFY_TOKEN`
   - Assine o campo **messages**.
6. Em **Usuários**, cadastre o WhatsApp de cada pessoa que vai usar o assistente (ex.: `(11) 98765-4321`).
   Mensagens de números não cadastrados são ignoradas.

Segurança: o webhook só aceita mensagens com a assinatura `X-Hub-Signature-256` correta (feita com o App secret).

### Regras e custos do WhatsApp (dezembro de 2026)

- Desde 15/01/2026 a Meta proíbe chatbots de IA "de uso geral" na API. Bots que atendem a operação da própria empresa,
  como este, são permitidos. Mantenha o assistente focado no ateliê.
- Desde 01/10/2026 as mensagens de serviço são cobradas a partir da 1.001ª no mês (as primeiras 1.000 por número são grátis).
- Render gratuito: o servidor "dorme" sem uso, então a primeira mensagem pode demorar a ser respondida, e o SQLite é apagado a cada deploy.
  Para uso real, use um plano pago ou um banco PostgreSQL externo.

## Para estudar

- Webhooks no Flask: receber POST, responder rápido, validar assinatura (HMAC).
- WhatsApp Cloud API: webhooks, envio de mensagens, janela de 24 horas, modelos de mensagem.
- API do Claude com "tool use": https://docs.claude.com/en/docs/agents-and-tools/tool-use/overview
- Próximos passos possíveis: áudio (transcrição), foto de nota fiscal, registrar vendas e presenças pelo assistente.
