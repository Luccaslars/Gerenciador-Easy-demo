# Guia de operação

O que fazer no dia a dia e quando algo sai do esperado. Vale para a demo e descreve o mesmo
procedimento da versão em produção; os comandos abaixo são os da demo.

## Rodar uma fila

1. Abra o app (`python -m gerenciador`) e escolha a automação no menu do alto.
2. Escolha a planilha (**Escolher**, `Ctrl+O` ou arraste o arquivo). A original nunca é alterada:
   o resultado vai para uma cópia em `saida/resultados/`. Se a planilha já foi usada, o app oferece
   continuar pela cópia que tem os resultados.
3. Confira as linhas **Manuais** (dados insuficientes): elas ficam fora da fila e o motivo aparece em
   **Resultado**.
4. Preencha os parâmetros com `*` (fornecedor da Despesa, pasta das notificações do Cadastro).
5. Clique em **Iniciar**, leia a confirmação (planilha, primeiros Autos, soma) e confirme. O widget flutuante acompanha a fila com o app minimizado.

**Pausar** e **Parar** agem entre dois registros: o registro em andamento termina antes. As linhas
não executadas continuam **Pendente** e podem rodar numa próxima fila.

## Ler o resultado

| Situação na tela | O que significa | O que fazer |
|---|---|---|
| **Concluída** | O sistema confirmou o lançamento, o cadastro ou a fatura | Nada |
| **Já lançada / Já cadastrada / Já faturado** | A pesquisa achou o trabalho já feito; nada foi alterado | Nada |
| **Erro** | Falhou **antes** de alterar o sistema (pesquisa, validação, recusa antes de salvar) | Corrigir o dado na planilha e rodar a linha de novo |
| **Verificar** | Pode ter tido efeito, ou o caso pede uma pessoa (Faturamento Manual, Notificação Duplicada, Multa Cancelada, Conexão Perdida) | Seguir a coluna **O que fazer**. Nunca repetir às cegas |
| **Confirmar Lançamento** | A despesa foi enviada e o número não apareceu | Conferir no sistema e marcar como **Resolvido** |
| **Manual** | A linha não tinha dados suficientes para entrar na fila | Fazer à mão ou completar a planilha |

A Visão Geral junta tudo na lista **Pendências**, com **Ver** para abrir a linha na tela da automação.

## Resolver as pendências

Na tela da automação, o filtro **Pendências** mostra as linhas em Erro, Verificar e Confirmar Lançamento, com
**O que fazer** em cada uma. O **Tipo** separa por motivo, para tratar juntas as que têm a mesma causa.

- **Repetir:** depois de corrigir a causa no sistema, marque as linhas e repita. Só rodam as que podem ser
  repetidas; as outras marcadas ficam de fora e a confirmação avisa. O resultado vai para uma cópia nova, que
  guarda o das linhas não repetidas. Dado errado **na planilha** se corrige na planilha, que é aberta de novo.
- **Resolvido:** para o que foi conferido ou feito à mão. A linha sai das Pendências e vai para **Resolvidas**;
  o Status na planilha não muda. **Desfazer** devolve a linha.

## Quando a fila para sozinha

A fila para inteira, de propósito, quando não dá para saber se uma ação aconteceu (estado incerto):
um clique com efeito seguido de erro, um e-mail sem confirmação, a grade sem a linha esperada depois
de incluir. Também para se o resultado não pôde ser gravado na planilha ou se o navegador não voltou
a um estado conhecido.

Enquanto houver uma pendência, **nenhuma fila nova começa**, em nenhuma automação. A faixa da tela
mostra qual Auto está pendente.

1. Abra o sistema e confira o Auto indicado: a multa foi lançada? A fatura existe? O e-mail saiu?
2. Se for preciso, conclua ou desfaça à mão no sistema.
3. Clique em **Liberar a fila**, na faixa da tela, e escreva o que foi visto. No terminal, o mesmo é:

   ```bash
   python -m gerenciador conferir AUTO-0013 "conferido no sistema: fatura existe, e-mail não saiu"
   ```

4. A fila volta a ficar liberada. Rode de novo só as linhas que ainda precisam: a pesquisa de cada
   automação evita duplicar o que já foi feito ("Já Faturado", "Já Cadastrada", "Já Lançada").

## Onde ficam os registros

| O quê | Onde | Para quê |
|---|---|---|
| Cópia da planilha com Status, Resultado e Detalhe | `saida/resultados/` | Resultado de cada linha; aba de resumo no fim |
| Log estruturado (JSON Lines) | `saida/logs/` | Investigar uma falha etapa por etapa |
| Diário SQLite | `saida/historico.sqlite3` | Auditoria, pendências e recuperação depois de uma queda |
| Boletos em PDF (Faturamento) | `saida/boletos/` | Anexo do e-mail ao cliente |

`python -m gerenciador historico` mostra as últimas tentativas gravadas no diário. A página
**Configurações e ajuda** mostra as pastas e o selo de integridade do histórico.

## Quando o sistema muda uma tela

Os seletores de cada tela ficam só no executor de cada automação
(`gerenciador/automacoes/<automação>/executor.py`). A grade é lida pelo **cabeçalho**, então uma
coluna nova ou fora de ordem não quebra a leitura; um cabeçalho renomeado, sim.

Sinais de que uma tela mudou: muitas linhas em **Erro** na mesma etapa, ou a fila parando na
preparação do portal. Nesse caso:

1. Pare as filas e veja no log qual etapa falhou.
2. Ajuste o seletor no executor e rode os testes (`python -m pytest`).
3. Rode uma fila pequena (`--limite 3`) antes de voltar ao volume normal.

## Problemas comuns

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| "Fila bloqueada: … aguarda conferência" | Pendência de uma execução anterior | Seguir **Quando a fila para sozinha** |
| Muitas linhas **Manual** | Planilha com coluna vazia ou valor inválido | Corrigir a planilha; o motivo está em **Resultado** |
| "Cabeçalho repetido" ou "Auto repetido na planilha" ao importar | Planilha com colunas ou linhas duplicadas | Corrigir a planilha; a importação não começa |
| A interface não abre no Linux | Faltam bibliotecas do Qt | `sudo apt install libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 libxcb-cursor0` |
