import pytest
from openpyxl import Workbook

from faturamento.diario import Diario
from faturamento.fluxo import ItemFila, ResultadoLinha
from faturamento.planilha import PlanilhaInvalida, PlanilhaResultado


def r(auto, situacao, registrado=True, parar=False):
    return ResultadoLinha(2, auto, situacao, "x", resultado_registrado=registrado, interromper_lote=parar)


def test_diario_libera_tentativas_terminadas_e_guarda_a_anterior(tmp_path):
    d = Diario(tmp_path / "h.db")
    situacoes = (("A", "PROCESSAR"), ("B", "ERRO"), ("C", "NAO_ENCONTRADO"), ("D", "JA_FATURADO"), ("E", "VERIFICAR"))
    for auto, situacao in situacoes:
        d.iniciar(auto)
        d.concluir(r(auto, situacao))
    # Terminou e foi gravado: pode rodar de novo; quem barra faturar duas vezes é a pesquisa
    assert all(d.pode_repetir(a) for a in "ABCDE")
    assert [d.estado(a) for a in "AE"] == ["CONCLUIDO", "CONCLUIDO"]
    assert d.pendencias() == []
    d.iniciar("A")
    d.concluir(r("A", "JA_FATURADO"))
    eventos = d.conn.execute("SELECT estado FROM eventos WHERE auto = 'A' ORDER BY id").fetchall()
    assert [e[0] for e in eventos] == ["EM_ANDAMENTO", "CONCLUIDO", "EM_ANDAMENTO", "JA_FATURADO"]


def test_diario_pendencia_bloqueia_a_fila_ate_conferencia(tmp_path):
    d = Diario(tmp_path / "h.db")
    d.iniciar("X")                       # processo caiu no meio: fica EM_ANDAMENTO
    d.iniciar("Y")
    d.concluir(r("Y", "ERRO", parar=True))
    assert {p[0] for p in d.pendencias()} == {"X", "Y"}
    assert d.confirmar_recuperacao("Y", "conferido")
    assert d.estado("Y") == "RECUPERACAO_CONFIRMADA" and d.pode_repetir("Y")
    assert [p[0] for p in d.pendencias()] == ["X"] and not d.pode_repetir("X")


def planilha(tmp_path, cabecalho, *linhas):
    wb = Workbook()
    ws = wb.active
    ws.append(cabecalho)
    for ln in linhas:
        ws.append(list(ln))
    caminho = tmp_path / "p.xlsx"
    wb.save(caminho)
    return caminho


def test_cabecalho_flexivel_e_classificacao_das_linhas(tmp_path):
    p = planilha(tmp_path, ["E-mail do Cliente", "Auto de Infração", "PLACA", "Código Cliente"],
                 ["a@b.example", "AUTO-0001", "RUA1A11", "C1"],
                 ["a@b.example", "AUTO-0002", "", "C1"],
                 ["sem-arroba", "AUTO-0003", "RUA1A11", "C1"],
                 ["a@b.example", "=A1", "RUA1A11", "C1"])
    pr = PlanilhaResultado(p, tmp_path)
    assert [ln.status for ln in pr.linhas] == ["Pendente", "Dados insuficientes", "Fazer manualmente", "Dados insuficientes"]
    assert p.read_bytes() != pr.saida.read_bytes()  # o original não é alterado; o resultado é uma cópia


def test_coluna_ausente_e_auto_repetido_bloqueiam(tmp_path):
    with pytest.raises(PlanilhaInvalida, match="ausentes"):
        PlanilhaResultado(planilha(tmp_path, ["Auto", "Placa", "Código"]), tmp_path)
    with pytest.raises(PlanilhaInvalida, match="repetido"):
        PlanilhaResultado(planilha(tmp_path, ["Auto", "Placa", "Código", "Email"],
                                   ["AUTO-0001", "RUA1A11", "C1", "a@b.example"],
                                   ["AUTO-0001", "RUA1A11", "C1", "a@b.example"]), tmp_path)


def test_registrar_grava_status_e_detalhe(tmp_path):
    p = planilha(tmp_path, ["Auto", "Placa", "Código", "Email"], ["AUTO-0001", "RUA1A11", "C1", "a@b.example"])
    pr = PlanilhaResultado(p, tmp_path)
    c = pr.registrar(ItemFila(2, "AUTO-0001", "RUA1A11", "C1"), "Mais de um Resultado", "MAIS_DE_UM_RESULTADO",
                     ("PESQUISA", "GRAVAR_RESULTADO"))
    assert c.confirmado
    assert [pr.ws.cell(2, col).value for col in (pr.col_status, pr.col_resultado, pr.col_detalhe)] == \
        ["Verificar", "Mais de um Resultado", "PESQUISA > GRAVAR_RESULTADO"]
