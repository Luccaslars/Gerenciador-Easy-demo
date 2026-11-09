# Automação de Faturamento de Multas · Python + Playwright

[![testes](https://github.com/Luccaslars/faturamento-automation-demo/actions/workflows/testes.yml/badge.svg)](https://github.com/Luccaslars/faturamento-automation-demo/actions)

Versão pública de uma automação que roda **em produção** na locadora de veículos onde trabalho
(o "Faturamento 4"). Ela recebe uma planilha de autos de infração, pesquisa cada um no sistema
web da locadora, decide se a multa é cobrada pelo contrato (**PADRÃO**) ou à parte (**AVULSO**),
acerta o lançamento no contrato, emite a fatura, gera, salva e finaliza o boleto, anexa e envia
por e-mail, e grava o resultado linha a linha.

> **Sobre esta versão:** o sistema web, as filiais, os bancos, os clientes e as placas são
> **fictícios**. O portal "FrotaDemo" incluído aqui reproduz as telas e os obstáculos do sistema
> real (grade de multas, Detalhes em outra aba, lançamento no contrato, faturamento por código de
> cliente, prévia do boleto, e-mail com anexo, popups, páginas que falham ao carregar) para
> qualquer pessoa poder executar a automação. **A sequência de etapas, as regras de classificação
> e as regras de segurança são as mesmas da versão em produção.**

## Na vida real

| | |
|---|---|
| Volume de faturamento | **~2.000 a 3.000 itens/mês** |
| Execuções somando faturamento e despesas | **~5.000 a 7.000/mês** |
| Antes | Processo 100% manual, item a item |
| Evolução | Power Automate Desktop → híbrido PAD + Python → **Python + Playwright** |
| Como roda hoje | Dentro do **Gerenciador Easy**, um app desktop (PySide6) que fiz para a equipe: seleciona a planilha, mostra a fila, executa com um widget de progresso (Pausar/Parar entre registros) e é distribuído como instalador com Chromium embutido |

Comecei como Auxiliar Administrativo fazendo esse processo à mão. Automatizei primeiro no
Power Automate Desktop e, conforme o volume e os casos especiais cresceram, reconstruí tudo em
Python + Playwright para ter controle de estado, testes e histórico.

## Rodar em 1 comando

```bash
pip install -r requirements.txt
python -m playwright install chromium

python -m faturamento demo                        # roda em segundo plano
python -m faturamento demo --visivel --lento 300  # abre o navegador para ver a automação trabalhando
```

O `demo` sobe o portal fictício, gera uma planilha com 14 linhas e processa a fila:

```text
12:50:24 INFO    [AUTO-0001] Concluída [PADRAO]: Boleto Gerado e Enviado
12:50:26 INFO    [AUTO-0002] Concluída [PADRAO]: Boleto Gerado e Enviado
12:50:27 INFO    [AUTO-0003] Concluída [AVULSO]: Boleto Gerado e Enviado
12:50:28 INFO    [AUTO-0004] Concluída [AVULSO]: Boleto Gerado e Enviado
12:50:31 INFO    [AUTO-0005] Concluída [AVULSO] (Registro Inexistente no PADRÃO → refeito como AVULSO): Boleto Gerado e Enviado
12:50:31 INFO    [AUTO-0006] Já faturado: Já Faturado
12:50:32 INFO    [AUTO-0007] Já faturado: Avulso Faturado em Lote
12:50:32 WARNING [AUTO-0008] PESQUISA               Erro: Boleto Titulo
12:50:32 WARNING [AUTO-0009] Verificar: Mais de um Resultado
12:50:32 WARNING [AUTO-0010] Verificar: Verificar Cadastro
12:50:32 WARNING [AUTO-0011] CLASSIFICACAO          Erro: Verificar Filial | NOVA-FILIAL
12:50:36 INFO    [AUTO-0012] Concluída [PADRAO]: Boleto Gerado e Enviado

 RESUMO DA EXECUÇÃO
  Concluída                6
  Já faturado              2
  Erro                     2
  Verificar                2
  Dados insuficientes      1
  Fazer manualmente        1
```

Para ver a regra mais importante, a de **parar quando não há certeza**:

```bash
python -m faturamento demo --incerto   # um Auto cujo envio de e-mail não confirma: a fila para
python -m faturamento demo             # recusada: há um Auto aguardando conferência
python -m faturamento conferir AUTO-0013 "conferido no sistema: e-mail não saiu"
python -m faturamento demo --incerto   # volta a rodar; AUTO-0013 fica bloqueado (Já processado)
```

## O fluxo

```mermaid
flowchart TD
    P[PREPARAÇÃO<br/>login e avisos] --> A[PESQUISA na grade de multas]
    A -- não encontrado / duplicado --> V[Verificar]
    A -- já faturado / faturado em lote --> J[Já faturado]
    A -- receita 'Título' --> E[Erro]
    A -- ok: filial, contrato, Lcto --> C{CLASSIFICAÇÃO<br/>por filial}
    C -- filial não mapeada --> E
    C -- com contrato --> PD[PADRÃO<br/>precisa do Lcto]
    C -- sem contrato / filial avulsa --> AV[AVULSO<br/>não pode ter Lcto]
    PD --> CT[CONTRATO<br/>lança o Lcto se faltar]
    AV --> CT2[CONTRATO<br/>cancela o Lcto se houver]
    CT --> F[FATURAMENTO<br/>por código do cliente]
    F -- Registro Inexistente --> R[Reclassifica como AVULSO] --> CT2
    CT2 --> FA[FATURAMENTO AVULSO<br/>taxa ou desconto]
    F --> B[GERAR BOLETO → SALVAR PDF → FINALIZAR]
    FA --> B
    B --> AN[ANEXO] --> EM[E-MAIL] --> G[(GRAVAR RESULTADO)]
```

| | |
|---|---|
| ![Grade de multas](docs/img/01-grade-multas.png) | ![Lcto no contrato](docs/img/02-lcto-contrato.png) |
| ![Faturamento padrão](docs/img/03-faturamento-padrao.png) | ![Prévia do boleto](docs/img/04-previa-boleto.png) |

## A regra de classificação

A grade de multas já informa se o Auto tem **contrato** e se a multa já foi **lançada no
contrato (Lcto)**. A regra combina isso com a configuração da **filial** do Auto
([`regras.py`](faturamento/regras.py), função pura, testada sem navegador):

| Situação | Tipo | O que fazer com o Lcto |
|---|---|---|
| Filial configurada como avulsa | AVULSO | cancelar se houver |
| Sem contrato | AVULSO | cancelar se houver |
| Com contrato | PADRÃO | lançar se faltar |
| PADRÃO deu "Registro Inexistente" | refaz como AVULSO | cancelar o que foi lançado |
| Filial fora da configuração | Erro "Verificar Filial" | – |

A filial também define filial de emissão, filial financeira, banco e se o avulso leva **taxa
administrativa** ou **desconto**.

## A regra de segurança: na dúvida, parar

Uma automação financeira que erra **em silêncio** é pior que nenhuma. Repetir uma ação às cegas
pode lançar a multa duas vezes no contrato, faturar duas vezes ou mandar dois e-mails ao cliente.
Por isso:

| Situação | O que acontece |
|---|---|
| Resultado conhecido (Verificar, Já faturado, erro de cadastro) | Grava a linha, **recupera o ambiente** (fecha abas, volta à grade) e segue a fila |
| Estado incerto: a ação pode ter acontecido mas não foi confirmada | Grava a linha e **para a fila inteira**. O Auto fica bloqueado até alguém conferir no sistema (`conferir`) |
| Exceção numa etapa que altera dados | Mesmo tratamento: não dá para saber o que aconteceu, então para |
| Ambiente não volta a um estado conhecido depois de um erro | Para a fila: o próximo item não pode herdar uma tela suja |
| Resultado não gravado na planilha | Para a fila |

**O que é repetido automaticamente:** só **abrir uma página** (até 3 vezes, esperando 1s e
depois 2s), porque abrir de novo não altera nada. Cliques que lançam, faturam, finalizam ou
enviam **nunca** são repetidos. Quando a tela não carrega depois de um desses cliques, a
automação **reabre a página só para conferir** se a ação aconteceu. Exemplo: o número da fatura
é lido da URL de destino, mesmo que a tela de confirmação falhe ao carregar.

**Diário em SQLite** ([`diario.py`](faturamento/diario.py)): o Auto é marcado `EM_ANDAMENTO`
**antes** de começar. Se o processo cair no meio, ele não é repetido sem conferência.

| Estado | Pode repetir? |
|---|---|
| `CONCLUIDO`, `JA_FATURADO` | não |
| `ERRO_REGISTRADO` (erro com estado conhecido) | **sim**, recomeça pela pesquisa, que devolve "Já Faturado" se o sistema já faturou |
| `EM_ANDAMENTO`, `RESULTADO_PENDENTE`, `RECUPERACAO_PENDENTE` | não, e **nenhuma fila nova começa** até a conferência |
| `RECUPERACAO_CONFIRMADA` | não |

O teste `test_paginas_instaveis_nao_duplicam_nada` roda a fila com 15% das páginas falhando ao
carregar e confere que nenhum Auto ficou com duas faturas ou dois e-mails.

## Planilha

- Colunas obrigatórias **Auto, Placa, Código, E-mail**, reconhecidas pelo nome e em qualquer
  posição (acentos, maiúsculas e pontuação ignorados: "Auto de Infração", "Código do Cliente"…).
- Coluna ausente, cabeçalho repetido ou Auto repetido **bloqueiam** a importação.
- Fórmula numa coluna de identificação **não é aceita**: a linha fica inválida.
- Linhas sem Auto/Placa válidos → **Dados insuficientes**. Sem Código/E-mail → **Fazer manualmente**.
- A original **nunca é alterada**. O resultado vai para uma cópia com as colunas **Status**,
  **Resultado** e **Detalhe** (as etapas percorridas), salva depois de **cada** linha.
- Status possíveis: Concluída, Erro, Já faturado, Já processado, Verificar e Pendente (não executada).

## Arquitetura

```text
faturamento/
├── fluxo.py          # sequência das etapas e regras de parada; não conhece navegador nem Excel
├── regras.py         # classificação PADRÃO × AVULSO × ação do Lcto (função pura)
├── portal.py         # executor das etapas no portal (Playwright): todo seletor fica aqui
├── planilha.py       # validação da entrada e gravação linha a linha (openpyxl)
├── diario.py         # SQLite: estados por Auto, bloqueios e pendências
├── controlador.py    # junta tudo numa execução e produz o resumo
├── cli.py            # demo, executar, conferir, gerar-planilha
├── logs.py           # log estruturado em JSON Lines
└── config.py
portal_demo/          # sistema web fictício (Flask) usado como alvo
tests/                # 35 testes: regras, fluxo, diário, planilha e ponta a ponta com navegador
```

O `fluxo.py` recebe o **executor** (quem faz cada etapa) e o **destino** (onde o resultado é
gravado) por injeção. Na produção o executor roda cada etapa como um script separado (herança
da migração do Power Automate Desktop, onde cada subfluxo virou um script). Aqui o executor é o
`portal.py`, e nos testes é um falso que devolve respostas prontas. A sequência e as regras de
parada são as mesmas nos três casos.

## Testes

```bash
python -m pytest -v            # 35 testes, incluindo 3 ponta a ponta com navegador
python -m pytest -m "not e2e"  # só os rápidos, sem navegador (< 1s)
```

## Da produção para esta demo

| Produção | Esta demo |
|---|---|
| Sistema web real da locadora | Portal Flask fictício com as mesmas telas essenciais |
| Configuração real por filial (filiais, bancos, contas) | Filiais e bancos inventados |
| Cada etapa roda como subprocesso, conectada a um Chromium persistente | Executor em processo único |
| App desktop com fila, widget flutuante, Pausar/Parar entre registros, atalho global, notificações, atualização assinada | Linha de comando |
| Envio pelo próprio sistema | Envio pelo portal fictício |

## Próximos passos

- Migrar a automação de **Despesas** para a mesma arquitetura, extraindo um núcleo comum
  (planilha, login e abas, pesquisa do Auto, popups)
- Criar do zero a automação de **Cadastro de Multas**
- Histórico compartilhado entre computadores (hoje é local: um lote roda em uma máquina por vez)
- Usar um LLM para pré-analisar as linhas em **Verificar** e sugerir a correção ao operador

---

**Luccas Augusto Ramos da Silva** · Análise e Desenvolvimento de Sistemas (Infnet) ·
[LinkedIn](https://www.linkedin.com/in/larsluccas)
