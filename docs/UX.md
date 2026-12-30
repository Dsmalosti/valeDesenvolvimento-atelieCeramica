# Leis de UX aplicadas no sistema

Inspirado no vídeo "20 leis de UX para o Claude melhorar suas interfaces". O que cada lei mudou aqui:

| Lei | O que diz | Onde está no sistema |
|---|---|---|
| **Hick** | Quanto mais opções, mais demora para decidir | Painel com só 4–5 **ações rápidas** (Nova venda, Chamada de hoje, Novo orçamento, Entrada no estoque, Lançar despesa); menu em grupos que podem ser recolhidos |
| **Fitts** | Alvo grande e perto é mais fácil de acertar | Links de ação nas tabelas, o "✕" de remover linha e as caixas de marcar ficaram maiores; no celular, tudo com pelo menos 44 px |
| **Fitts (distância)** | A ação principal deve estar perto de onde a pessoa está | Em formulários longos (orçamento, precificação, venda) o **Salvar fica fixo no rodapé da tela** |
| **Jakob** | As pessoas esperam que funcione como os outros sistemas que já usam | **Busca no topo do menu** com o atalho **Ctrl+K** (ou `/`), como em Notion, GitHub, Slack |
| **Proximidade** | O que está perto parece relacionado | Formulários divididos em blocos (precificação: materiais / queima e trabalho / custos e lucro; orçamento: cliente / itens / condições) |
| **Miller** | A memória curta guarda ~7 itens | Grupos do menu com no máximo 6 itens; ações rápidas com até 5; busca mostra até 8 por tipo |
| **Limiar de Doherty** | Resposta em menos de 0,4 s mantém a pessoa no fluxo | Ao clicar em salvar, o botão mostra **"Salvando…"** na hora |
| **Von Restorff** | O diferente é lembrado | **"Precisa de atenção"** no topo do painel, com cor por urgência (vermelho = atrasado, amarelo = vencendo) |
| **Posição serial** | Lembramos melhor o primeiro e o último | Painel e Assistente no começo do menu; usuário e sair sempre no fim |
| **Pico-final** | A experiência é lembrada pelo pico e pelo fim | Depois de salvar, a mensagem já oferece o **próximo passo** ("Registrar outra venda", "Fazer um orçamento para ele", "Calcular o preço certo desta peça"); painel mostra "Tudo em dia" quando não há pendência |
| **Zeigarnik** | Tarefa incompleta fica na cabeça | **Primeiros passos** com barra de progresso para ateliê novo; pendências ficam no painel até resolver |
| **Navalha de Occam** | Entre duas soluções, a mais simples | Ações rápidas no lugar de procurar no menu; uma busca para tudo em vez de uma por tela |
| **Tesler** | A complexidade tem que ir para algum lugar: melhor o sistema absorver | O sistema preenche sozinho: data de hoje, preço do catálogo, custo médio da queima por kg, gastos fixos do mês, validade do orçamento |
| **Postel** | Seja tolerante com o que recebe | Busca ignora acentos e maiúsculas ("jose" acha "José"), acha por pedaço do telefone e por "#12"; valores aceitam "1.234,56" |
| **Murphy** | Se algo pode dar errado, vai dar | **Clique duplo não salva duas vezes**; aviso antes de sair de um formulário sem salvar; "Tem certeza?" antes de excluir |
| **Semelhança** | Coisas parecidas parecem ter a mesma função | Mesmas cores para o mesmo significado em todo o sistema (verde = pago/ok, amarelo = pendente, vermelho = atrasado); botão principal sempre igual |

As leis 17 a 20 do vídeo não aparecem nele (o autor manda pelo direct).

## Onde fica no código

- `app/services/painel.py`: pendências, ações rápidas e primeiros passos
- `app/services/busca.py`: busca geral
- `app/static/js/ux.js`: Ctrl+K, "Salvando…", clique duplo e aviso de sair sem salvar
- `app/static/css/style.css`: bloco "Leis de UX"
- `app/utils.py`: `com_proximo_passo()` para mensagens com o próximo passo
