"""Smoke da interface offscreen: monta a janela, lê a planilha de exemplo e reage aos eventos do controlador."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from gerenciador.controlador import Evento  # noqa: E402
from gerenciador.interface.app import criar_janela, fichas_disponiveis  # noqa: E402
from gerenciador.nucleo.config import Config  # noqa: E402


@pytest.fixture
def janela(tmp_path, qapp):
    cfg = Config(pasta_saida=tmp_path / "saida")
    j = criar_janela(cfg, fichas_disponiveis())
    j.paginas[0].pasta_exemplos = tmp_path / "dados"
    yield j
    j.close()


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_janela_tem_uma_pagina_por_automacao(janela):
    assert janela.paginas and janela.windowTitle() == "Painel de Automações · Demo"
    assert janela.pilha.count() == len(janela.paginas) + 1


def test_exemplo_carrega_linhas_e_botao_iniciar(janela):
    p = janela.paginas[0]
    assert not p.b_iniciar.isEnabled()
    p.usar_exemplo()
    assert p.tabela.rowCount() > 0 and p.b_iniciar.isEnabled()
    assert p.selecionadas()  # linhas aptas começam marcadas


def test_eventos_atualizam_tabela_progresso_e_flutuante(janela):
    p = janela.paginas[0]
    p.usar_exemplo()
    linha = next(iter(p.linhas_tabela))
    n = len(p.ficha.colunas_tabela)
    janela.ativa = p
    for e in (Evento("inicio", {"total": 2, "saida": "x.xlsx", "automacao": p.ficha.nome}),
              Evento("linha_inicio", {"auto": "A1", "linha": linha, "indice": 1}),
              Evento("etapa", {"auto": "A1", "etapa": "PESQUISA"}),
              Evento("linha_fim", {"auto": "A1", "linha": linha, "status": "Concluída", "resultado": "ok",
                                   "situacao": "PROCESSAR", "interromper": False})):
        p._ao_evento(e)
    i = p.linhas_tabela[linha]
    assert p.tabela.item(i, n + 1).text() == "Concluída"
    assert p.tabela.item(i, n + 2).text() == "ok"
    assert p.barra.value() == 1 and p.contagem == {"Concluída": 1}
    assert janela.flutuante.barra.value() == 1
    p._ao_evento(Evento("pausado"))
    assert janela.flutuante.botao_pausa.text() == "Continuar"
    p._ao_evento(Evento("retomado"))
    assert janela.flutuante.botao_pausa.text() == "Pausar"


def test_flutuante_fica_sempre_por_cima(janela):
    from PySide6.QtCore import Qt
    assert janela.flutuante.windowFlags() & Qt.WindowType.WindowStaysOnTopHint


def test_planilha_invalida_mostra_aviso(janela, tmp_path):
    from openpyxl import Workbook
    ruim = tmp_path / "ruim.xlsx"
    wb = Workbook()
    wb.active.append(["nada", "util"])
    wb.save(ruim)
    p = janela.paginas[0]
    p.caminho.setText(str(ruim))
    p.carregar()
    assert "não pôde ser lida" in p.aviso.text() and p.tabela.rowCount() == 0
