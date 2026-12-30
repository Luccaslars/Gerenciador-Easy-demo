# Gerenciador Easy · Demo pública · Python + Playwright + PySide6

[![testes](https://github.com/Luccaslars/Gerenciador-Easy-demo/actions/workflows/testes.yml/badge.svg)](https://github.com/Luccaslars/Gerenciador-Easy-demo/actions)
![cobertura](https://img.shields.io/badge/cobertura-85%25-brightgreen)
![lint](https://img.shields.io/badge/lint-ruff-blue)
![tipos](https://img.shields.io/badge/tipos-mypy-blue)

> **Em resumo:** eu era auxiliar administrativo e fazia à mão o processo de multas de uma locadora de veículos. Construí sozinho este app em Python + Playwright, com três automações (faturamento, cadastro de multas e lançamento de despesas) que hoje rodam **em produção** e cuidam de **~10 mil processos por mês**. Pela medição do setor, o trabalho que levava **~498 horas por mês** à mão passou a levar **~102 horas**: **~80% menos tempo**, ou cerca de **4.757 horas por ano**. Desde agosto de 2026 (o cadastro, desde novembro) foram **mais de 26 mil operações** processadas e **~1.180 horas** economizadas.

![Faturamento rodando sozinho no portal fictício](docs/img/demo-faturamento.gif)

Versão pública e reduzida do **Gerenciador Easy**, o app desktop que fiz para o setor de multas
da locadora de veículos onde trabalho. Ele reúne **três automações** que rodam **em produção**
sobre um núcleo comum: **Faturamento**, **Cadastro de Multas** (inclusive a NIC, cadastrada a
partir da multa originária) e **Lançamento de Despesa**. Cada uma lê uma planilha, trabalha linha
a linha num sistema web, decide o que fazer, grava o resultado e **para quando não há certeza**.

Esta demo acompanha a **versão 0.7.3** do Gerenciador Easy (a demo está em `0.7.3-demo`).

**O que há de novo em relação à demo 0.5.0:**

- **Tela nova**, escura, com o menu no alto e a coluna **Fila**, que mostra o caminho das linhas.
- **Pendências** com **O que fazer**, filtro por tipo e os botões **Repetir**, **Resolvido** e **Desfazer**.
- **Liberar a fila** pela tela depois de conferir um estado incerto, sem linha de comando.
- **Confirmação antes de iniciar**, com a planilha, os primeiros Autos e a soma dos valores.
- Planilha que já foi usada: o app oferece **continuar pela cópia** com os resultados.
- **Mais conferências antes de agir:** documentos e boleto anterior no Faturamento, cliente do avulso, placa e originária
  no Cadastro, e a primeira despesa de cada fila relida no sistema e comparada com a planilha.

> **Sobre esta versão:** o sistema web, as filiais, os bancos, os clientes e as placas são
> **fictícios**. O portal "FrotaDemo" incluído aqui reproduz as telas e os obstáculos do sistema
> real (grade de multas, Detalhes em outra aba, inclusão de multa e de NIC, lançamento de despesa,
> faturamento, prévia do boleto, e-mail com anexo, popups, páginas que falham ao carregar) para
> qualquer pessoa executar as automações. **O código foi reescrito para a demo: não há trecho,
> marca, URL, filial, banco ou dado real. A sequência de etapas, as regras de classificação e as
> barreiras de segurança seguem o desenho da versão em produção**, em escala reduzida.

| Visão Geral | Tela de uma automação (Despesa, fila pronta) |
|---|---|
| ![Visão Geral](docs/img/10-visao-geral.png) | ![Página da Despesa pronta para iniciar](docs/img/05-pagina-despesa-pronta.png) |
| **Despesa, depois da fila** | **Cadastro, depois da fila** |
| ![Página da Despesa com o resultado](docs/img/06-pagina-despesa-resultado.png) | ![Página do Cadastro](docs/img/09-pagina-cadastro-resultado.png) |

Pendências, com o que fazer em cada linha, **Repetir** e **Resolvido**:

![Pendências da Despesa](docs/img/13-pendencias.png)

Configurações e ajuda (versão, pastas, atalhos e segurança):

![Configurações e ajuda](docs/img/12-configuracoes-e-ajuda.png)

Widget flutuante, sempre por cima: compacto e expandido (com a fila em andamento) e no fim da fila:

| | | |
|---|---|---|
| ![Widget compacto](docs/img/07-widget-compacto.png) | ![Widget expandido](docs/img/08-widget-expandido.png) | ![Widget com a fila concluída](docs/img/11-widget-fila-concluida.png) |

## Na vida real

| | |
|---|---|
| Volume nas três automações | **~10 mil processos/mês** em média (cadastro, despesa e faturamento) |
| Tempo de trabalho | **~498 h/mês à mão → ~102 h/mês com a automação** (−79,5%, ≈ 4.757 h/ano a menos) |
| Ganho | **4,9x** mais rápido, **+388,8%** de capacidade produtiva |
| Resultado até agora | **+26 mil operações**, **≈ 1.180 h** economizadas |
| Antes | Processo 100% manual, item a item |
| Evolução | Power Automate Desktop → híbrido PAD + Python → **Python + Playwright** → app com três automações |
| Como roda hoje | App Windows (PySide6): escolhe a automação e a planilha, mostra a fila, executa com um widget flutuante (Pausar/Parar entre registros, atalho global) e usa o Google Chrome já instalado, com perfil dedicado |
| Distribuição | Pacote gerado no GitHub Actions (PyInstaller), instalado por usuário sem administrador, com pré-lançamento para homologação |
| Testes na produção | **mais de 4 mil testes automatizados**, nenhum acessa o sistema real |

Por automação, pela medição do setor (média mensal; base de 42 h por semana):

| Automação | Volume por mês | Tempo por item: à mão → automação | Horas por mês: à mão → automação | Redução | Em produção desde | Processado até agora |
|---|---|---|---|---|---|---|
| Cadastro | 3.000 multas | 2 min 30 s → 25 s | 125 h → 20 h 50 min | 83% | novembro de 2026 | 1.200+ multas |
| Despesa | 4.000 despesas | 2 min → 25 s | 133 h 20 min → 27 h 46 min | 79% | agosto de 2026 | 11 mil despesas |
| Faturamento | 3.200 faturas | 4 min 30 s → 1 min | 240 h → 53 h 20 min | 78% | agosto de 2026 | 15 mil faturas |
| **Total** | **10.200** | | **498 h 20 min → 101 h 57 min** | **79,5%** | | **+26 mil operações** |

No terminal (`python -m gerenciador demo`), o fim de cada fila mostra o tempo economizado com a mesma conta: (tempo à mão − tempo da
automação) × linhas concluídas.

Comecei como Auxiliar Administrativo fazendo esse processo à mão. Automatizei primeiro no
Power Automate Desktop e, conforme o volume e os casos especiais cresceram, reconstruí tudo em
Python + Playwright para ter controle de estado, testes e histórico. Depois que o Faturamento
estabilizou, extraí um núcleo comum e construí sobre ele o Cadastro de Multas e a Despesa.

## Como rodar

```bash
pip install -r requirements.txt          # versões testadas: Playwright, Flask, openpyxl, PySide6, pytest, ruff, mypy
python -m playwright install chromium

python -m gerenciador                    # abre a interface (sobe o portal fictício sozinho)
python -m gerenciador demo               # roda as três automações no terminal, uma depois da outra
python -m gerenciador demo --automacao despesa --visivel --lento 300   # vê o navegador trabalhando
```

No Linux, o Qt precisa de algumas bibliotecas: `libegl1 libgl1 libxkbcommon0 libfontconfig1
libdbus-1-3 libxcb-cursor0`. Sem tela, use `QT_QPA_PLATFORM=offscreen`.

| Comando | O que faz |
|---|---|
| `python -m gerenciador` (ou `interface`) | Abre a janela principal. `--saida PASTA`, `--porta N` |
| `python -m gerenciador demo` | Sobe o portal, gera as planilhas de exemplo e executa. `--automacao cadastro\|despesa\|faturamento\|todas`, `--visivel`, `--lento MS`, `--limite N`, `--instabilidade 0.05`, `--seed N`, `--incerto` |
| `python -m gerenciador executar planilha.xlsx --automacao despesa --param fornecedor="..."` | Executa uma planilha sua contra um portal já em execução (`--url`, `--aba`) |
| `python -m gerenciador conferir AUTO-0013 "observação"` | Registra que uma pendência foi conferida no sistema e libera a fila (o mesmo que **Liberar a fila** na tela) |
| `python -m gerenciador historico` | Mostra as últimas tentativas gravadas no diário |
| `python -m gerenciador gerar-exemplos dados/` | Gera as planilhas (e os PDFs fictícios) de exemplo de cada automação |
| `python -m portal_demo` | Sobe só o portal fictício, para abrir no navegador |

O resultado de cada execução fica na pasta de saída: uma **cópia** da planilha com as colunas
Status, Resultado e Detalhe, o log estruturado (JSON Lines) e o diário SQLite.

## A interface

![A interface rodando a fila da Despesa, com o widget flutuante, as Pendências e a Visão Geral no fim](docs/img/demo-interface.gif)

- **Menu no alto:** Visão Geral, uma tela por automação e Configurações. Um ponto ao lado do nome mostra
  fila em andamento (azul) ou bloqueio (vermelho).
- **Visão Geral:** um cartão por automação com os números da fila, a lista de **Pendências** (com o que
  fazer e **Ver**) e as **Últimas filas** (com atalho para a planilha de resultados).
- **Tela da automação:** números no alto; uma faixa que diz o que está acontecendo ou o que falta; filtros
  com contagem; **busca** por placa ou AIT; e a tabela com caixas de seleção, a coluna **Fila**, um botão de
  copiar em cada identificador e a **Situação**. O **?** ao lado da Situação abre a explicação da linha.
- **Erro e Verificar nunca se misturam:** Erro (vermelho) é falha sem efeito no sistema, que pode rodar
  de novo; Verificar (amarelo) pede conferência antes. Cada um tem o seu número e a sua cor.
- **Confirmação antes de iniciar:** planilha, parâmetro, primeiros Autos, soma dos valores e um aviso se há
  linhas marcadas que o filtro ou a busca está escondendo. O Enter cai em **Cancelar**.
- **Se as linhas marcadas mudaram no arquivo** depois de a planilha ser aberta, a fila não começa.
- **Pendências:** cada linha diz **O que fazer**. **Repetir** roda de novo só as linhas marcadas que podem
  repetir, numa cópia nova que guarda o resultado das outras. **Resolvido** tira da lista o que a pessoa já
  conferiu, com observação; **Desfazer** devolve. Se a linha rodar de novo, a marca some sozinha.
- **Liberar a fila:** depois de um estado incerto, a faixa mostra qual Auto conferir e pede uma observação do
  que foi visto. A tentativa continua no histórico.
- **Planilha já usada:** ao abrir de novo a mesma planilha, o app oferece continuar pela cópia com resultados.
- **Configurações e ajuda:** versão, pastas de resultados e do histórico (com o selo de integridade),
  fornecedores da Despesa (só a lista da demo), atalhos e as regras de segurança em resumo.
- **Widget flutuante**, sempre por cima e arrastável, compacto ou expandido: "4 de 9", estado colorido,
  "Auto · etapa" atuais, contagens, Pausar/Continuar, Parar e Abrir app. No fim da fila ficam só as
  contagens e o ✕.
- **Atalhos:** `Ctrl+O` escolhe a planilha, `Ctrl+F` busca na tabela, `F1` abre Configurações e ajuda
  e `Ctrl+Alt+P` pausa ou continua a fila (vale em qualquer janela do app, inclusive com o widget em foco).
- **Pausar e Parar agem entre dois registros.** Uma operação no sistema nunca fica pela metade
  por causa de um clique: o registro em andamento termina, e só então a fila pausa ou encerra. As
  linhas não executadas continuam **Pendente** e podem rodar depois.
- Só uma fila roda por vez; as outras telas ficam somente para consulta.

## As três automações e seus cenários

Cada exemplo gerado por `demo` traz casos pensados para exercitar um desfecho.

### Faturamento (20 linhas)

Pesquisa o Auto na grade de multas, decide se a multa é cobrada pelo contrato (**PADRÃO**) ou à
parte (**AVULSO**), confere os documentos anexados, acerta o lançamento no contrato (Lcto), emite a fatura, gera, salva e
finaliza o boleto, anexa e envia por e-mail.

| Auto | O que ele mostra |
|---|---|
| 0001 a 0004, 0012 | PADRÃO e AVULSO completos; 0002 lança o Lcto antes, 0004 é filial avulsa e cancela o Lcto |
| 0005 | PADRÃO sem cliente no faturamento: **Faturamento Manual**, nada é faturado nem desfeito |
| 0006, 0007 | **Já faturado** e avulso faturado em lote |
| 0008 | Receita "Título": Erro |
| 0009, 0010 | Mais de um resultado; cadastro a verificar |
| 0011 | Filial fora da configuração: Erro "Verificar Filial" |
| 0016 | O Auto aparece duas vezes na grade, uma delas **cancelada**: vale a linha ativa |
| 0017 | Só existe a linha cancelada: **Multa Cancelada** |
| 0018 | A **sessão expira** na pesquisa: grava Conexão Perdida, refaz o login e a fila segue |
| 0019 | Sem o documento da infração: **Falta Documento da Infração**, antes de tocar o contrato |
| 0020 | Já existe um boleto anexado: **Boleto anterior anexado**, nada é faturado |
| 0021 | O cliente que o sistema traz no avulso não é o esperado: **Cliente do Avulso Não Confirmado** |

A regra de classificação ([`regras.py`](gerenciador/automacoes/faturamento/regras.py), função
pura, testada sem navegador):

| Situação | Tipo | O que fazer com o Lcto |
|---|---|---|
| Filial configurada como avulsa | AVULSO | cancelar se houver |
| Sem contrato | AVULSO | cancelar se houver |
| Com contrato | PADRÃO | lançar se faltar |
| Filial fora da configuração | Erro "Verificar Filial" | – |

Não há plano B: um PADRÃO cujo cliente não aparece no faturamento vai para **Faturamento
Manual** (nada é faturado, nada é desfeito), em vez de virar AVULSO por conta própria.

| | |
|---|---|
| ![Grade de multas](docs/img/01-grade-multas.png) | ![Lcto no contrato](docs/img/02-lcto-contrato.png) |
| ![Faturamento padrão](docs/img/03-faturamento-padrao.png) | ![Prévia do boleto](docs/img/04-previa-boleto.png) |

### Cadastro de Multas (15 linhas, com PDFs fictícios)

![Cadastro de multa rodando sozinho no portal fictício](docs/img/demo-cadastro.gif)

Cadastra a multa (ou a **NIC**, a partir da multa originária), anexa a notificação em PDF e
confere na grade. Valida antes de tocar o portal: enquadramento de 4 dígitos e PDF duplicado.
O PDF é achado pelo Auto com borda de palavra (AUTO-0201 não casa com AUTO-02010), e um PDF que cita
dois Autos da planilha não serve para nenhum. Antes de dizer que a multa já existe, a placa é conferida.

| Auto | Resultado esperado |
|---|---|
| 0201 | Novo, com PDF: **Cadastrada** |
| 0202 | Sem PDF: **Concluída** "Cadastrada \| Anexar Notificação" |
| 0203 | Dois PDFs: **Verificar** "Notificação Duplicada" (antes de abrir o portal) |
| 0204 | Já existe: **Já cadastrada** |
| 0205 / 0206 | Órgão inexistente / placa fora da frota: **Erro** |
| 0207 | Enquadramento sem desdobramento: **Erro** |
| 0208 | Multa cancelada: **Verificar** |
| 0209 | NIC com originária 0210: **NIC Cadastrada** |
| 0211 | NIC sem originária: **Verificar** "Cadastrar Originária" |
| 0213 | NIC com originária 0212 que já tem NIC: **Verificar** "Originária com NIC" |
| 0214 | O Auto já existe com outra placa: **Verificar** "AIT cadastrado com outra placa" |
| 0215 | NIC cuja originária é de outro veículo: **Verificar** "Conferir Originária" |
| 0217 | Enquadramento sem valor no sistema: **Verificar**, nada é incluído |
| 0218 | O PDF cita dois Autos: **Verificar** "Notificação com mais de um AIT no nome" |

Se o portal recusa o cadastro *depois* do ponto sem volta, o resultado é Verificar (o efeito já
passou); se a grade não mostra a linha esperada depois de incluir, o estado é incerto e a fila para.

### Lançamento de Despesa (10 linhas)

![Lançamento de despesa rodando sozinho no portal fictício](docs/img/demo-despesa.gif)

Lança a despesa da multa paga e anota na planilha o número gerado pelo sistema. A primeira despesa
lançada em cada fila é reaberta e comparada com a planilha (fornecedor, vencimento e valor): se algo
estiver diferente, a fila para ali, e não depois de cem lançamentos errados.

| Auto | Resultado esperado |
|---|---|
| 0101 | Lança a despesa |
| 0102 | **Já lançada**, com o número, o fornecedor, o vencimento e o valor que estão no sistema |
| 0103 | **Verificar** "Verificar Cadastro" |
| 0104 | **Verificar** "Falta Órgão Autuador"; a fila segue |
| 0105 | Nota fiscal: **Concluída** |
| 0106 | Número atrasado no sistema: reconfere e fica **Concluída** |
| 0107 | Uma linha cancelada e uma ativa: vale a ativa, **Concluída** |
| 0108 | Valor com três casas decimais: **Dados insuficientes** |
| 0109 | Popup desconhecido antes do envio: **Verificar**, com o texto do aviso no Detalhe |
| 0110 | Enviada, mas o número nunca aparece: **Confirmar Lançamento**; a fila segue sem lançar de novo |

## Os três desfechos: na dúvida, parar

Uma automação financeira que erra **em silêncio** é pior que nenhuma. Repetir uma ação às cegas
pode lançar a multa duas vezes, faturar duas vezes ou mandar dois e-mails ao cliente. Toda falha
cai em um de três desfechos, definidos uma vez no fluxo base e iguais nas três automações:

| Desfecho | Quando | O que acontece |
|---|---|---|
| **Erro** | Nada foi alterado no sistema (pesquisa, validação, classificação, recusa antes de salvar) | Grava a linha, **recupera o ambiente** (fecha abas, volta à grade) e segue a fila. A linha pode rodar de novo |
| **Verificar** | O que aconteceu é conhecido, mas pede uma pessoa: Faturamento Manual, Notificação Duplicada, recusa depois do ponto sem volta, boleto ou anexo sem confirmação, Conexão Perdida | Grava a linha com o motivo, recupera o ambiente e segue. Nada é repetido sozinho; depois do ponto sem volta nunca vira Erro repetível |
| **Estado incerto** | A ação pode ter acontecido e não há como saber: exceção depois de um clique com efeito, e-mail sem confirmação, grade sem a linha esperada | Grava Verificar "Estado incerto \| etapa X" e **para a fila inteira** até alguém conferir no sistema (**Liberar a fila** na tela ou `conferir` no terminal) |

```mermaid
flowchart TD
    A[Linha da planilha] --> B{Falhou?}
    B -- não --> OK[Concluída<br/>ou Já feito]
    B -- sim --> C{Antes do<br/>ponto sem volta?}
    C -- sim --> E[Erro<br/>nada mudou no sistema]
    C -- não --> D{Dá para saber<br/>o que aconteceu?}
    D -- sim --> V[Verificar<br/>a conferir por uma pessoa]
    D -- não --> I[Estado incerto<br/>a fila inteira para]
    E --> R[Recupera o ambiente<br/>e segue a fila]
    V --> R
    I --> P[Nenhuma fila começa<br/>até alguém conferir]
```

O passo a passo de cada caso, inclusive como conferir uma pendência, está no
[guia de operação](docs/operacao.md).

```bash
python -m gerenciador demo --automacao faturamento --incerto  # um e-mail não confirma: a fila para
python -m gerenciador demo --automacao faturamento            # recusada: há um Auto aguardando conferência
python -m gerenciador conferir AUTO-0013 "conferido no sistema: e-mail não saiu"
python -m gerenciador demo --automacao faturamento            # volta a rodar
```

## As barreiras de segurança

- **Só abrir página é repetido** (até 3 vezes, esperando 1s e depois 2s), porque abrir de novo
  não altera nada. Cliques que lançam, cadastram, faturam, finalizam ou enviam **nunca** são
  repetidos. Se a tela não carrega depois de um deles, a automação **reabre a página só para
  conferir** se a ação aconteceu.
- **Ponto sem volta explícito:** cada fluxo marca o momento em que o efeito passa a existir.
  Antes dele, falha é Erro; depois, é Verificar ou estado incerto.
- **Ambiente conhecido:** se o ambiente não volta a um estado conhecido depois de uma falha, a fila
  para. Se o resultado não foi gravado na planilha, a fila para.
- **Diário em SQLite** (chave `AUTOMAÇÃO|AUTO`): o Auto é marcado `EM_ANDAMENTO` **antes** de
  começar; se o processo cair no meio, nenhuma fila nova começa sem conferência. Serve para
  auditoria e recuperação, não para proibir para sempre que um Auto rode de novo: quem impede
  duplicidade é a **pesquisa** de cada automação ("Já Faturado", "Já Cadastrada", "Já Lançada").

  | Estado | Pode rodar de novo? |
  |---|---|
  | `CONCLUIDO`, `ERRO_REGISTRADO`, `RECUPERACAO_CONFIRMADA` | **sim**, sempre recomeçando pela pesquisa |
  | `EM_ANDAMENTO`, `RESULTADO_PENDENTE`, `RECUPERACAO_PENDENTE` | não, e **nenhuma fila nova começa** até a conferência |

  Uma pendência numa automação bloqueia as outras também.
- **Política de popups:** só um popup com o texto exato esperado recebe OK; qualquer outro
  nunca é clicado às cegas: a linha vira Verificar com o texto do aviso.
- **A grade é lida pelo cabeçalho**, nunca por posição. Linhas canceladas não contam: uma ativa
  segue, duas viram "Mais de um Resultado", nenhuma vira "Multa Cancelada".
- **Sessão expirada no meio do lote:** a pesquisa só lê, então a queda grava "Conexão Perdida", refaz
  o login e a fila segue. Depois de uma etapa com efeito, a mesma queda segue a tabela dos desfechos.
- **A planilha original nunca é alterada.** O resultado vai para uma cópia, salva depois de
  **cada** linha. Fórmula numa coluna de identificação não é aceita; cabeçalho repetido ou Auto
  repetido (mesmo com hífen, ponto ou espaço diferente) bloqueiam a importação.

O teste `test_paginas_instaveis_nao_duplicam_nada` roda a fila com 15% das páginas falhando ao
carregar e confere que nenhum Auto ficou com duas faturas ou dois e-mails.

## Arquitetura: núcleo comum + fichas

```text
gerenciador/
├── __main__.py, cli.py       # python -m gerenciador: interface, demo, executar, conferir, historico, gerar-exemplos
├── controlador.py            # executa uma fila de qualquer ficha: histórico, eventos, Pausar/Parar, resumo
├── nucleo/                   # tudo o que as três automações compartilham
│   ├── fluxo.py              #   FluxoBase: etapas, ponto sem volta, os três desfechos, parada da fila
│   ├── planilha.py           #   PerfilPlanilha: validação da entrada e cópia de resultado (openpyxl)
│   ├── diario.py             #   histórico SQLite, chaves AUTOMAÇÃO|AUTO, pendências
│   ├── navegador.py          #   NavegadorPortal: abas, grade lida pelo cabeçalho, política de popups
│   └── config.py, logs.py, texto.py
├── automacoes/               # uma ficha por automação
│   ├── base.py               #   Ficha, Parametro, status comuns
│   ├── faturamento/          #   ficha.py, fluxo.py, executor.py, regras.py
│   ├── cadastro/             #   ficha.py, fluxo.py, executor.py
│   └── despesa/              #   ficha.py, fluxo.py, executor.py
└── interface/                # PySide6: janela, tela por ficha, tabela, diálogos, widget flutuante, QThread da fila
portal_demo/                  # sistema web fictício (Flask) usado como alvo
tests/                        # unitários, fluxos com executores falsos, interface offscreen e ponta a ponta
```

- O **fluxo** de cada automação recebe o **executor** (quem faz cada etapa) e o **destino** (onde o
  resultado é gravado) por injeção. Não conhece navegador nem Excel; nos testes o executor é um
  falso que devolve respostas prontas, e as regras de parada são as mesmas.
- A **ficha** declara o que cada automação tem de próprio: o perfil da planilha (colunas
  aceitas), os parâmetros da tela, as colunas da tabela, o texto do "já feito", a chave do
  histórico e o gerador da planilha de exemplo. Acrescentar uma automação é escrever uma ficha,
  um fluxo e um executor; interface, histórico, Pausar/Parar e linha de comando vêm prontos.
- Todo seletor do portal fica no executor. A interface só consome os **eventos** do controlador.

## Testes

```bash
python -m pytest                # suíte completa (156 testes, ~2 min por causa dos ponta a ponta)
python -m pytest -m "not e2e"   # só os rápidos, sem navegador (~20 s)
python -m pytest --cov          # com cobertura (85% do código)
ruff check .                    # lint
mypy                            # tipos (sem erros)
```

A suíte cobre as regras puras, os fluxos das três automações com executores falsos, o diário e a
planilha, a interface em modo offscreen (pulada se o PySide6 não estiver instalado) e execuções
**ponta a ponta** das três automações contra o portal local, inclusive NIC, recusa concorrente no
Incluir, Parar, Repetir pela interface e páginas instáveis. Nenhum teste acessa sistema real. No GitHub Actions, os testes
rodam com `QT_QPA_PLATFORM=offscreen`, os ponta a ponta em passo separado, e o lint (ruff) e os
tipos (mypy) num job próprio. A cobertura sai no resumo de cada execução do CI.

As capturas deste README são geradas por `python scripts/capturar_telas.py` (portal e interface; o GIF da interface usa o ffmpeg).

## Da produção para esta demo

| Produção | Esta demo |
|---|---|
| Sistema web real da locadora | Portal Flask fictício com as mesmas telas essenciais |
| Configuração real por filial (filiais, bancos, contas) | Filiais e bancos inventados |
| Cada etapa roda conectada ao Google Chrome instalado (perfil dedicado) | Executor em processo único com o Chromium do Playwright |
| App Windows com atalho global, notificações, atualização assinada | Interface PySide6 simples e linha de comando |
| Queda do sistema: espera até 10 min e refaz a preparação | Refaz o login até 3 vezes |
| Histórico com identidades protegidas por chave local | Histórico simples em SQLite |

## Próximos passos

- Histórico compartilhado entre computadores (hoje é local: um lote roda em uma máquina por vez)
- Trocar as pausas fixas que sobraram por esperas por condição
- Usar um LLM para pré-analisar as linhas em **Verificar** e sugerir a correção ao operador

---

**Luccas Augusto Ramos da Silva** · Análise e Desenvolvimento de Sistemas (Infnet) ·
[LinkedIn](https://www.linkedin.com/in/larsluccas)
