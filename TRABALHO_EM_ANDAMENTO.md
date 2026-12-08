# Trabalho em andamento: demo do Gerenciador Easy completo

Documento de passagem entre sessões. **Apagar antes de abrir o PR.**

## Objetivo
Transformar a demo pública (antes só Faturamento) numa versão reduzida do Gerenciador Easy inteiro:
interface PySide6 com as três automações (Faturamento, Cadastro de Multas com NIC, Despesa) sobre um
núcleo comum, widget flutuante, Pausar/Parar, histórico, tudo contra o portal fictício `portal_demo`.
**Nenhum código da empresa copiado**, nenhuma marca, URL, filial, banco ou dado real: só dados fictícios
(FrotaDemo, `example.invalid`). O repositório será renomeado para `gerenciador-easy-demo` no fim, pelo dono.

## Pronto (executado e testado: ver 'Automações e testes concluídos' abaixo)
- `gerenciador/nucleo/`: `fluxo.py` (FluxoBase, três desfechos: Erro / Verificar / Estado incerto),
  `planilha.py` (PerfilPlanilha, cópia de resultado), `diario.py` (histórico SQLite, chave `AUTOMACAO|AUTO`),
  `navegador.py` (NavegadorPortal: aba Multas fixa, aba temporária, grade lida pelo cabeçalho, política de
  popups: só texto exato recebe OK), `config.py`, `logs.py`, `texto.py`.
- `gerenciador/automacoes/base.py` (Ficha, Parametro, status_comuns) e `__init__.py` (catalogo/obter).
- `automacoes/faturamento/` (executor, fluxo, ficha, regras) e `automacoes/despesa/` (executor, fluxo, ficha).
- `gerenciador/controlador.py` (Controle pausar/continuar/parar entre registros, eventos, executar).
- `gerenciador/cli.py` (subcomandos: interface [padrão], demo, executar, conferir, historico, gerar-exemplos).
- `portal_demo/`: rotas de inclusão de multa, NIC e despesa; templates `multas.html`, `nova_multa.html`, `despesa.html`.
- `automacoes/cadastro/executor.py` escrito; **revisar `confirmar`**: `.mensagem-erro` depois do Incluir
  deve virar ERRO "Sistema recusou | <msg>" (o fluxo transforma em Verificar porque o efeito já passou);
  grade sem a linha exata/placa → `resultado: CADASTRO_INDETERMINADO` (estado incerto, fila para).
  Em `preencher`, a espera do campo Empresa deve parar assim que o alerta de placa aparecer (hoje espera 3 s).

## Falta
1. ~~**Cadastro**~~ **PRONTO** (`automacoes/cadastro/fluxo.py`, `ficha.py`): sem eles `automacoes/__init__.py` quebra.
   - Ficha: cabeçalho na linha 2 (fallback 1); colunas Placa, Série/AIT, Código do Enquadramento,
     Código do Órgão Autuador, Data da Infração, Hora da Infração (aceitar Hora/Horário/Horario);
     opcionais para NIC: Série/AIT Originário (também AIT Originário/Originária) e Valor da Infração.
     Parâmetro `pasta_aits` (tipo pasta). `ja_feito` = "Já cadastrada". Chave "CADASTRO".
   - Exemplo gera a planilha e PDFs fictícios (começando com `%PDF`) em `<pasta>/aits`.
   - Fluxo: PESQUISA_AIT → (NIC: PESQUISA_ORIGINARIA → ABRIR_NIC) | ABRIR_INCLUSAO → PREENCHER →
     ANEXAR (se houver PDF) → INCLUIR (ponto sem volta, `ctx["efeito"]="cadastro"`) → CONFIRMAR_CADASTRO.
     Enquadramento de 4 dígitos → Erro "Enquadramento sem desdobramento" antes do portal.
     PDF: procurar o AIT no nome com borda (AUTO-0201 ≠ AUTO-02010); dois PDFs → Verificar "Notificação Duplicada"
     antes do portal; nenhum → cadastra e grava "Cadastrada | Anexar Notificação".
   - Cenários do exemplo: 0201 novo com PDF → Cadastrada; 0202 sem PDF → Concluída "Anexar Notificação";
     0203 PDFs duplicados → Verificar; 0204 → Já cadastrada; 0205 órgão 999 → Erro "Falta Órgão Autuador";
     0206 placa fora da frota → Erro "Verificar Placa"; 0207 enquadramento 4 dígitos → Erro;
     0208 → Multa Cancelada (Verificar); 0209 NIC com originária 0210 → "NIC Cadastrada";
     0211 NIC sem originária → Verificar "Cadastrar Originária"; 0213 NIC com originária 0212 → Verificar
     "Originária com NIC". Órgão "100" tem de escolher "100 - DETRAN DEMO", nunca "100100 - …".
   - Despesa (já escrita), cenários: 0101 lança; 0102 Já lançada; 0103 Verificar Cadastro; 0104 Falta Órgão
     Autuador (Verificar, fila segue); 0105 nota fiscal → Concluída; 0106 número atrasado → reconfere → Concluída;
     0107 cancelada + ativa → Concluída; 0108 três casas decimais → Dados insuficientes.
2. ~~**Testes**~~ **PRONTOS** (`tests/`): ainda importam `faturamento.*`. Migrar para `gerenciador.*`; FluxoFaturamento com
   `ItemFila(linha, auto, dados)`; testes novos de diario (chaves), perfil de planilha, fluxos de Despesa e
   Cadastro com executores falsos; e2e (marcador `e2e`) das três automações contra o portal; smoke da
   interface offscreen (pular se PySide6 indisponível).
3. ~~**Interface**~~ **PRONTA (ver 'Interface concluída' abaixo)** (`gerenciador/interface/`): `app.py` com `abrir(pasta_saida, porta)`
   que sobe o portal (ver `cli.subir_portal`) e abre a janela: barra lateral escura, Visão Geral, uma página
   por automação (planilha, aba, parâmetros da ficha, tabela com caixas de seleção, Iniciar/Pausar/Parar,
   progresso, Abrir resultados), fila numa QThread consumindo os eventos do `controlador`; widget flutuante
   sempre por cima (progresso, Auto/etapa, contagens, Pausar/Continuar, Parar); `estilo.py`.
   Marca: "Gerenciador Easy · Demo" / FrotaDemo.
4. ~~Dependências e CI~~ **PRONTO**: `requirements.txt` (PySide6), `.github/workflows/testes.yml` (apt: libegl1 libgl1 libxkbcommon0
   libfontconfig1 libdbus-1-3; `QT_QPA_PLATFORM=offscreen`), `pytest.ini`.
5. README reescrito para o app inteiro (comandos `python -m gerenciador ...`), capturas do portal e da
   interface (`scripts/capturar_telas.py`), apagar este arquivo, abrir o PR para `main`.

## Interface concluída (sessão da interface)
- `gerenciador/interface/`: `app.py` (`abrir`, `criar_janela`, `fichas_disponiveis`: tolera ficha ausente no catálogo),
  `janela.py` (barra lateral, Visão Geral com histórico, uma página por ficha), `pagina.py` (planilha, aba, parâmetros,
  tabela com caixas, Iniciar/Pausar/Parar, progresso, Abrir resultados), `trabalhador.py` (QThread sobre `controlador.executar`),
  `flutuante.py` (sempre por cima, arrastável), `estilo.py`, `util.py`. Teste: `tests/test_interface.py` (offscreen, pula sem PySide6).
- Verificado offscreen com captura e com uma fila real da Despesa (portal local): Pausar/Continuar e fim de fila ok.
- Falta para outras sessões: `PySide6` em `requirements.txt` e no CI (item 4); `scripts/capturar_telas.py` pode usar
  `criar_janela(Config(...))` + `janela.grab().save(...)`.
- **Achado fora da minha pasta:** na fila real da Despesa, AUTO-0101 e AUTO-0102 terminaram "Erro | Falha de execução | Conferir
  estado antes de repetir" (esperado: lança / Já lançada). Provável problema no executor/fluxo da Despesa ou no portal; investigar
  com `python -m gerenciador demo --automacao despesa --visivel`.
- Cadastro ainda sem `ficha.py`: a janela mostra só Despesa e Faturamento até ele existir (o código já pega a ficha sozinho).

## Automações e testes concluídos (sessão das automações)
- `automacoes/cadastro/fluxo.py` e `ficha.py` escritos; `executor.py` revisado (recusa depois do Incluir → ERRO
  "Sistema recusou | …", que o fluxo transforma em Verificar; grade sem a linha exata/placa → `CADASTRO_INDETERMINADO`;
  espera da Empresa para assim que o alerta de placa aparece; Incluir espera a grade ou a recusa, não um tempo fixo).
- `python -m gerenciador demo --automacao todas` roda as três com todos os Status esperados acima (Cadastro 11 linhas,
  Despesa 8, Faturamento 17; `--incerto` para a fila no AUTO-0013 e a pendência bloqueia as outras automações).
- Corrigido no núcleo: `navegador.ler_grade` passava as colunas da grade na posição de `erro` (era a causa do
  "Falha de execução" na Despesa e no Faturamento que a sessão da interface viu); `diario` contava a primeira
  tentativa como 0.
- Testes: `conftest.py` (executor/destino falsos, portal numa porta livre), `test_nucleo.py` (histórico com chaves,
  planilha/perfil, fluxo base, catálogo e fichas), `test_fluxo_{faturamento,despesa,cadastro}.py`, `test_regras.py`,
  `test_ponta_a_ponta.py` (e2e das três, inclusive NIC, recusa concorrente no Incluir, Parar e páginas instáveis).
  116 testes passando localmente (~1min30 com os e2e); `pytest -m "not e2e"` roda em menos de 1 s.
- `requirements.txt` com PySide6, `pytest.ini` (`pythonpath = .`, marcador `e2e`), CI com as libs do Qt,
  `QT_QPA_PLATFORM=offscreen` e os e2e num passo separado.
- Falta só o item 5 (README, capturas, apagar este arquivo, PR).

## Regras
- Commits em português, no imperativo. Push só nesta branch (`claude/gerenciador-completo`); nunca na `main`;
  o PR é revisado e mesclado pelo dono.
- Antes de cada push: `git fetch origin claude/gerenciador-completo && git merge --no-edit FETCH_HEAD`
  (há mais de uma sessão trabalhando na branch, em pastas diferentes).
- Testes nunca acessam sistema real; só o portal fictício local.
- Ambiente sem a revisão de Chromium esperada pelo Playwright: usar `PLAYWRIGHT_BROWSERS_PATH` apontando para
  uma pasta com links `chromium-<rev>` e `chromium_headless_shell-<rev>` para `/opt/pw-browsers/*`.
- PySide6 precisa de `apt-get install -y libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3`.
