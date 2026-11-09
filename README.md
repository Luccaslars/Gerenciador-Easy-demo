# Automação de Faturamento de Multas · Python + Playwright

[![testes](https://github.com/Luccaslars/faturamento-automation-demo/actions/workflows/testes.yml/badge.svg)](https://github.com/Luccaslars/faturamento-automation-demo/actions)

Versão pública de uma automação que roda **em produção** na locadora de veículos onde trabalho.
Ela pega uma fila de autos de infração (multas) numa planilha, descobre quem deve pagar cada
uma, emite a fatura no sistema web, gera e anexa o boleto, envia por e-mail e devolve o
resultado linha a linha.

> **Sobre esta versão:** o sistema web, os clientes, as placas e os valores são **fictícios**.
> O portal "FrotaDemo" incluído aqui imita os obstáculos do sistema real (popups, nova guia,
> formulários diferentes por tipo, instabilidade) para a automação poder ser executada por
> qualquer pessoa. A arquitetura, as regras de controle e as decisões de engenharia são as
> mesmas da versão em produção.

## Na vida real

| | |
|---|---|
| Volume de faturamento | **~2.000 a 3.000 itens/mês** |
| Execuções somando faturamento e despesas | **~5.000 a 7.000/mês** |
| Antes | Processo 100% manual, item a item |
| Evolução | Power Automate Desktop → arquitetura híbrida → **Python + Playwright** (versão atual, "Faturamento 4") |

Comecei como Auxiliar Administrativo fazendo esse processo à mão. Automatizei primeiro no
Power Automate Desktop e, conforme o volume e os casos especiais cresceram, reconstruí tudo em
Python + Playwright para ter controle de estado, testes e logs de verdade.

## Rodar em 1 comando

```bash
pip install -r requirements.txt
python -m playwright install chromium

python -m faturamento demo            # roda em segundo plano (headless)
python -m faturamento demo --visivel --lento 300   # abre o navegador para ver a automação trabalhando
```

O comando `demo` sobe o portal fictício, gera uma planilha com 13 autos e processa a fila.
Saída típica (o portal simula ~8% de falhas de rede):

```text
12:26:32 INFO    [AIT-90012] Item 12/13
12:26:32 WARNING [AIT-90012] Início da Fatura       Portal respondeu 'serviço indisponível'. — nova tentativa em 0.5s
12:26:36 INFO    [AIT-90012] CONCLUIDO: Faturado (PADRAO), boleto anexado e e-mail enviado.
12:26:36 INFO    [AIT-99999] Item 13/13
12:26:36 WARNING [AIT-99999] PENDENCIA: Auto AIT-99999 não localizado no portal — conferir o número na planilha.

────────────────────────────────────────────────────────────
 RESUMO DA EXECUÇÃO
────────────────────────────────────────────────────────────
  CONCLUIDO      8
  JA_FATURADO    1
  PENDENCIA      3
  ERRO           1
  TOTAL         13

  Duração: 25s  ·  Tempo manual estimado poupado: 48 min  (6 min/item)
```

Rode `demo` de novo na mesma pasta: os 8 concluídos são pulados (histórico em SQLite) e só o
item com **ERRO** é tentado de novo.

> O tempo poupado é uma estimativa: itens concluídos × minutos que o processo manual leva
> (parâmetro `minutos_manuais_por_item`).

## O fluxo

```mermaid
flowchart LR
    A[Planilha .xlsx] --> B[Pesquisar Auto<br/>abre em nova guia]
    B --> C[Ler Auto<br/>+ contratos do veículo]
    C --> D{Classificar<br/>Faturamento}
    D -- contrato corporativo --> E1[Formulário PADRÃO]
    D -- locação avulsa --> E2[Formulário AVULSO]
    D -- sem contrato / conflito --> P[PENDÊNCIA<br/>análise humana]
    E1 --> F[Gerar Boleto PDF]
    E2 --> F
    F --> G[Anexar Boleto]
    G --> H[Enviar E-mail]
    H --> R[(Gravar resultado<br/>planilha + SQLite)]
    P --> R
```

| Portal fictício | |
|---|---|
| ![Popup aleatório](docs/img/01-popup.png) | ![Auto e contratos](docs/img/02-auto-e-contratos.png) |
| ![Formulário padrão](docs/img/03-formulario-padrao.png) | ![Boleto](docs/img/04-boleto.png) |

## Cenários cobertos

| AIT | Situação | Resultado esperado |
|---|---|---|
| 90001, 90002, 90011… | Contrato corporativo vigente na data | **CONCLUIDO** – fatura PADRÃO |
| 90003 | Veículo trocou de cliente; infração no 2º contrato | **CONCLUIDO** – escolhe o contrato do período certo |
| 90012 | Infração no último dia do contrato | **CONCLUIDO** – limite inclusivo |
| 90004, 90005, 90007 | Locação avulsa (pessoa física) | **CONCLUIDO** – fatura AVULSA |
| 90008 | Já faturado no portal | **JA_FATURADO** – pulado sem erro |
| 90009 | Tentativa anterior terminou em erro | **CONCLUIDO** – pode ser repetido |
| 90006 | Nenhum contrato cobre a data | **PENDENCIA** |
| 90010 | Placa sem nenhum contrato | **PENDENCIA** |
| 99999 | AIT não existe | **PENDENCIA** |

## Decisões de engenharia

**Cada erro tem um tratamento.** A falha não é tratada sempre igual:

| Tipo | Exemplo | O que a automação faz |
|---|---|---|
| `ErroTransitorio` | 503, lentidão, timeout ao abrir uma página | Repete **a etapa** com espera crescente (0,5s → 1s → 2s) |
| `Pendencia` | Sem contrato vigente, AIT inexistente | Não repete: marca para análise humana |
| `JaFaturado` | Auto já cobrado | Pula, sem erro |
| `ErroAutomacao` | Portal recusou o formulário | Marca ERRO, salva print da tela, segue a fila |

**Não cobrar duas vezes.** Repetir um clique em "Salvar fatura" pode gerar cobrança duplicada.
Por isso:
- se o portal **já redirecionou** para `/faturas/FT-xxxx`, a fatura foi criada e o número é
  lido da URL, **mesmo que a tela de confirmação tenha falhado ao carregar**;
- se o envio fica sem resposta (timeout), o item vai para ERRO **sem** nova tentativa: não dá
  para saber se a fatura foi criada;
- só o 503 na própria URL do formulário (pedido recusado antes de ser processado) é repetido.

Esse bug apareceu de verdade durante o desenvolvimento desta demo e virou um teste: o
`test_portal_instavel_nao_duplica_fatura` roda a fila com **20% das requisições falhando** e
confere que nenhum auto tem duas faturas.

**Controle de estado.** Se uma etapa falha, as seguintes não rodam para aquele item: não se
anexa boleto de fatura que não existe. Depois de qualquer erro o navegador volta a um estado
conhecido (fecha a guia do auto, volta ao painel) para o próximo item não herdar o problema.

**Etapas que se reposicionam.** Cada etapa garante que está na tela certa antes de agir
(`_posicionar`). É isso que permite repetir uma etapa isolada depois de uma falha, sem
recomeçar o item do zero.

**Resultado linha a linha.** A planilha de saída é salva depois de **cada** item, e a original
nunca é alterada. Se a execução cair no meio, nada do que já foi feito se perde.

**Idempotência com SQLite.** O histórico registra cada item. Numa nova execução, itens
concluídos são pulados e itens com erro são tentados de novo.

**Popups em qualquer tela.** Um `locator_handler` registrado no contexto do navegador fecha o
comunicado sempre que ele aparece, inclusive nas guias novas, sem `if` espalhado pelo código.

**Seletores em um lugar só.** Todo clique e seletor fica em `portal.py` (Page Object). A regra
de negócio (`classificacao.py`) é uma função pura, testada sem navegador.

**Observabilidade.** Log em JSON Lines (um evento por linha, com `ait`, `etapa`, `tentativa`,
`duracao_s`), print da tela em todo ERRO e resumo no final.

## Estrutura

```text
faturamento/
├── cli.py              # comandos: demo, executar, gerar-planilha
├── pipeline.py         # etapas, retries, controle de estado, orquestração da fila
├── portal.py           # Page Object: todo o Playwright fica aqui
├── classificacao.py    # regra PADRÃO × AVULSO × pendência (função pura)
├── planilha.py         # leitura da fila e gravação linha a linha (openpyxl)
├── historico.py        # SQLite: idempotência e histórico de execuções
├── email_simulado.py   # monta o e-mail com o boleto anexado (.eml)
├── logs.py             # logs estruturados em JSON Lines
├── erros.py            # hierarquia de erros, que decide o tratamento
└── modelos.py          # dataclasses e enums
portal_demo/            # sistema web fictício (Flask) usado como alvo
tests/                  # regra de negócio, pipeline e ponta a ponta com navegador
```

## Saídas geradas (`saida/`)

| Arquivo | Conteúdo |
|---|---|
| `resultado_*.xlsx` | Cópia da planilha com Status, Mensagem, Tipo, Fatura e horário, colorida por status |
| `boletos/*.pdf` | Boletos gerados (marcados "documento sem valor") |
| `emails/*.eml` | E-mails prontos, com o boleto anexado (abrem no Outlook/Thunderbird) |
| `evidencias/*.png` | Print da tela de cada item com ERRO |
| `logs/*.jsonl` | Log estruturado da execução |
| `historico.sqlite3` | Histórico de todas as execuções |

## Testes

```bash
python -m pytest -v            # 15 testes, incluindo 2 ponta a ponta com navegador
python -m pytest -m "not e2e"  # só os rápidos (sem navegador)
```

## Da versão real para esta

| Produção | Esta demo |
|---|---|
| Sistema web real da operação | Portal Flask fictício com os mesmos tipos de obstáculo |
| Planilha operacional | Planilha gerada com 13 casos de teste |
| Envio real de e-mail | Arquivo `.eml` idêntico ao que seria enviado |
| Executado pelo **Gerenciador Easy**, app desktop que fiz para disparar e acompanhar as automações | Linha de comando |

## Próximos passos

- Retomar um item com erro **a partir da etapa que falhou** (o número da fatura já fica no histórico)
- Migrar a automação de **Despesas** para a mesma arquitetura e extrair um núcleo comum
- Painel web para acompanhar as execuções em tempo real
- Usar um LLM para pré-analisar as **pendências** e sugerir a resolução ao operador

---

**Luccas Augusto Ramos da Silva** · Análise e Desenvolvimento de Sistemas (Infnet) ·
[LinkedIn](https://www.linkedin.com/in/larsluccas)
