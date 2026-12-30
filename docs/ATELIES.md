# Vários ateliês no mesmo sistema

O Creare atende vários ateliês (clientes) num único sistema e num único banco.
Cada ateliê só vê os próprios alunos, vendas, estoque, financeiro, usuários e conversas do assistente.

## Perfis

| Perfil | O que faz |
|---|---|
| **Dono do sistema** | Cadastra os ateliês (tela **Ateliês**), entra em qualquer um para ajudar e cria o primeiro administrador de cada um. Não pertence a nenhum ateliê. |
| **Administrador** | Tudo dentro do próprio ateliê, inclusive Financeiro, Despesas e Usuários. |
| **Equipe** | O dia a dia do próprio ateliê (vendas, alunos, chamada, estoque...). |

O login é o mesmo para todos: o sistema sabe pelo usuário de qual ateliê ele é.
O WhatsApp do assistente também: o número de quem manda a mensagem diz o usuário, e o usuário diz o ateliê.

## Atualizando um banco que já existia

```
flask db upgrade
```

Os dados que já existiam vão para um primeiro ateliê, **"Meu ateliê"** (dá para renomear depois), e os usuários
existentes continuam entrando normalmente nele.

Para ter acesso à tela **Ateliês**, crie o dono do sistema (com outro e-mail):

```
flask criar-admin
```

ou transforme um usuário que já existe no dono do sistema:

```
flask tornar-dono --email seu@email.com
```

## Cadastrando um ateliê novo (cliente)

1. Entre como dono do sistema → **Ateliês** → **Novo ateliê**.
2. Informe o nome do ateliê e o **primeiro administrador** (nome, e-mail e senha).
3. Passe o e-mail e a senha para o cliente. Ele entra e cadastra a equipe em **Usuários**.

Também dá pelo terminal: `flask criar-atelie`.

Para **bloquear** um cliente (ex.: inadimplente): **Ateliês** → **Editar** → desmarque "Ateliê ativo".
Os usuários dele deixam de conseguir entrar; os dados continuam guardados.

## Render

- `ADMIN_EMAIL` / `ADMIN_SENHA` / `ADMIN_NOME` criam o **dono do sistema** no deploy (`flask garantir-admin`).
  Se esse e-mail já existia como administrador, ele passa a ser o dono do sistema.
- Com `DADOS_EXEMPLO=1`, o deploy cria o **"Ateliê Exemplo"** com dados fictícios (`flask dados-exemplo`).
  Entre como dono do sistema → Ateliês → Entrar.

## Como a separação funciona (para quem mexer no código)

- Toda tabela com dados de ateliê herda `AtelieMixin` (`app/models/base.py`), que cria a coluna `atelie_id`.
- `app/tenancy.py` faz duas coisas automaticamente, para **todas** as consultas do sistema:
  - filtra pelo ateliê atual (listas, somas, contagens, busca por id, update/delete em massa);
  - preenche o `atelie_id` de todo registro novo. Sem ateliê definido, a gravação é recusada.
- O ateliê atual é definido em `seguranca.py` a cada requisição, pelo usuário logado
  (ou pelo ateliê que o dono do sistema escolheu).
- **Tabela nova?** Herde `AtelieMixin` e crie a migração. Não precisa filtrar nada à mão.
- Comandos e scripts fora do site: use `with com_atelie(id):`.
- Telas do dono que precisam somar todos os ateliês: `with sem_filtro():`.
- A tabela de usuários **não** tem o filtro automático (o login procura o e-mail em todos os ateliês);
  as telas de Usuários filtram pelo ateliê atual explicitamente.

## Testes

```
python -m unittest discover -s tests -v
```

Criam um banco temporário (o `atelie.db` não é tocado) com dois ateliês e conferem, entre outras coisas:

- todas as telas abrem para cada perfil;
- um ateliê não vê, nem por busca, dados do outro;
- abrir, editar, excluir, pagar, receber... registros de outro ateliê pelo id dá 404, e nada muda;
- todos os formulários e ações gravam no ateliê certo;
- usuários, assistente e WhatsApp respeitam o ateliê;
- ateliê desativado não entra;
- a migração leva os dados antigos para o primeiro ateliê.

Rode os testes sempre que mexer no sistema.
