# Automação de Faturamento de Multas · Python + Playwright

[![testes](https://github.com/Luccaslars/faturamento-automation-demo/actions/workflows/testes.yml/badge.svg)](https://github.com/Luccaslars/faturamento-automation-demo/actions)

Versão pública do **Faturamento**, uma das três automações que rodam **em produção** no
**Gerenciador Easy**, o app desktop que fiz para o setor de multas da locadora de veículos onde
trabalho. O Faturamento recebe uma planilha de autos de infração, pesquisa cada um no sistema
web da locadora, decide se a multa é cobrada pelo contrato (**PADRÃO**) ou à parte (**AVULSO**),
acerta o lançamento no contrato, emite a fatura, gera, salva e finaliza o boleto, anexa e envia
por e-mail, e grava o resultado linha a linha.

Esta demo acompanha a **versão 0.5.0** do Gerenciador Easy (dezembro de 2026).

> **Sobre esta versão:** o sistema web, as filiais, os bancos, os clientes e as placas são
> **fictícios**. O portal "FrotaDemo" incluído aqui reproduz as telas e os obstáculos do sistema
> real (grade de multas, Detalhes em outra aba, lançamento no contrato, faturamento por código de
> cliente, prévia do boleto, e-mail com anexo, popups, páginas que falham ao carregar) para
> qualquer pessoa poder executar a automação. **A sequência de etapas, as regras de classificação
> e as regras de segurança são as mesmas da versão em produção**, em escala reduzida.

## Na vida real

| | |
|---|---|
| Volume de faturamento | **~2.000 a 3.000 itens/mês** |
| Execuções somando faturamento e despesas | **~5.000 a 7.000/mês** |
| Antes | Processo 100% manual, item a item |
| Evolução | Power Automate Desktop → híbrido PAD + Python → **Python + Playwright** → app com três automações |
| Automações em produção | **Faturamento**, **Cadastro de Multas** (inclusive a NIC, cadastrada a partir da multa originária) e **Lançamento de Despesa** |
| Como roda hoje | **Gerenciador Easy**, app Windows (PySide6): escolhe a automação e a planilha, mostra a fila, executa com um widget flutuante (Pausar/Parar entre registros, atalho global) e usa o Google Chrome já instalado, com perfil dedicado |
| Distribuição | Pacote gerado no GitHub Actions (PyInstaller), instalado por usuário sem administrador, com pré-lançamento para homologação antes de virar a versão oficial |
| Testes na produção | **~2.200 testes automatizados**, nenhum acessa o sistema real |

Comecei como Auxiliar Administrativo fazendo esse processo à mão. Automatizei primeiro no
Power Automate Desktop e, conforme o volume e os casos especiais cresceram, reconstruí tudo em
Python + Playwright para ter controle de estado, testes e histórico. Depois que o Faturamento
estabilizou, extraí um núcleo comum (planilha, histórico, login e abas, pesquisa do Auto,
popups, queda do sistema) e construí sobre ele o Cadastro de Multas e a Despesa.

## Rodar em 1 comando

```bash
pip install -r requirements.txt
python -m playwright install chromium

python -m faturamento demo                        # roda em segundo plano
python -m faturamento demo --visivel --lento 300  # abre o navegador para ver a automação trabalhando
```

O `demo` sobe o portal fictício, gera uma planilha com 17 linhas e processa a fila:

```text
22:32:31 INFO    [AUTO-0001] Concluída [PADRAO]: Boleto Gerado e Enviado
22:32:32 INFO    [AUTO-0002] Concluída [PADRAO]: Boleto Gerado e Enviado
22:32:32 INFO    [AUTO-0003] Concluída [AVULSO]: Boleto Gerado e Enviado
22:32:33 INFO    [AUTO-0004] Concluída [AVULSO]: Boleto Gerado e Enviado
22:32:33 WARNING [AUTO-0005] FATURAMENTO            Verificar [PADRAO]: Faturamento Manual | cliente sem registro no faturamento; nada faturado
22:32:34 INFO    [AUTO-0006] Já faturado: Já Faturado
22:32:34 INFO    [AUTO-0007] Já faturado: Avulso Faturado em Lote
22:32:34 WARNING [AUTO-0008] PESQUISA               Erro: Boleto Titulo
22:32:34 WARNING [AUTO-0009] Verificar: Mais de um Resultado
22:32:34 WARNING [AUTO-0010] Verificar: Verificar Cadastro
22:32:34 WARNING [AUTO-0011] CLASSIFICACAO          Erro: Verificar Filial | NOVA-FILIAL
22:32:35 INFO    [AUTO-0012] Concluída [PADRAO]: Boleto Gerado e Enviado
22:32:36 INFO    [AUTO-0016] Concluída [PADRAO]: Boleto Gerado e Enviado
22:32:36 WARNING [AUTO-0017] Verificar: Multa Cancelada
22:32:36 WARNING [AUTO-0018] Verificar: Conexão Perdida | etapa PESQUISA

 RESUMO DA EXECUÇÃO
  Concluída              6
  Verificar              5
  Já faturado            2
  Erro                   2
  Dados insuficientes    1
  Fazer manualmente      1
```

| Auto | O que ele mostra |
|---|---|
| 0001 a 0004, 0012 | PADRÃO e AVULSO completos; 0002 lança o Lcto antes, 0004 é filial avulsa e cancela o Lcto |
| 0005 | PADRÃO sem cliente no faturamento: **Faturamento Manual**, nada é faturado nem desfeito |
| 0016 | O Auto aparece duas vezes na grade, uma delas **cancelada**: vale a linha ativa |
| 0017 | Só existe a linha cancelada: **Multa Cancelada** |
| 0018 | A **sessão expira** na pesquisa: grava Conexão Perdida, refaz o login e a fila segue |

Para ver a regra mais importante, a de **parar quando não há certeza**:

```bash
python -m faturamento demo --incerto   # um Auto cujo envio de e-mail não confirma: a fila para
python -m faturamento demo             # recusada: há um Auto aguardando conferência
python -m faturamento conferir AUTO-0013 "conferido no sistema: e-mail não saiu"
python -m faturamento demo             # volta a rodar
```

## O fluxo

```mermaid
flowchart TD
    P[PREPARAÇÃO<br/>login e avisos] --> A[PESQUISA na grade de multas]
    A -- não encontrado / duplicado / só cancelada --> V[Verificar]
    A -- sessão expirada --> CP[Verificar: Conexão Perdida<br/>refaz o login e segue]
    A -- já faturado / faturado em lote --> J[Já faturado]
    A -- receita 'Título' --> E[Erro]
    A -- ok: filial, contrato, Lcto --> C{CLASSIFICAÇÃO<br/>por filial}
    C -- filial não mapeada --> E
    C -- com contrato --> PD[PADRÃO<br/>precisa do Lcto]
    C -- sem contrato / filial avulsa --> AV[AVULSO<br/>não pode ter Lcto]
    PD --> CT[CONTRATO<br/>lança o Lcto se faltar]
    AV --> CT2[CONTRATO<br/>cancela o Lcto se houver]
    CT -- Lcto não confirmado --> CN[Verificar: Contrato não confirmado]
    CT --> F[FATURAMENTO<br/>por código do cliente]
    F -- cliente sem registro /<br/>Auto fora da lista --> FM[Verificar: Faturamento Manual<br/>nada faturado]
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
| Filial fora da configuração | Erro "Verificar Filial" | – |

A filial também define filial de emissão, filial financeira, banco e se o avulso leva **taxa
administrativa** ou **desconto**.

**Sem plano B.** Até a 0.4.0, um PADRÃO cujo cliente não aparecia no faturamento era refeito
como AVULSO (cancelando o Lcto e faturando o motorista). Na operação real esse desvio mandava
para o avulso casos que precisavam de análise humana. Desde a 0.5.0 a linha vai para
**Faturamento Manual**: nada é faturado, nada é desfeito, e o Resultado diz o motivo e se o Lcto
foi lançado nesta linha.

**A grade é lida pelo cabeçalho.** Quando um cadastro é refeito, o mesmo Auto aparece duas vezes
na grade, com a linha antiga marcada como cancelada. Só as linhas não canceladas contam: uma
ativa segue normalmente, duas ativas viram "Mais de um Resultado" e nenhuma vira "Multa
Cancelada".

## A regra de segurança: na dúvida, parar

Uma automação financeira que erra **em silêncio** é pior que nenhuma. Repetir uma ação às cegas
pode lançar a multa duas vezes no contrato, faturar duas vezes ou mandar dois e-mails ao cliente.
Toda falha cai em um de três desfechos:

| Desfecho | Quando | O que acontece |
|---|---|---|
| **Erro** | Nada foi alterado no sistema (pesquisa, classificação, contrato recusado antes de salvar) | Grava a linha, **recupera o ambiente** (fecha abas, volta à grade) e segue a fila. A linha pode rodar de novo |
| **Verificar** | O que aconteceu é conhecido, mas pede uma pessoa: Faturamento Manual, Contrato não confirmado, fatura incluída com boleto ou anexo sem confirmação, Conexão Perdida | Grava a linha com o motivo, recupera o ambiente e segue. Nada é repetido sozinho; depois da fatura, nunca vira Erro repetível |
| **Estado incerto** | A ação pode ter acontecido e não há como saber: exceção depois de um clique com efeito, e-mail sem confirmação | Grava Verificar "Estado incerto \| etapa X" e **para a fila inteira** até alguém conferir no sistema (`conferir`) |

E duas regras que valem para qualquer desfecho: se o ambiente não volta a um estado conhecido
depois de uma falha, a fila para (o próximo item não pode herdar uma tela suja); e se o
resultado não foi gravado na planilha, a fila para.

**O que é repetido automaticamente:** só **abrir uma página** (até 3 vezes, esperando 1s e
depois 2s), porque abrir de novo não altera nada. Cliques que lançam, faturam, finalizam ou
enviam **nunca** são repetidos. Quando a tela não carrega depois de um desses cliques, a
automação **reabre a página só para conferir** se a ação aconteceu. Exemplo: o número da fatura
é lido da URL de destino, mesmo que a tela de confirmação falhe ao carregar.

**Sessão expirada no meio do lote**: a pesquisa só lê, então se o sistema cair ou a sessão
expirar nela, a linha grava "Conexão Perdida", a recuperação refaz o login e a fila segue. Na
produção a fila espera o sistema voltar por até 10 minutos (o operador pode Parar durante a
espera). Do contrato em diante, a mesma queda segue a tabela acima, porque a etapa pode ter
clicado.

**Diário em SQLite** ([`diario.py`](faturamento/diario.py)): serve para auditoria e recuperação,
não para proibir para sempre que um Auto rode de novo. O Auto é marcado `EM_ANDAMENTO`
**antes** de começar; se o processo cair no meio, nenhuma fila nova começa sem conferência.
Quem impede faturar duas vezes é a **pesquisa**, que devolve "Já Faturado" quando a fatura
existe. Assim uma planilha corrigida roda de novo sem apagar histórico, e cada tentativa fica
registrada.

| Estado | Pode rodar de novo? |
|---|---|
| `CONCLUIDO`, `JA_FATURADO`, `ERRO_REGISTRADO`, `RECUPERACAO_CONFIRMADA` | **sim**, sempre recomeçando pela pesquisa |
| `EM_ANDAMENTO`, `RESULTADO_PENDENTE`, `RECUPERACAO_PENDENTE` | não, e **nenhuma fila nova começa** até a conferência |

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
- Status possíveis: Concluída, Erro, Já faturado, Verificar e Pendente (não executada).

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
tests/                # 39 testes: regras, fluxo, diário, planilha e ponta a ponta com navegador
```

O `fluxo.py` recebe o **executor** (quem faz cada etapa) e o **destino** (onde o resultado é
gravado) por injeção. Na produção o executor roda cada etapa como um script separado (herança
da migração do Power Automate Desktop, onde cada subfluxo virou um script). Aqui o executor é o
`portal.py`, e nos testes é um falso que devolve respostas prontas. A sequência e as regras de
parada são as mesmas nos três casos.

Na produção o Gerenciador Easy tem mais camadas em volta disso:

| Camada | O que faz |
|---|---|
| Ficha por automação | Cada automação (Faturamento, Cadastro, Despesa) declara a planilha que aceita, as etapas, a tradução dos resultados e a chave do histórico |
| Controlador comum | Travas, pendências, manifesto da execução, Pausar/Parar entre registros e eventos para a interface e o widget |
| Núcleo comum | Planilha, histórico, fluxo base, popups, pesquisa do Auto pela grade, detalhes, envio de documentos e detecção de queda do sistema, usados pelas três automações |
| Executor base | Conexão com o Chrome, preparação, recuperação e espera pelo sistema compartilhadas pelo Cadastro e pela Despesa |

## Testes

```bash
python -m pytest -v            # 39 testes, incluindo 3 ponta a ponta com navegador
python -m pytest -m "not e2e"  # só os rápidos, sem navegador (< 1s)
```

## Da produção para esta demo

| Produção | Esta demo |
|---|---|
| Sistema web real da locadora | Portal Flask fictício com as mesmas telas essenciais |
| Configuração real por filial (filiais, bancos, contas) | Filiais e bancos inventados |
| Cada etapa do Faturamento roda como subprocesso, conectada ao Google Chrome instalado (perfil dedicado) | Executor em processo único com o Chromium do Playwright |
| Três automações (Faturamento, Cadastro de Multas, Despesa) sobre um núcleo comum | Só o Faturamento |
| App desktop com fila, widget flutuante, Pausar/Parar entre registros, atalho global, notificações, atualização assinada | Linha de comando |
| Queda do sistema: espera até 10 min e refaz a preparação | Refaz o login até 3 vezes |
| Histórico com identidades protegidas por chave local (não guarda Auto nem placa em claro) | Histórico simples em SQLite |
| Envio pelo próprio sistema | Envio pelo portal fictício |

## Próximos passos

- Telas de histórico e de pendências no app, para conferir uma recuperação sem abrir arquivos
- Histórico compartilhado entre computadores (hoje é local: um lote roda em uma máquina por vez)
- Trocar as pausas fixas que sobraram por esperas por condição, guiado pela medição de tempo por etapa
- Usar um LLM para pré-analisar as linhas em **Verificar** e sugerir a correção ao operador

---

**Luccas Augusto Ramos da Silva** · Análise e Desenvolvimento de Sistemas (Infnet) ·
[LinkedIn](https://www.linkedin.com/in/larsluccas)
