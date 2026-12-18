"""Interface offscreen (sem navegador): barra lateral, Visão Geral, tela da automação, widget flutuante e
Configurações e ajuda. Os eventos do controlador são simulados; nada toca o portal."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from gerenciador import __version__  # noqa: E402
from gerenciador.controlador import Controle, Evento, Resumo  # noqa: E402
from gerenciador.interface import historico, paleta  # noqa: E402
from gerenciador.interface import situacao as S  # noqa: E402
from gerenciador.interface.app import criar_janela, fichas_disponiveis  # noqa: E402
from gerenciador.interface.pagina import PAPEL_STATUS  # noqa: E402
from gerenciador.nucleo.config import Config  # noqa: E402
from gerenciador.nucleo.diario import Diario  # noqa: E402
from gerenciador.nucleo.fluxo import ResultadoLinha, ResultadoLote  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def janela(tmp_path, qapp):
    cfg = Config(pasta_saida=tmp_path / "saida")
    j = criar_janela(cfg, fichas_disponiveis())
    for p in j.paginas:
        p.pasta_exemplos = tmp_path / "dados"
        p.silencioso = True
    yield j
    j.flutuante.close()
    j.close()


def pagina(janela, chave):
    return next(p for p in janela.paginas if p.ficha.chave == chave)


class TrabalhadorFalso:
    """Faz a página se comportar como "fila rodando" sem abrir navegador."""

    def __init__(self):
        self.controle = Controle()

    def wait(self, *_):
        return True


def comecar(janela, p):
    """Simula o início de uma fila com as linhas selecionadas (o que `iniciar` faz, sem a QThread)."""
    sel = p.selecionadas()
    p.contagem.clear()
    p.feitas, p.total = 0, len(sel)
    for linha in sel:
        p._definir_status(p.linhas_tabela[linha], S.NA_FILA)
    p.trabalhador = TrabalhadorFalso()
    p._travar_caixas(True)
    p._mudou()
    janela._ao_iniciar(p)
    for e in (Evento("inicio", {"total": len(sel), "saida": "", "automacao": p.ficha.nome}),):
        p._ao_evento(e)
    return sorted(sel)


def resumo(p, motivo="FILA_CONCLUIDA", interrompido=False):
    return Resumo(p.ficha.nome, "", "", ResultadoLote((), interrompido, motivo), dict(p.contagem), 3.0)


# ---------------------------------------------------------------- paleta e textos
def test_paleta_tem_os_tons_com_contraste_legivel():
    for nome in ("informacao", "atencao", "erro", "sucesso", "neutro"):
        t = paleta.tom(nome)
        assert paleta.contraste(t.texto, t.fundo) >= 4.5, nome
    assert paleta.tom("desconhecido") == paleta.TONS["neutro"]


def test_textos_legiveis_no_lugar_dos_codigos():
    assert S.texto_legivel("FILA_CONCLUIDA") == "Fila concluída"
    assert S.texto_legivel("PARADA_SOLICITADA") == "Fila parada"
    assert S.texto_legivel("ALGO_NOVO_AQUI") == "Algo novo aqui"
    assert S.texto_legivel("Já tem espaço") == "Já tem espaço"
    assert S.mensagem_legivel("Fila interrompida: RETORNO_INVALIDO") == "Fila interrompida: Retorno inválido"
    assert S.nome_etapa("PESQUISA") == "Pesquisando o Auto" and S.nome_etapa("ETAPA_NOVA") == "Etapa nova"
    assert S.rotulo_da_situacao("Fazer manualmente") == S.rotulo_da_situacao("Dados insuficientes") == "Manual"
    assert S.rotulo_da_situacao("Verificar") == "A conferir" and S.rotulo_da_situacao("Concluída") == "Concluída"
    assert S.plural(1, "linha", "linhas") == "1 linha" and S.plural(0, "linha", "linhas") == "0 linhas"
    assert S.fim_da_fila("FILA_CONCLUIDA", False) == ("Fila concluída", "sucesso")
    assert S.fim_da_fila("PARADA_SOLICITADA", True) == ("Fila parada", "neutro")
    assert S.fim_da_fila("RETORNO_INVALIDO", True) == ("Interrompida: confira antes de continuar", "erro")


# ---------------------------------------------------------------- janela e barra lateral
def test_barra_lateral_com_grupos_configuracoes_e_versao(janela):
    assert janela.windowTitle() == "Painel de Automações · Demo"
    assert janela.pilha.count() == len(janela.paginas) + 2   # Visão Geral + automações + Configurações
    nomes = [b.text() for b in janela.botoes]
    assert nomes == ["Visão Geral", *[p.ficha.nome for p in janela.paginas], "Configurações"]
    assert all(not b.icon().isNull() for b in janela.botoes)
    assert "Sobre" not in nomes and janela.versao.text() == f"Versão {__version__}"
    janela.ir_para(len(janela.botoes) - 1)
    assert janela.pilha.currentWidget() is janela.configuracoes


def test_f1_abre_configuracoes_e_ctrl_f_foca_a_busca(janela):
    p = janela.paginas[0]
    janela.show()
    janela.ir_para(1)
    janela.atalhos["Ctrl+F"].activated.emit()
    assert p.busca.hasFocus() or janela.focusWidget() is p.busca
    janela.atalhos["F1"].activated.emit()
    assert janela.pilha.currentWidget() is janela.configuracoes


# ---------------------------------------------------------------- tela da automação, antes da fila
def test_exemplo_carrega_linhas_filtros_e_botao_com_numero(janela):
    p = pagina(janela, "FATURAMENTO")
    assert p.situacao() == ("Sem planilha", "neutro") and not p.b_iniciar.isEnabled()
    p.usar_exemplo()
    sel = len(p.selecionadas())
    assert sel and p.b_iniciar.isEnabled() and p.b_iniciar.text() == f"Iniciar faturamento de {sel} linhas"
    assert p.situacao() == ("Pronta para iniciar", "sucesso") and p.selo.texto() == "Pronta para iniciar"
    assert "linhas importadas" in p.faixa.text() and p.faixa.tom == "informacao"
    assert p.filtros["todas"].text().split() == ["Todas", str(p.tabela.rowCount())]
    assert p.filtros["manuais"].isVisibleTo(p) and not p.filtros["conferir"].isVisibleTo(p)
    # um só: singular
    p.alternar_todas()
    assert not p.selecionadas() and p.b_selecao.text() == "Selecionar todas"
    from PySide6.QtCore import Qt
    p.tabela.item(p._aptas()[0], 0).setCheckState(Qt.CheckState.Checked)
    assert p.b_iniciar.text() == "Iniciar faturamento de 1 linha"


def test_situacao_manual_na_tela_e_status_real_guardado(janela):
    p = pagina(janela, "FATURAMENTO")
    p.usar_exemplo()
    manuais = [i for i in range(p.tabela.rowCount()) if p.tabela.item(i, p.col_situacao).text() == "Manual"]
    assert manuais
    assert {p.tabela.item(i, p.col_situacao).data(PAPEL_STATUS) for i in manuais} <= set(S.SITUACOES_MANUAIS)
    p.filtrar("manuais")
    visiveis = [i for i in range(p.tabela.rowCount()) if not p.tabela.isRowHidden(i)]
    assert visiveis == manuais


def test_busca_por_identificador(janela):
    p = pagina(janela, "DESPESA")
    p.usar_exemplo()
    assert p.busca.placeholderText() == "Buscar AIT ou placa"
    alvo = p.tabela.item(2, 1).text()
    p.busca.setText(alvo)
    visiveis = [i for i in range(p.tabela.rowCount()) if not p.tabela.isRowHidden(i)]
    assert visiveis == [2]
    p.busca.clear()
    assert not any(p.tabela.isRowHidden(i) for i in range(p.tabela.rowCount()))


def test_identificadores_nunca_cortados_resultado_encolhe(janela, qapp):
    p = pagina(janela, "FATURAMENTO")
    janela.show()
    janela.ir_para(janela.paginas.index(p) + 1)
    p.usar_exemplo()
    janela.resize(900, 700)
    p.tabela.setFixedWidth(420)
    qapp.processEvents()
    h = p.tabela.horizontalHeader()
    fm = p.tabela.fontMetrics()
    for j, (chave, _) in enumerate(p.ficha.colunas_tabela, start=1):
        if chave in ("auto", "placa", "codigo"):
            maior = max(fm.horizontalAdvance(p.tabela.item(i, j).text()) for i in range(p.tabela.rowCount()))
            assert h.sectionSize(j) >= maior, chave
    assert h.sectionSize(p.col_resultado) <= h.sectionSize(p.col_situacao) + 200
    assert p.tabela.horizontalScrollBar().maximum() > 0   # sem espaço: rola na horizontal, não corta


def test_planilha_invalida_mostra_faixa_de_erro(janela, tmp_path):
    from openpyxl import Workbook
    ruim = tmp_path / "ruim.xlsx"
    wb = Workbook()
    wb.active.append(["nada", "util"])
    wb.save(ruim)
    p = janela.paginas[0]
    p.caminho.setText(str(ruim))
    p.carregar()
    assert "não pôde ser lida" in p.faixa.text() and p.faixa.tom == "erro" and p.tabela.rowCount() == 0


def test_falta_parametro_impede_iniciar(janela):
    p = pagina(janela, "CADASTRO")
    p.usar_exemplo()
    p._widgets_param["pasta_aits"].setText("")
    assert p.situacao() == ("Falta o parâmetro", "atencao") and not p.b_iniciar.isEnabled()


# ---------------------------------------------------------------- durante e depois da fila
def test_fila_rodando_destaca_linha_trava_caixas_e_atualiza_flutuante(janela):
    p = pagina(janela, "FATURAMENTO")
    p.usar_exemplo()
    linhas = comecar(janela, p)
    f = janela.flutuante
    assert p.momento() == "durante" and p.b_pausar.isVisibleTo(p) and not p.b_iniciar.isVisibleTo(p)
    assert all(not (p.tabela.item(i, 0).flags() & p.tabela.item(i, 0).flags().ItemIsUserCheckable)
               for i in range(p.tabela.rowCount()))
    assert janela.botoes[janela.paginas.index(p) + 1].ponto == "rodando"
    assert all(o.situacao()[0] == "Outra fila rodando" for o in janela.paginas if o is not p)
    i = p.linhas_tabela[linhas[0]]
    p._ao_evento(Evento("linha_inicio", {"auto": "A1", "linha": linhas[0], "indice": 1}))
    p._ao_evento(Evento("etapa", {"auto": "A1", "etapa": "PESQUISA"}))
    assert p.linha_ativa() == i and p.tabela.item(i, p.col_situacao).text() == "Faturando…"
    assert "A1 · Pesquisando o Auto" in p.faixa.text() and "PESQUISA" not in p.faixa.text()
    assert f.texto_estado() == "Executando" and f.detalhe.texto() == "A1 · Pesquisando o Auto"
    p._ao_evento(Evento("linha_fim", {"auto": "A1", "linha": linhas[0], "status": "Verificar",
                                      "resultado": "Faturamento Manual", "situacao": "VERIFICAR",
                                      "interromper": False}))
    assert p.linha_ativa() is None and p.tabela.item(i, p.col_situacao).text() == "A conferir"
    # A conferir não é Erro: conta à parte na tela, no widget e na pílula
    assert p.n_conferir.numero.text() == "1" and f._numeros["conferir"].text() == "1"
    assert p.n_erros.numero.text() == "0" and f._numeros["erros"].text() == "0"
    assert p.filtros["conferir"].isVisibleTo(p) and p.filtros["conferir"].text().split()[-1] == "1"
    assert p.filtros["erros"].text().split()[-1] == "0"

    # Pausar e Parar só pedem: quem atende, entre um registro e outro, é o controlador
    p.pausar()
    assert p.trabalhador.controle.pausado and f.texto_estado() == "Pausando após o registro atual…"
    assert p.b_pausar.text() == "Continuar" and p.selo.texto() == "Pausando…"
    p._ao_evento(Evento("pausado"))
    assert f.texto_estado() == "Pausado" and p.selo.texto() == "Pausado"
    janela.atalhos["Ctrl+Alt+P"].activated.emit()   # continua
    assert not p.trabalhador.controle.pausado and f.texto_estado() == "Executando"
    p.parar()
    assert p.trabalhador.controle.parada_pedida and f.texto_estado() == "Parando após o registro atual…"
    assert not p.b_parar.isEnabled() and not f.botao_pausa.isEnabled()

    p._ao_evento(Evento("fim", {"resumo": resumo(p, "PARADA_SOLICITADA", True)}))
    p.trabalhador = None
    p._ao_terminar()
    assert f.texto_estado() == "Fila parada" and f.detalhe.texto() == "0 concluídas · 0 erros · 1 a conferir"
    assert not f.i_pausa.isVisibleTo(f) and not f.i_parar.isVisibleTo(f) and f.i_fechar.isVisibleTo(f)
    assert "Execução encerrada: Fila parada." in p.faixa.text() and "PARADA_SOLICITADA" not in p.faixa.text()
    # as linhas que não rodaram voltam a ser prontas
    assert not [s for s in p.status_das_linhas() if s in (S.NA_FILA, "Faturando…")]
    assert p.momento() == "depois" and p.b_salvar.isVisibleTo(p) and not p.b_pausar.isVisibleTo(p)


def test_fila_concluida_e_interrompida_no_widget(janela):
    p = pagina(janela, "DESPESA")
    p.usar_exemplo()
    linhas = comecar(janela, p)
    f = janela.flutuante
    p._ao_evento(Evento("linha_inicio", {"auto": "A1", "linha": linhas[0], "indice": 1}))
    p._ao_evento(Evento("linha_fim", {"auto": "A1", "linha": linhas[0], "status": "Concluída", "resultado": "000123",
                                      "situacao": "PROCESSAR", "interromper": False}))
    p._ao_evento(Evento("fim", {"resumo": resumo(p)}))
    assert f.texto_estado() == "Fila concluída" and f.tom_estado == "sucesso"
    assert f.detalhe.texto() == "1 concluída · 0 erros"
    assert "Execução encerrada: Fila concluída." in p.faixa.text()
    p.trabalhador = None
    p._ao_terminar()

    # interrompida: o widget mantém o Auto e a etapa do momento
    p.usar_exemplo()
    linhas = comecar(janela, p)
    assert f.i_pausa.isVisibleTo(f)   # nova fila: os botões voltam
    p._ao_evento(Evento("linha_inicio", {"auto": "A2", "linha": linhas[0], "indice": 1}))
    p._ao_evento(Evento("etapa", {"auto": "A2", "etapa": "ALTERAR"}))
    p._ao_evento(Evento("linha_fim", {"auto": "A2", "linha": linhas[0], "status": "Verificar",
                                      "resultado": "Estado incerto", "situacao": "VERIFICAR", "interromper": True}))
    p._ao_evento(Evento("fim", {"resumo": resumo(p, "RETORNO_INVALIDO", True)}))
    assert f.texto_estado() == "Interrompida: confira antes de continuar" and f.tom_estado == "erro"
    assert f.detalhe.texto() == "A2 · Salvando a alteração"
    assert "Retorno inválido" in p.faixa.text() and "RETORNO_INVALIDO" not in p.faixa.text()


def test_ctrl_o_nao_troca_planilha_durante_a_fila(janela, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    p = janela.paginas[0]
    p.usar_exemplo()
    comecar(janela, p)
    janela.ir_para(1)
    chamado = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: chamado.append(1) or ("", ""))
    janela.atalhos["Ctrl+O"].activated.emit()
    assert not chamado and not p.b_trocar.isEnabled() and not p.b_exemplo.isEnabled()


# ---------------------------------------------------------------- histórico: bloqueio, Visão Geral e Configurações
def test_pendencia_bloqueia_a_proxima_fila_ate_conferir(janela):
    p = pagina(janela, "DESPESA")
    p.usar_exemplo()
    assert janela.configuracoes.selo_historico.texto() == "Sem registros"
    d = Diario(janela.cfg.banco, automacao="DESPESA")
    d.iniciar("TESTE_AUTO_001")   # ficou EM_ANDAMENTO: estado desconhecido
    d.fechar()
    janela.ir_para(0)
    assert p.situacao() == ("Bloqueada", "erro") and not p.b_iniciar.isEnabled()
    assert "conferir TESTE_AUTO_001" in p.faixa.text() and p.faixa.tom == "erro"
    assert janela.botoes[janela.paginas.index(p) + 1].ponto == "bloqueio"
    outra = pagina(janela, "FATURAMENTO")
    assert janela.botoes[janela.paginas.index(outra) + 1].ponto == ""   # vermelho só na automação da pendência
    assert outra.situacao()[0] == "Bloqueada"                           # mas a fila de qualquer uma não começa
    assert any(o[0] == "Bloqueio" and "TESTE_AUTO_001" in o[2] for o in janela.visao.ocorrencias())
    janela.ir_para(len(janela.botoes) - 1)
    assert janela.configuracoes.selo_historico.texto() == "Conferência pendente"

    d = Diario(janela.cfg.banco)
    d.confirmar_recuperacao("TESTE_AUTO_001", "conferido no portal")
    d.fechar()
    janela.ir_para(janela.paginas.index(p) + 1)
    assert p.situacao() == ("Pronta para iniciar", "sucesso") and p.b_iniciar.isEnabled()
    janela.ir_para(len(janela.botoes) - 1)
    assert janela.configuracoes.selo_historico.texto() == "Íntegro"


def test_visao_geral_cartoes_atencao_e_execucoes_recentes(janela):
    v = janela.visao
    assert len(v.cartoes) == len(janela.paginas)
    assert all(c.selo.texto() == "Sem planilha" for c in v.cartoes)
    d = Diario(janela.cfg.banco, automacao="DESPESA", execucao="20261216_100000")
    for k, situacao in enumerate(("PROCESSAR", "PROCESSAR", "ERRO", "VERIFICAR", "MULTA_CANCELADA"), start=1):
        d.iniciar(f"TESTE_AUTO_00{k}")
        d.concluir(ResultadoLinha(k, f"TESTE_AUTO_00{k}", situacao, "ok", resultado_registrado=True))
    d.fechar()
    execs = historico.execucoes(janela.cfg)
    assert len(execs) == 1 and execs[0]["linhas"] == 5 and execs[0]["concluidas"] == 2
    # o que a tela mostra como "A conferir" (Verificar, Multa Cancelada...) não entra como erro
    assert execs[0]["erros"] == 1 and execs[0]["conferir"] == 2
    p = pagina(janela, "DESPESA")
    p.usar_exemplo()
    linhas = comecar(janela, p)
    p._ao_evento(Evento("linha_inicio", {"auto": "A9", "linha": linhas[0], "indice": 1}))
    p._ao_evento(Evento("linha_fim", {"auto": "A9", "linha": linhas[0], "status": "Erro",
                                      "resultado": "Erro ao preencher",
                                      "situacao": "ERRO", "interromper": False}))
    janela.ir_para(0)
    cartao = next(c for c in v.cartoes if c.pagina is p)
    assert cartao.selo.texto() == "Executando" and cartao.barra.isVisibleTo(cartao)
    auto = p.tabela.item(p.linhas_tabela[linhas[0]], 1).text()
    assert any(o[0] == "Erro" and o[2] == f"Despesa · {auto}" and o[3] == "Erro ao preencher" for o in v.ocorrencias())
    assert v.lista_execucoes.count() == 1


def test_configuracoes_versao_fornecedores_atalhos(janela):
    c = janela.configuracoes
    assert c.selo_versao.text() == f"Versão {__version__}"
    from gerenciador.interface.configuracoes import ATALHOS, fornecedores
    assert [n for n, _ in fornecedores(fichas_disponiveis())] == ["Despachante Demo", "Assessoria Exemplo"]
    assert ("Ctrl", "Alt", "P") in [k for _, k in ATALHOS]


def test_flutuante_fica_sempre_por_cima(janela):
    from PySide6.QtCore import Qt
    assert janela.flutuante.windowFlags() & Qt.WindowType.WindowStaysOnTopHint


# ---------------------------------------------------------------- ponta a ponta pela interface (portal fictício)
@pytest.mark.e2e
def test_fila_real_pela_interface_nao_altera_a_planilha_original(janela, qapp, portal):
    import hashlib
    import re
    import time
    _, url = portal(instabilidade=0, chance_popup=0, seed=1)
    janela.cfg.url_portal = url
    p = pagina(janela, "DESPESA")
    p.usar_exemplo()
    col_valor = 1 + [k for k, _ in p.ficha.colunas_tabela].index("valor")
    assert all(p.tabela.item(i, col_valor).text().startswith("R$ ") for i in p._aptas())   # valor em reais
    assert p.tabela.horizontalHeaderItem(0).text() == "Todas" and p.n_total.numero.text() == str(len(p.selecionadas()))
    original = hashlib.sha256(open(p.caminho.text(), "rb").read()).hexdigest()
    p.iniciar()
    assert p.rodando and janela.flutuante.isVisible()
    t0 = time.time()
    while p.rodando and time.time() - t0 < 180:
        qapp.processEvents()
        time.sleep(0.02)
    assert not p.rodando and p.fim and p.fim[0] == "Fila concluída"
    assert hashlib.sha256(open(p.caminho.text(), "rb").read()).hexdigest() == original   # só a cópia muda
    assert p.saida and p.saida != p.caminho.text() and p.b_salvar.isVisibleTo(p)
    assert p.tabela.horizontalHeaderItem(0).text() == ("Todas" if p._aptas() else "")
    f = janela.flutuante
    assert f.texto_estado() == "Fila concluída"
    assert re.fullmatch(r"\d+ concluídas? · \d+ erros?( · \d+ a conferir)?", f.detalhe.texto())
    for texto in (p.faixa.text(), f.texto_estado(), *[p.tabela.item(i, p.col_resultado).text()
                                                      for i in range(p.tabela.rowCount())]):
        assert not re.search(r"\b[A-Z]+_[A-Z_]+\b", texto), texto   # nada de código interno cru na tela


def test_texto_da_celula_e_resumo_separam_erro_de_a_conferir():
    from decimal import Decimal
    assert S.texto_da_celula("valor", 88.38) == "R$ 88,38"
    assert S.texto_da_celula("valor", Decimal("1234.5")) == "R$ 1.234,50"
    assert S.texto_da_celula("valor", "abc") == "abc" and S.texto_da_celula("valor", None) == ""
    assert S.texto_da_celula("placa", "RUC1A11") == "RUC1A11"
    assert S.resumo(4, 0, 2) == "4 concluídas · 0 erros · 2 a conferir"
    assert S.resumo(1, 1, 0, 1, "Já lançada") == "1 concluída · 1 erro · 1 já lançada"
    cont = S.contar(["Erro", "Verificar", "Verificar Cadastro", "Concluída"], "Já lançada")
    assert S.contagem_da_pilula("erros", 4, cont) == 1 and S.contagem_da_pilula("conferir", 4, cont) == 2
    assert S.corresponde("erros", "Erro", "") and not S.corresponde("erros", "Verificar", "")
    assert S.TOM_DA_CATEGORIA["conferir"] != S.TOM_DA_CATEGORIA["erros"]


def test_tempo_economizado_desconta_o_tempo_da_automacao():
    # como na apresentação do setor: fatura 4 min 30 s à mão e 1 min na automação = 3,5 min por fatura
    r = Resumo("Faturamento", "", "", None, {"Concluída": 10, "Erro": 2}, 1.0, 4.5, 1.0)
    assert r.minutos_economizados == 35.0
    assert Resumo("x", "", "", None, {"Concluída": 3}, 1.0, 0.2, 1.0).minutos_economizados == 0.0
