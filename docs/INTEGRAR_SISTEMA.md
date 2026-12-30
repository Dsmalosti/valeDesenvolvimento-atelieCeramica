# Como ligar um sistema da Vale ao painel central

O painel **não acessa o banco** de nenhum sistema. Cada sistema expõe uma pequena API em `/api/painel/...`
e o painel só conversa com ela. Se o painel um dia vazar, quem pegar não ganha a senha de nenhum banco.

O Domus Argillae já tem essa API pronta (`app/painel_api.py`). Para a Academia, o Annymus ou outro sistema,
copie a ideia seguindo o contrato abaixo.

## 1. Chave

- Uma chave por sistema, com no mínimo 32 caracteres:
  `python -c "import secrets; print(secrets.token_urlsafe(48))"`
- No **painel**: variável `CHAVE_<IDENTIFICADOR>` (ex.: `CHAVE_DOMUS_ARGILLAE`, `CHAVE_ACADEMIA`).
- No **sistema**: variável `PAINEL_CENTRAL_CHAVE` com a **mesma** chave.
- Sem a variável no sistema, a API responde 404 (fica desligada).

## 2. Assinatura de cada chamada

A chave nunca viaja. Cada chamada leva dois cabeçalhos:

| Cabeçalho | Valor |
|---|---|
| `X-Painel-Data` | horário em segundos (unix). O sistema recusa se tiver mais de 5 minutos de diferença |
| `X-Painel-Assinatura` | HMAC-SHA256 da chave sobre `MÉTODO\ncaminho\ndata\ncorpo`, em hexadecimal |

`caminho` é o caminho com a query string, ex.: `/api/painel/clientes/3/bloquear`. O corpo hoje é vazio.

Conferência no sistema (Python):

```python
esperada = hmac.new(chave.encode(), f"{metodo}\n{caminho}\n{data}\n".encode() + corpo, hashlib.sha256).hexdigest()
ok = hmac.compare_digest(esperada, recebida) and abs(time.time() - int(data)) <= 300
```

Assinatura errada ou vencida → `401 {"ok": false, "erro": "..."}`.
As rotas da API ficam fora do login e do CSRF do sistema (o login delas é a assinatura).

## 3. Rotas

Todas respondem JSON com `Cache-Control: no-store`.

### `GET /api/painel/status`
```json
{"ok": true, "sistema": "Domus Argillae", "versao": "a1b2c3d", "banco": "ok", "horario": "2026-12-10T23:00:00Z"}
```
`banco` diferente de `"ok"` deixa a bolinha amarela no painel.

### `GET /api/painel/numeros`
Cartões livres: cada sistema escolhe o que mostrar.
```json
{"ok": true, "cartoes": [{"rotulo": "Ateliês ativos", "valor": 12}, {"rotulo": "Alunos ativos", "valor": 340}]}
```

### `GET /api/painel/clientes`
```json
{"ok": true, "rotulo_cliente": "Ateliê", "clientes": [
  {"id": 1, "nome": "Ateliê Azul", "ativo": true, "responsavel": "Ana", "email": "ana@...", "telefone": null,
   "criado_em": "2026-11-01T10:00", "detalhes": {"Usuários": 3, "Último acesso": "2026-12-09T18:30"}}
]}
```
`rotulo_cliente` é o nome da coluna (Ateliê, Academia, Loja...). `detalhes` vira colunas extras na tabela;
datas no formato ISO (`2026-12-09T18:30`, em UTC) aparecem no horário de Brasília.

### `POST /api/painel/clientes/<id>/bloquear` e `POST /api/painel/clientes/<id>/ativar`
```json
{"ok": true, "cliente": { ...mesmo formato de cima... }}
```
Bloquear deve impedir os usuários daquele cliente de usar o sistema (no Domus, eles saem na próxima tela).
Cliente inexistente → `404 {"ok": false, "erro": "Cliente não encontrado."}`.

## 4. Cadastrar no painel

Sistemas → **+ Novo sistema** → nome, endereço `https://...`, cor. A tela mostra o nome exato da variável
da chave. Quando os dois lados tiverem a chave, a bolinha do cartão fica verde.
