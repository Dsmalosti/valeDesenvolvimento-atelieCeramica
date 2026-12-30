# Segurança e LGPD: o básico

O sistema guarda dados pessoais de clientes e alunos (nome, telefone, e-mail, CPF). Pela LGPD, o ateliê e
quem fornece o sistema respondem por um vazamento. Esta é a lista do que já está protegido e do que depende de você.

## O que o sistema já faz

| Cuidado | Como está |
|---|---|
| Nenhuma chave no navegador | Chaves de IA, WhatsApp e a `SECRET_KEY` ficam só no servidor. Nada vai para o HTML ou o JavaScript (há teste conferindo). |
| `.env` fora do Git | Está no `.gitignore`; o repositório só tem o `.env.example`, sem valores reais. |
| Chaves na hospedagem | No Render, as variáveis ficam no painel do serviço (Environment). A `SECRET_KEY` é gerada pelo próprio Render. |
| Sistema não sobe sem chave forte | Em produção, com a `SECRET_KEY` padrão ou curta, o sistema se recusa a iniciar. |
| Cookies `HttpOnly` | O cookie de login e o de "manter conectado" não podem ser lidos por JavaScript; `SameSite=Lax`; só por HTTPS em produção. |
| Nada sensível no `localStorage` | Só preferências de tela (grupos do menu fechados, "esconder primeiros passos"). Nunca token, senha ou CPF. |
| Sessão que expira | Sem "Manter conectado", o login cai depois de 2 h parado (`MINUTOS_INATIVIDADE`) e some ao fechar o navegador. |
| Sair apaga tudo | O "Sair" limpa a sessão inteira; páginas com dados não ficam no cache, então o "voltar" do navegador não mostra nada. |
| Senha | Guardada com hash (nunca o texto); mínimo de 8 caracteres; 5 erros seguidos bloqueiam aquele e-mail por 15 min. |
| Cabeçalhos de proteção | CSP (só roda script do próprio sistema), anti-clickjacking, `nosniff`, `Referrer-Policy`, HSTS no HTTPS. |
| Formulários | Token CSRF em todo formulário; cada ateliê só enxerga os próprios dados. |
| Debug desligado no servidor | O Render roda com gunicorn; o modo debug só existe no `python run.py` do seu computador. |

## O que depende de você

1. **Nunca** coloque chave, senha ou token direto no código, nem em print/print de tela compartilhado.
2. Se uma chave vazar (foi parar no GitHub, num print...), **troque a chave no provedor** na hora. Apagar o arquivo não basta.
3. Use senha forte e diferente no seu usuário de dono do sistema.
4. Faça backup do banco (no Render pago, ative os backups do PostgreSQL).
5. Tenha uma **política de privacidade** dizendo quais dados o sistema guarda e para quê, e um contato para o titular
   pedir correção ou exclusão. Peça para um advogado revisar.
6. Dê a cada pessoa do ateliê o próprio usuário (perfil Equipe quando não precisa ver o financeiro).

## Variáveis ligadas à segurança

| Variável | Para quê |
|---|---|
| `SECRET_KEY` | Assina o cookie de login. Longa e aleatória. No Render: `generateValue: true`. |
| `COOKIE_SEGURO=1` | Cookies só por HTTPS (já liga sozinho no Render). |
| `MINUTOS_INATIVIDADE` | Tempo parado até sair sozinho (padrão 120; `0` desliga). |
| `FLASK_DEBUG=0` | Desliga o modo debug no `python run.py`. |
