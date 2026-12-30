# Painel central da Vale

O Domus Argillae aparece no painel `painel-administrativo.valesolucoestec.com.br` (projeto
`valeDesenvolvimento-painelAdministrativo`). O painel vê os números gerais e a lista de ateliês, e pode
bloquear ou reativar um ateliê. Ele **não** acessa o banco: só chama a API de `app/painel_api.py`.

## Ligar

1. Gere uma chave: `python -c "import secrets; print(secrets.token_urlsafe(48))"`
2. Aqui (Render do Domus ou `.env`): `PAINEL_CENTRAL_CHAVE=<chave>`
3. No painel: `CHAVE_DOMUS_ARGILLAE=<a mesma chave>`

Sem `PAINEL_CENTRAL_CHAVE` (ou com menos de 32 caracteres) a API fica desligada e responde 404.

## Rotas (todas exigem assinatura HMAC com horário; detalhes em docs/INTEGRAR_SISTEMA.md)

| Rota | O que faz |
|---|---|
| `GET /api/painel/status` | no ar, versão, banco ok |
| `GET /api/painel/numeros` | ateliês ativos/bloqueados/novos, usuários, alunos, vendas |
| `GET /api/painel/clientes` | ateliês com usuários, alunos e último acesso |
| `POST /api/painel/clientes/<id>/bloquear` | bloqueia o ateliê (os usuários saem na próxima tela) |
| `POST /api/painel/clientes/<id>/ativar` | reativa o ateliê |

Para trocar a chave, mude nos dois lados. Testes: `tests/test_painel_api.py`.
