"""Interface offscreen (sem navegador): menu, Visão Geral, tela da automação, Pendências, widget flutuante e
Configurações. Os eventos do controlador são simulados; nada toca o portal."""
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
from gerenciador.interface.dialogos import Dialogo, Resposta  # noqa: E402
from gerenciador.nucleo.config import Config  # noqa: E402
from gerenciador.nucleo.diario import Diario  # noqa: E402
from gerenciador.nucleo.fluxo import ResultadoLinha, ResultadoLote  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def janela(tmp_path, qapp):
    j = criar_janela(Config(pasta_saida=tmp_path / "saida"), fichas_disponiveis())
    for p in j.paginas:
        p.pasta_exemplos = tmp_path / "dados"
    yield j
    j.flutuante.close()
    j.close()


def pagina(janela, chave, exemplo=True):
    p = next(p for p in janela.paginas if p.ficha.chave == chave)
    if exemplo:
        p.usar_exemplo()
    return p


class Perguntas:
    """Responde aos diálogos e guarda o que foi perguntado."""

    def __init__(self, p, botao, observacao=""):
        self.feitas, self.resposta = [], Resposta(botao, observacao)
        p.perguntar = self

    def __call__(self, _pai, titulo, texto, botoes, **opcoes):
        self.feitas.append((titulo, texto, opcoes))
        return self.resposta


class TrabalhadorFalso:
    """Faz a página se comportar como "fila rodando" sem abrir navegador."""

    def __init__(self):
        self.controle = Controle()

    def wait(self, *_):
        return True


def comecar(janela, p):
    """Simula o início de uma fila com as linhas marcadas (o que `iniciar` faz, sem a QThread)."""
    linhas = p.marcadas()
    p._entrar_na_fila(linhas)
    p.trabalhador = TrabalhadorFalso()
    janela._ao_iniciar(p)
    p._ao_evento(Evento("inicio", {"total": len(linhas), "saida": "", "automacao": p.ficha.nome}))
    return linhas


def rodar_linha(p, linha, status, resultado, situacao="PROCESSAR", detalhe=""):
    n, auto = linha.origem.linha, linha.auto
    p._ao_evento(Evento("linha_inicio", {"auto": auto, "linha": n, "indice": 1}))
    p._ao_evento(Evento("etapa", {"auto": auto, "etapa": "PESQUISA"}))
    p._ao_evento(Evento("linha_fim", {"auto": auto, "linha": n, "status": status, "resultado": resultado,
                                      "situacao": situacao, "detalhe": detalhe, "interromper": False}))


def terminar(p, motivo="FILA_CONCLUIDA", interrompido=False):
    lote = ResultadoLote((), interrompido, motivo)
    p._ao_evento(Evento("fim", {"resumo": Resumo(p.ficha.nome, "", "", lote, dict(p.contagem), 3.0)}))
    p.trabalhador = None
    p._ao_terminar()


@pytest.fixture
def com_pendencias(janela):
    """Despesa encerrada com uma concluída, um Erro, um Verificar repetível e um Confirmar Lançamento."""
    p = pagina(janela, "DESPESA")
    linhas = comecar(janela, p)
    rodar_linha(p, linhas[0], "Concluída", "8001")
    rodar_linha(p, linhas[1], "Erro", "Erro ao preencher", "ERRO")
    rodar_linha(p, linhas[2], "Verificar", "Verificar Cadastro", "NAO_ENCONTRADO", "Explicação")
    rodar_linha(p, linhas[3], "Confirmar Lançamento", "Despesa enviada", "CONFIRMAR_LANCAMENTO")
    terminar(p, "PARADA_SOLICITADA", True)
    return p, linhas


def visiveis(p):
    return [ln.auto for ln in p.visiveis()]


# ---------------------------------------------------------------- paleta e textos
def test_paleta_tem_contraste_legivel_no_tema_escuro():
    for nome, t in paleta.TONS.items():
        assert paleta.contraste(t.texto, t.fundo) >= 4.5, nome
        assert paleta.contraste(t.texto, paleta.PAINEL) >= 4.5, nome
        assert paleta.contraste(t.faixa, t.fundo) >= 4.5, nome
    for texto in (paleta.TEXTO, paleta.TEXTO_SUAVE, paleta.TEXTO_TERCIARIO):
        assert paleta.contraste(texto, paleta.PAINEL) >= 4.5 and paleta.contraste(texto, paleta.FUNDO) >= 4.5
    assert paleta.tom("desconhecido") == paleta.TONS["neutro"]


def test_textos_legiveis_no_lugar_dos_codigos():
    assert S.texto_legivel("FILA_CONCLUIDA") == "Finalizada" and S.texto_legivel("PARADA_SOLICITADA") == "Parada"
    assert S.texto_legivel("ALGO_NOVO_AQUI") == "Algo novo aqui" and S.texto_legivel("Já tem espaço") == "Já tem espaço"
    assert S.mensagem_legivel("Fila interrompida: RETORNO_INVALIDO") == "Fila interrompida: Retorno inválido"
    assert S.nome_etapa("PESQUISA") == "Pesquisando o Auto" and S.nome_etapa("ETAPA_NOVA") == "Etapa nova"
    assert S.rotulo_da_situacao("Fazer manualmente") == S.rotulo_da_situacao("Dados insuficientes") == "Manual"
    assert S.rotulo_da_situacao("Pronta para lançar") == "Pronta"
    assert S.rotulo_da_situacao("Já lançada Fornecedor 20/12/2026 R$195,23") == "Já lançada"
    assert S.rotulo_da_situacao("Já faturado") == "Já faturada"
    assert S.plural(1, "linha", "linhas") == "1 linha" and S.plural(0, "linha", "linhas") == "0 linhas"
    assert S.fim_da_fila("FILA_CONCLUIDA", False) == ("Finalizada", "sucesso")
    assert S.fim_da_fila("PARADA_SOLICITADA", True) == ("Parada", "neutro")
    assert S.fim_da_fila("RETORNO_INVALIDO", True) == ("Interrompida: confira antes de continuar", "erro")


def test_o_que_fazer_diz_se_a_linha_pode_ser_repetida():
    assert S.o_que_fazer("Verificar", "Verificar Cadastro") == ("Cadastre a multa e rode a linha de novo.", True)
    assert S.o_que_fazer("Erro", "Texto novo")[1] and not S.o_que_fazer("Verificar", "Texto novo")[1]
    assert not S.o_que_fazer("Confirmar Lançamento", "Despesa enviada")[1]
    assert S.o_que_fazer("Verificar", "Conexão Perdida | etapa X", bloqueada=True) == \
        ("Confira no portal e libere a fila.", False)
    assert S.tipo_da_pendencia("Verificar", "Notificação Duplicada | a.pdf, b.pdf") == "Notificação Duplicada"
    assert S.tipo_da_pendencia("Verificar", "8001") == "Verificar"


def test_texto_da_celula_e_resumo_separam_erro_de_verificar():
    from decimal import Decimal
    assert S.texto_da_celula("valor", 88.38) == "R$ 88,38"
    assert S.texto_da_celula("valor", Decimal("1234.5")) == "R$ 1.234,50"
    assert S.texto_da_celula("valor", "abc") == "abc" and S.texto_da_celula("valor", None) == ""
    assert S.resumo(4, 0, 2) == "4 concluídas · 0 erros · 2 verificar"
    assert S.resumo(1, 1, 0, 1, "Já lançada") == "1 concluída · 1 erro · 1 já lançada"
    cont = S.contar(["Erro", "Verificar", "Confirmar Lançamento", "Concluída", "Já lançada X"], "Já lançada")
    assert (cont["erros"], cont["conferir"], cont["concluidas"], cont["ja"]) == (1, 2, 1, 1)
    assert S.TOM_DA_CATEGORIA["conferir"] != S.TOM_DA_CATEGORIA["erros"]


def test_tempo_economizado_desconta_o_tempo_da_automacao():
    # como na apresentação do setor: fatura 4 min 30 s à mão e 1 min na automação = 3,5 min por fatura
    r = Resumo("Faturamento", "", "", None, {"Concluída": 10, "Erro": 2}, 1.0, 4.5, 1.0)
    assert r.minutos_economizados == 35.0
    assert Resumo("x", "", "", None, {"Concluída": 3}, 1.0, 0.2, 1.0).minutos_economizados == 0.0


# ---------------------------------------------------------------- janela e menu
def test_menu_no_topo_leva_a_cada_pagina(janela):
    assert janela.windowTitle() == "Painel de Automações · Demo"
    assert [b.text() for b in janela.botoes] == ["Visão Geral", "Cadastro", "Despesa", "Faturamento", "Configurações"]
    assert janela.pilha.count() == len(janela.botoes)
    for i, b in enumerate(janela.botoes):
        b.click()
        assert janela.pilha.currentIndex() == i and b.isChecked()
    assert janela.configuracoes.selo_versao.text() == f"Versão {__version__}"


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
    p = pagina(janela, "FATURAMENTO", exemplo=False)
    assert p.situacao() == ("Sem planilha", "neutro") and not p.b_iniciar.isEnabled()
    p.usar_exemplo()
    sel = len(p.selecionadas())
    assert sel and p.b_iniciar.isEnabled() and p.b_iniciar.text() == f"Iniciar faturamento de {sel} linhas"
    assert p.situacao() == ("Pronta", "sucesso") and p.estado.text() == "Pronta"
    assert f"{len(p.linhas)} linhas: {sel} prontas, 2 manuais" in p.faixa.text()
    assert p.filtros["todas"].text().split() == ["Todas", str(len(p.linhas))]
    assert p.filtros["manuais"].isVisibleTo(p) and not p.filtros["pendencias"].isVisibleTo(p)
    p.alternar_todas()
    assert not p.selecionadas() and p.b_selecao.text() == "Marcar todas"
    p._clicou(0, 0)   # clique na caixa da primeira linha
    assert p.b_iniciar.text() == "Iniciar faturamento de 1 linha"
    p.filtrar("manuais")
    assert all(ln.status in S.SITUACOES_MANUAIS for ln in p.visiveis()) and len(p.visiveis()) == 2
    p.alternar(p.linhas.index(p.visiveis()[0]))   # manual não tem caixa
    assert len(p.selecionadas()) == 1


def test_busca_por_identificador_e_copiar(janela, qapp):
    p = pagina(janela, "DESPESA")
    assert p.busca.placeholderText() == "Buscar placa ou AIT"
    p.busca.setText("0103")
    assert visiveis(p) == ["AUTO-0103"]
    p.busca.clear()
    assert len(p.visiveis()) == len(p.linhas)
    p._clicou(2, 3)
    assert qapp.clipboard().text() == "AUTO-0103"


def test_identificadores_nunca_cortados_resultado_encolhe(janela, qapp):
    p = pagina(janela, "FATURAMENTO")
    janela.show()
    janela.ir_para(janela.paginas.index(p) + 1)
    p.tabela.setFixedWidth(420)
    qapp.processEvents()
    h, fm = p.tabela.horizontalHeader(), p.tabela.fontMetrics()
    for j, _ in enumerate(p.ficha.colunas_tabela, start=2):
        maior = max(fm.horizontalAdvance(p.tabela.item(i, j).text()) for i in range(p.tabela.rowCount()))
        assert h.sectionSize(j) >= maior
    assert p.tabela.horizontalScrollBar().maximum() > 0   # sem espaço: rola na horizontal, não corta


def test_planilha_invalida_mostra_aviso_de_erro(janela, tmp_path):
    from openpyxl import Workbook
    ruim = tmp_path / "ruim.xlsx"
    wb = Workbook()
    wb.active.append(["nada", "util"])
    wb.save(ruim)
    p = janela.paginas[0]
    p.abrir_planilha(str(ruim))
    assert "não pôde ser lida" in p.faixa.text() and p.faixa.tom == "erro" and not p.linhas


def test_falta_parametro_impede_iniciar(janela):
    p = pagina(janela, "CADASTRO")
    p._widgets_param["pasta_aits"].setText("")
    assert p.situacao() == ("Falta: Pasta das notificações", "atencao") and not p.b_iniciar.isEnabled()


def test_confirmacao_mostra_arquivo_autos_soma_e_o_que_esta_escondido(janela):
    p = pagina(janela, "DESPESA")
    perguntas = Perguntas(p, "cancelar")
    p.busca.setText("0101")
    p.iniciar()
    titulo, texto, opcoes = perguntas.feitas[0]
    assert titulo == "Iniciar lançamento de 9 linhas?" and not p.rodando   # Cancelar: nada começa
    assert "despesa.xlsx" in texto and "Despachante Demo" in texto and "AUTO-0101, AUTO-0102" in texto
    assert "e mais 4" in texto and "Soma: R$ 1.404,62" in texto
    assert "8 linhas marcadas não aparecem na tela" in texto
    assert "padrao" not in opcoes   # o Enter fica no Cancelar


def test_dialogo_tem_cancelar_como_padrao_e_exige_a_observacao(qapp):
    d = Dialogo(None, "t", "x", (("cancelar", "Cancelar"), ("sim", "Sim")), primario="sim")
    assert d.botoes["cancelar"].isDefault() and not d.botoes["sim"].isDefault() and d.escolha == "cancelar"
    d = Dialogo(None, "t", "x", (("cancelar", "Cancelar"), ("sim", "Sim")), primario="sim", observacao="o quê?",
                obrigatoria=True)
    assert not d.botoes["sim"].isEnabled()
    d.campo.setText("conferido")
    assert d.botoes["sim"].isEnabled()


def test_planilha_ja_usada_oferece_continuar_pela_copia(janela, tmp_path):
    p = pagina(janela, "DESPESA")
    original = p.caminho.text()
    copia = tmp_path / "copia.xlsx"
    copia.write_bytes(open(original, "rb").read())
    d = Diario(janela.cfg.banco, automacao="DESPESA")
    d.registrar_fila(original, copia)
    d.fechar()
    copia.write_bytes(copia.read_bytes() + b"")
    perguntas = Perguntas(p, "continuar")
    p.abrir_planilha(original)
    assert "já foi usada" in perguntas.feitas[0][0] and p.caminho.text() == str(copia)
    Perguntas(p, "mesma")
    p.abrir_planilha(original)
    assert p.caminho.text() == original
    Perguntas(p, "cancelar")
    p.caminho.setText("outra")
    p.abrir_planilha(original)
    assert p.caminho.text() == "outra"
    assert historico.copia_anterior(janela.cfg, "CADASTRO", original) is None   # vale por automação


# ---------------------------------------------------------------- durante e depois da fila
def test_fila_rodando_destaca_linha_trava_caixas_e_atualiza_flutuante(janela):
    p = pagina(janela, "FATURAMENTO")
    linhas = comecar(janela, p)
    f, a = janela.flutuante, linhas[0]
    assert p.momento() == "durante" and p.b_pausar.isVisibleTo(p) and not p.b_iniciar.isVisibleTo(p)
    assert all(p._estado_da_caixa(ln) is None for ln in p.linhas)
    assert janela.botoes[janela.paginas.index(p) + 1].ponto == "rodando"
    assert all(o.situacao()[0] == "Outra fila rodando" for o in janela.paginas if o is not p)
    p._ao_evento(Evento("linha_inicio", {"auto": a.auto, "linha": a.origem.linha, "indice": 1}))
    p._ao_evento(Evento("etapa", {"auto": a.auto, "etapa": "PESQUISA"}))
    assert p.linha_ativa() == 0 and p.tabela.item(0, p.col_situacao).text() == "Faturando…"
    assert f"{a.auto} Pesquisando o Auto" in p.faixa.text() and "PESQUISA" not in p.faixa.text()
    assert f.texto_estado() == "Executando" and f.detalhe.texto() == f"{a.auto} · Pesquisando o Auto"
    rodar_linha(p, a, "Verificar", "Faturamento Manual", "VERIFICAR")
    assert p.linha_ativa() is None and p.tabela.item(0, p.col_situacao).text() == "Verificar"
    # Verificar não é Erro: conta à parte na tela e no widget; as duas entram nas Pendências
    assert p.numeros["conferir"].numero.text() == "1" and f._numeros["conferir"].text() == "1"
    assert p.numeros["erros"].numero.text() == "0" and f._numeros["erros"].text() == "0"
    assert p.filtros["pendencias"].text().split()[-1] == "1" and f.andamento.text() == f"1 de {len(linhas)}"

    # Pausar e Parar só pedem: quem atende, entre um registro e outro, é o controlador
    p.pausar()
    assert p.trabalhador.controle.pausado and f.texto_estado() == "Pausando após o registro atual…"
    assert p.b_pausar.text() == "Continuar" and p.estado.text() == "Pausando…"
    p._ao_evento(Evento("pausado"))
    assert f.texto_estado() == "Pausada" and p.estado.text() == "Pausada"
    janela.atalhos["Ctrl+Alt+P"].activated.emit()   # continua
    assert not p.trabalhador.controle.pausado and f.texto_estado() == "Executando"
    p.parar()
    assert p.trabalhador.controle.parada_pedida and f.texto_estado() == "Parando após o registro atual…"
    assert not p.b_parar.isEnabled() and not f.botao_pausa.isEnabled()

    terminar(p, "PARADA_SOLICITADA", True)
    assert f.texto_estado() == "Parada" and f.detalhe.texto() == "0 concluídas · 0 erros · 1 verificar"
    assert not f.i_pausa.isVisibleTo(f) and not f.i_parar.isVisibleTo(f) and f.i_fechar.isVisibleTo(f)
    assert p.faixa.text().startswith("Parada ") and "PARADA_SOLICITADA" not in p.faixa.text()
    # as linhas que não rodaram voltam a ser prontas, desmarcadas
    assert sum(ln.apta for ln in p.linhas) == len(linhas) - 1 and not p.selecionadas()
    assert p.momento() == "depois" and p.b_salvar.isVisibleTo(p) and not p.b_pausar.isVisibleTo(p)


def test_fila_concluida_e_interrompida_no_widget(janela):
    p = pagina(janela, "DESPESA")
    linhas = comecar(janela, p)
    f = janela.flutuante
    rodar_linha(p, linhas[0], "Concluída", "000123")
    terminar(p)
    assert f.texto_estado() == "Finalizada" and f.tom_estado == "sucesso"
    assert f.detalhe.texto() == "1 concluída · 0 erros"

    p.usar_exemplo()
    linhas = comecar(janela, p)
    assert f.i_pausa.isVisibleTo(f)   # nova fila: os botões voltam
    rodar_linha(p, linhas[0], "Verificar", "Estado incerto", "VERIFICAR")
    terminar(p, "RETORNO_INVALIDO", True)
    assert f.texto_estado() == "Interrompida: confira antes de continuar" and f.tom_estado == "erro"
    assert f.detalhe.texto() == f"{linhas[0].auto} · Pesquisando o Auto"   # mantém o Auto e a etapa do momento
    assert "retorno inválido" in p.faixa.text() and "RETORNO_INVALIDO" not in p.faixa.text()


def test_ctrl_o_nao_troca_planilha_durante_a_fila(janela, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    p = pagina(janela, "CADASTRO")
    comecar(janela, p)
    janela.ir_para(1)
    chamado = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: chamado.append(1) or ("", ""))
    janela.atalhos["Ctrl+O"].activated.emit()
    assert not chamado and not p.b_trocar.isEnabled()


# ---------------------------------------------------------------- Pendências: Tipo, Repetir, Resolvido e Desfazer
def test_pendencias_mostram_o_que_fazer_e_filtram_por_tipo(com_pendencias):
    p, linhas = com_pendencias
    assert p.b_pendencias.text() == "3 pendências" and "1 linha em Confirmar Lançamento" in p.faixa.text()
    p.b_pendencias.click()
    assert visiveis(p) == [ln.auto for ln in linhas[1:4]] and not p.tabela.isColumnHidden(p.col_fazer)
    assert p.tabela.item(2, p.col_fazer).text() == "Cadastre a multa e rode a linha de novo."
    assert p.tabela.item(2, p.col_situacao).toolTip() == "Explicação"
    p.alternar_todas()
    assert len(p.escolhidas()) == 3 and p.marcadas_texto.text() == "3 marcadas"
    p.filtrar_tipos({"Verificar Cadastro"})
    assert visiveis(p) == [linhas[2].auto] and p.escolhidas() == [linhas[2]]   # o que saiu da vista desmarca
    p.filtrar("todas")
    assert not p.escolhidas() and p.tabela.isColumnHidden(p.col_fazer)


def test_repetir_leva_so_as_repetiveis_e_devolve_o_que_nao_rodou(com_pendencias, monkeypatch, tmp_path):
    from gerenciador.interface import pagina as modulo
    p, linhas = com_pendencias
    criados = []

    class Falso(TrabalhadorFalso):
        def __init__(self, ficha, fonte, cfg, parametros, aba, selecionadas, parent, **kw):
            super().__init__()
            criados.append((fonte, selecionadas, kw))
            from unittest.mock import MagicMock
            self.evento = self.falhou = self.finished = MagicMock()

        def start(self):
            pass

    monkeypatch.setattr(modulo, "Trabalhador", Falso)
    copia = tmp_path / "copia.xlsx"
    copia.write_bytes(b"x")
    p.saida = str(copia)
    p.filtrar("pendencias")
    p.alternar_todas()
    perguntas = Perguntas(p, "sim")
    p.b_repetir.click()
    assert perguntas.feitas[0][0] == "Repetir 2 linhas?" and "Fica de fora" in perguntas.feitas[0][1]
    fonte, selecionadas, kw = criados[0]
    esperado = {linhas[1].origem.linha, linhas[2].origem.linha}
    assert fonte == copia and selecionadas == kw["repetir"] == set(kw["esperadas"]) == esperado
    rodar_linha(p, linhas[1], "Concluída", "8002")
    terminar(p, "PARADA_SOLICITADA", True)
    assert linhas[1].status == "Concluída"
    assert (linhas[2].status, linhas[2].resultado, linhas[2].detalhe) == \
        ("Verificar", "Verificar Cadastro", "Explicação")   # não chegou a rodar: volta como estava


def test_resolvido_sai_das_pendencias_e_pode_ser_desfeito(com_pendencias):
    p, linhas = com_pendencias
    p.filtrar("pendencias")
    p.alternar(3)
    Perguntas(p, "cancelar")
    p.b_resolver.click()
    assert len(p.abertas()) == 3
    Perguntas(p, "sim", "lançada, número 9001")
    p.b_resolver.click()
    assert visiveis(p) == [linhas[1].auto, linhas[2].auto] and p.b_pendencias.text() == "2 pendências"
    assert linhas[3].status == "Confirmar Lançamento"   # o Status da linha não muda
    p.filtrar("resolvidas")
    assert visiveis(p) == [linhas[3].auto] and "número 9001" in p.tabela.item(3, p.col_fazer).text()
    p.alternar(3)
    p.b_desfazer.click()
    assert len(p.abertas()) == 3 and p._filtro == "todas"   # sem linhas em Resolvidas, volta para Todas


# ---------------------------------------------------------------- histórico: bloqueio, Visão Geral e Configurações
def test_pendencia_bloqueia_a_proxima_fila_ate_liberar_pela_tela(janela):
    p, outra = pagina(janela, "DESPESA"), pagina(janela, "FATURAMENTO")
    assert janela.configuracoes.selo_historico.texto() == "Sem registros"
    d = Diario(janela.cfg.banco, automacao="DESPESA")
    d.iniciar("TESTE_AUTO_001")   # ficou EM_ANDAMENTO: estado desconhecido
    d.fechar()
    janela.ir_para(0)
    assert p.situacao() == ("Bloqueada", "erro") and not p.b_iniciar.isEnabled()
    assert "confira TESTE_AUTO_001" in p.faixa.text() and p.faixa.botao.text() == "Liberar a fila"
    assert janela.botoes[janela.paginas.index(p) + 1].ponto == "bloqueio"
    assert janela.botoes[janela.paginas.index(outra) + 1].ponto == ""   # vermelho só na automação da pendência
    assert outra.situacao()[0] == "Bloqueada"                           # mas a fila de qualquer uma não começa
    assert janela.visao.ocorrencias()[0][:4] == ("Bloqueio", "erro", "Despesa", "TESTE_AUTO_001")
    janela.ir_para(len(janela.botoes) - 1)
    assert janela.configuracoes.selo_historico.texto() == "Conferência pendente"

    Perguntas(p, "cancelar", "nada")
    p.liberar_fila()
    assert p.pendencias
    perguntas = Perguntas(p, "sim", "conferido no portal")
    p.faixa.botao.click()
    assert perguntas.feitas[0][2]["obrigatoria"] and not p.pendencias and p.b_iniciar.isEnabled()
    d = Diario(janela.cfg.banco)
    assert any("conferido no portal" in str(linha) for linha in d.historico())   # a tentativa continua guardada
    d.fechar()
    janela.ir_para(len(janela.botoes) - 1)
    assert janela.configuracoes.selo_historico.texto() == "Íntegro"


def test_visao_geral_numeros_pendencias_e_ultimas_filas(janela, com_pendencias):
    p, linhas = com_pendencias
    v = janela.visao
    d = Diario(janela.cfg.banco, automacao="DESPESA", execucao="20261216_100000")
    for k, situacao in enumerate(("PROCESSAR", "PROCESSAR", "ERRO", "VERIFICAR", "MULTA_CANCELADA",
                                  "CONFIRMAR_LANCAMENTO"), start=1):
        d.iniciar(f"TESTE_AUTO_00{k}")
        d.concluir(ResultadoLinha(k, f"TESTE_AUTO_00{k}", situacao, "ok", resultado_registrado=True))
    d.fechar()
    status = {p.ficha.chave: p.ficha.status()}
    fila = historico.execucoes(janela.cfg, status=status)[0]
    assert (fila["linhas"], fila["concluidas"], fila["erros"], fila["conferir"]) == (6, 2, 1, 3)
    janela.ir_para(0)
    cartao = next(c for c in v.cartoes if c.pagina is p)
    assert cartao.selo.texto() == "Parada"
    assert [n.numero.text() for n in cartao.numeros.values()] == ["1", "1", "2", "0"]
    assert [o[3] for o in v.ocorrencias()] == [ln.auto for ln in linhas[1:4]]
    assert v.titulo_pendencias.text().split() == ["Pendências", "3"]
    janela.abrir_pagina(p, linhas[2].auto)   # o botão Ver
    assert visiveis(p) == [linhas[2].auto] and p._filtro == "pendencias"


def test_configuracoes_fornecedores_e_atalhos():
    from gerenciador.interface.configuracoes import ATALHOS, fornecedores
    assert [n for n, _ in fornecedores(fichas_disponiveis())] == ["Despachante Demo", "Assessoria Exemplo"]
    assert ("Ctrl", "Alt", "P") in [k for _, k in ATALHOS]


def test_flutuante_fica_sempre_por_cima(janela):
    from PySide6.QtCore import Qt
    assert janela.flutuante.windowFlags() & Qt.WindowType.WindowStaysOnTopHint


# ---------------------------------------------------------------- ponta a ponta pela interface (portal fictício)
def esperar(qapp, p, limite=180):
    import time
    t0 = time.time()
    while p.rodando and time.time() - t0 < limite:
        qapp.processEvents()
        time.sleep(0.02)
    assert not p.rodando


@pytest.mark.e2e
def test_fila_real_pela_interface_repete_e_nao_altera_a_planilha_original(janela, qapp, portal):
    import hashlib
    import re

    from openpyxl import load_workbook
    app, url = portal(instabilidade=0, chance_popup=0, seed=1)
    janela.cfg.url_portal = url
    p = pagina(janela, "DESPESA")
    Perguntas(p, "sim")
    original = hashlib.sha256(open(p.caminho.text(), "rb").read()).hexdigest()
    p.iniciar()
    assert p.rodando and janela.flutuante.isVisible()
    esperar(qapp, p)
    assert p.fim and p.fim[0] == "Finalizada" and not p.falha
    primeira = p.saida
    antes = {ln.auto: (ln.status, ln.resultado) for ln in p.linhas}
    assert antes["AUTO-0104"] == ("Verificar", "Falta Órgão Autuador")

    # a pessoa preenche o órgão no portal e repete só aquela linha: a cópia nova guarda as outras como estavam
    next(m for m in app.config["DB"]["multas"] if m["auto"] == "AUTO-0104")["orgao"] = "100 - DETRAN DEMO"
    p.filtrar("pendencias")
    p.alternar(next(i for i, ln in enumerate(p.linhas) if ln.auto == "AUTO-0104"))
    p.repetir()
    esperar(qapp, p)
    depois = {ln.auto: (ln.status, ln.resultado) for ln in p.linhas}
    assert depois.pop("AUTO-0104")[0] == "Concluída" and p.saida != primeira
    del antes["AUTO-0104"]
    assert depois == antes
    ws = load_workbook(p.saida).worksheets[0]
    gravados = " ".join(str(c.value) for linha in ws.iter_rows() for c in linha)
    assert "Confirmar Lançamento" in gravados and "Já lançada Assessoria Exemplo" in gravados
    assert hashlib.sha256(open(p.caminho.text(), "rb").read()).hexdigest() == original   # só as cópias mudam
    f = janela.flutuante
    for texto in (p.faixa.text(), f.texto_estado(), *[ln.resultado for ln in p.linhas]):
        assert not re.search(r"\b[A-Z]+_[A-Z_]+\b", texto), texto   # nada de código interno cru na tela
