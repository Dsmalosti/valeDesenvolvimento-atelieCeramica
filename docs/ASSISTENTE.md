# Assistente do estoque (site e WhatsApp)

O assistente entende mensagens como "chegaram 20 kg de argila branca, paguei 190" e atualiza o estoque.
Ele sempre mostra um resumo e só grava depois do **SIM**. A confirmação vale por 15 minutos.

## O que ele faz hoje

| Mensagem | O que acontece |
|---|---|
| `chegaram 20 kg de argila branca, paguei 190` | entrada no estoque; com valor, admin também lança a compra em Despesas (paga hoje) |
| `comprei 2 sacos de 15 kg de argila, boleto de 240` | 30 kg de entrada; "boleto/a prazo" lança a despesa **a pagar** |
| `comprei 10 kg de feldspato a 9,50 o kg` | calcula o total (R$ 95,00) |
| `usei 500 g de óxido de cobalto` | baixa no estoque, convertendo g → kg |
| `argila branca +10` / `argila: -3` | entrada / saída rápida |
| `quanto tem de argila?` | mostra todos os materiais com "argila" no nome |
| `o que está acabando?` | materiais abaixo do mínimo |
| `estoque` | resumo do estoque |
| `sim` / `não` / `2` | confirma, cancela ou escolhe uma opção da lista |

- Material com nome parecido (ou com erro de digitação) é encontrado; se houver mais de um, ele pergunta qual.
- Material que não existe vira um cadastro novo (com tipo adivinhado pelo nome), depois do SIM.
- Usuários da equipe dão entrada e baixa, mas só administradores lançam compras em Despesas.

## Como está organizado

```
app/assistente/
  interpretador.py  entende o texto por regras (sem IA, de graça)
  ia.py             entende o texto com IA (Claude), se houver chave
  materiais.py      acha o material pelo nome, converte unidades, formata números
  acoes.py          monta o resumo para confirmação e grava no banco
  conversa.py       guarda o histórico e a pendência (SIM/NÃO) de cada usuário
  whatsapp.py       assinatura, leitura e envio de mensagens do WhatsApp
app/routes/assistente.py  tela /assistente e webhook /whatsapp/webhook
```

A IA só transforma o texto em dados (ação, material, quantidade, valor...). Quem confere e grava é o código do sistema.

## 1. Atualizar o banco

```
flask db upgrade
```

Cria as tabelas `assistente_mensagens` e `assistente_pendencias` e o campo WhatsApp do usuário. No Render isso já roda sozinho no deploy.

## 2. (Opcional) Ligar a IA

Sem chave, o assistente funciona por regras: entende frases diretas como as da tabela.
Com IA, entende frases mais soltas ("a Cerâmica Sul entregou aquelas duas caixas de argila vermelha de 15 quilos").

1. Crie uma chave em https://console.anthropic.com (é cobrada por uso; cada mensagem custa frações de centavo com o modelo Haiku).
2. No `.env` (ou nas variáveis do Render):
   ```
   ANTHROPIC_API_KEY=sk-ant-...
   ASSISTENTE_MODELO=claude-haiku-5-5
   ```
3. A tela do assistente passa a mostrar "Interpretação: IA (Claude)". Se a IA falhar, ele volta para as regras.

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
