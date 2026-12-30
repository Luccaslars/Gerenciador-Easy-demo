"""Núcleo comum: histórico, planilha, fluxo base, catálogo e fichas (sem navegador)."""
from __future__ import annotations

import pytest
from conftest import DestinoFalso, ExecutorFalso
from openpyxl import Workbook, load_workbook

from gerenciador.automacoes import catalogo, obter
from gerenciador.automacoes.base import Ficha, Parametro, status_comuns
from gerenciador.automacoes.faturamento.ficha import FICHA as FATURAMENTO
from gerenciador.nucleo.diario import Diario, chave
from gerenciador.nucleo.fluxo import FimLinha, FluxoBase, ItemFila, ParadaSolicitada, ResultadoLinha
from gerenciador.nucleo.planilha import Coluna, PerfilPlanilha, PlanilhaInvalida, PlanilhaResultado, ler_planilha
from gerenciador.nucleo.texto import normalizar


# ---------------------------------------------------------------------- histórico
def r(auto, situacao, registrado=True, parar=False):
    return ResultadoLinha(2, auto, situacao, "x", resultado_registrado=registrado, interromper_lote=parar)


def test_chave_do_historico_separa_as_automacoes(tmp_path):
    assert chave("despesa", "auto-1") == "DESPESA|AUTO-1"
    fat, desp = Diario(tmp_path / "h.db", "FATURAMENTO"), Diario(tmp_path / "h.db", "DESPESA")
    fat.iniciar("AUTO-1")
    fat.concluir(r("AUTO-1", "PROCESSAR"))
    assert fat.estado("AUTO-1") == "CONCLUIDO" and desp.estado("AUTO-1") is None
    desp.iniciar("AUTO-1")   # processo caiu no meio da Despesa
    # A pendência da Despesa bloqueia qualquer fila (inclusive a do Faturamento)
    assert fat.pendencias() == [("DESPESA", "AUTO-1", "EM_ANDAMENTO", "")]
    assert fat.pode_repetir("AUTO-1") and not desp.pode_repetir("AUTO-1")
    assert fat.confirmar_recuperacao("AUTO-1", "conferido") == ["DESPESA|AUTO-1"]
    assert desp.estado("AUTO-1") == "RECUPERACAO_CONFIRMADA" and fat.pendencias() == []
    fat.fechar(), desp.fechar()


def test_diario_libera_tentativas_terminadas_e_guarda_a_anterior(tmp_path):
    d = Diario(tmp_path / "h.db", "FATURAMENTO")
    for auto, situacao in (("A", "PROCESSAR"), ("B", "ERRO"), ("C", "NAO_ENCONTRADO"), ("D", "JA_FEITO"),
                           ("E", "VERIFICAR")):
        d.iniciar(auto)
        d.concluir(r(auto, situacao))
    # Terminou e foi gravado: pode rodar de novo; quem barra fazer duas vezes é a pesquisa
    assert all(d.pode_repetir(a) for a in "ABCDE") and d.pendencias() == []
    assert [d.estado(a) for a in "ABDE"] == ["CONCLUIDO", "ERRO_REGISTRADO", "CONCLUIDO", "CONCLUIDO"]
    d.iniciar("A")
    d.concluir(r("A", "JA_FEITO"))
    eventos = d.conn.execute("SELECT estado FROM eventos WHERE chave = 'FATURAMENTO|A' ORDER BY id").fetchall()
    assert [e[0] for e in eventos] == ["EM_ANDAMENTO", "CONCLUIDO", "EM_ANDAMENTO", "CONCLUIDO"]
    assert d.conn.execute("SELECT tentativas FROM registros WHERE chave = 'FATURAMENTO|A'").fetchone() == (2,)


def test_diario_pendencia_bloqueia_ate_conferencia(tmp_path):
    d = Diario(tmp_path / "h.db", "CADASTRO")
    d.iniciar("X")                       # processo caiu no meio: fica EM_ANDAMENTO
    d.iniciar("Y")
    d.concluir(r("Y", "VERIFICAR", parar=True))
    d.iniciar("Z")
    d.concluir(r("Z", "ERRO", registrado=False))
    assert {p[1]: p[2] for p in d.pendencias()} == {"X": "EM_ANDAMENTO", "Y": "RECUPERACAO_PENDENTE",
                                                     "Z": "RESULTADO_PENDENTE"}
    with pytest.raises(RuntimeError):
        d.iniciar("Y")
    assert d.confirmar_recuperacao("Y", "conferido") == ["CADASTRO|Y"]
    assert d.pode_repetir("Y") and not d.pode_repetir("X")
    assert d.confirmar_recuperacao("Y", "de novo") == []   # já conferido


# ---------------------------------------------------------------------- planilha
def planilha(tmp_path, *linhas, nome="p.xlsx"):
    wb = Workbook()
    for ln in linhas:
        wb.active.append(list(ln))
    caminho = tmp_path / nome
    wb.save(caminho)
    return caminho


PERFIL_L2 = PerfilPlanilha(
    colunas=(Coluna("auto", ("Série/AIT", "AIT"), identificador=True), Coluna("valor", ("Valor",)),
             Coluna("numero", ("Despesa",)), Coluna("obs", ("Observação",), obrigatoria=False)),
    validar=lambda d: ("Pendente", "") if d.get("valor") else ("Dados insuficientes", "sem valor"),
    linhas_cabecalho=(2, 1), coluna_resultado="numero")


def test_normalizar_ignora_acento_caixa_e_pontuacao():
    assert normalizar("Série/AIT ") == normalizar("serie ait") == "serieait"
    assert normalizar(None) == ""


def test_cabecalho_na_linha_2_com_fallback_na_1(tmp_path):
    l2 = planilha(tmp_path, ["Título qualquer"], ["SERIE / AIT", "valor", "Despesa"], ["auto-1", 10, None],
                  nome="l2.xlsx")
    leitura = ler_planilha(l2, PERFIL_L2)
    assert leitura.linha_cabecalho == 2 and [ln.auto for ln in leitura.linhas] == ["AUTO-1"]
    l1 = planilha(tmp_path, ["AIT", "Valor", "Despesa"], ["AUTO-2", 5, None], nome="l1.xlsx")
    assert ler_planilha(l1, PERFIL_L2).linha_cabecalho == 1
    with pytest.raises(PlanilhaInvalida, match="linha 2: faltam .*linha 1: faltam"):
        ler_planilha(planilha(tmp_path, ["x"], ["y"], nome="ruim.xlsx"), PERFIL_L2)


def test_coluna_de_resultado_existente_recebe_o_resultado(tmp_path):
    p = planilha(tmp_path, ["t"], ["AIT", "Valor", "Despesa"], ["AUTO-1", 10, None], ["AUTO-2", None, None])
    pr = PlanilhaResultado(p, tmp_path / "out", PERFIL_L2, status_comuns("Já lançada"))
    assert [ln.status for ln in pr.linhas] == ["Pendente", "Dados insuficientes"]
    assert [ln.auto for ln in pr.aptas()] == ["AUTO-1"]
    assert pr.registrar(ItemFila(3, "AUTO-1"), "8001", "PROCESSAR", ("X",)).confirmado
    ws = load_workbook(pr.saida).active
    assert ws.cell(3, pr.col_resultado).value == "8001" and pr.col_resultado == 3
    assert ws.cell(3, pr.col_status).value == "Concluída" and ws.cell(2, pr.col_status).value == "Status"


def test_cabecalho_flexivel_formula_e_classificacao(tmp_path):
    p = planilha(tmp_path, ["E-mail do Cliente", "Auto de Infração", "PLACA", "Código Cliente"],
                 ["a@b.example", "AUTO-0001", "RUA1A11", "C1"],
                 ["a@b.example", "AUTO-0002", "", "C1"],
                 ["sem-arroba", "AUTO-0003", "RUA1A11", "C1"],
                 ["a@b.example", "=A1", "RUA1A11", "C1"])
    pr = PlanilhaResultado(p, tmp_path / "out", FATURAMENTO.perfil, FATURAMENTO.status())
    assert [ln.status for ln in pr.linhas] == ["Pendente", "Dados insuficientes", "Fazer manualmente",
                                               "Dados insuficientes"]
    assert p.read_bytes() != pr.saida.read_bytes()  # o original não é alterado; o resultado é uma cópia


def test_coluna_ausente_cabecalho_e_auto_repetidos_bloqueiam(tmp_path):
    f = FATURAMENTO
    with pytest.raises(PlanilhaInvalida, match="ausentes"):
        PlanilhaResultado(planilha(tmp_path, ["Auto", "Placa", "Código"]), tmp_path, f.perfil, f.status())
    with pytest.raises(PlanilhaInvalida, match="repetido"):
        PlanilhaResultado(planilha(tmp_path, ["Auto", "Placa", "Código", "Email"],
                                   ["AUTO-0001", "RUA1A11", "C1", "a@b.example"],
                                   ["auto-0001", "RUA1A11", "C1", "a@b.example"]), tmp_path, f.perfil, f.status())
    with pytest.raises(PlanilhaInvalida, match="Cabeçalho repetido"):
        PlanilhaResultado(planilha(tmp_path, ["Auto", "Placa", "Código", "Email", "E-mail"]), tmp_path,
                          f.perfil, f.status())


def test_selecao_e_rodada_anterior_preservada(tmp_path):
    f = FATURAMENTO
    p = planilha(tmp_path, ["Auto", "Placa", "Código", "Email", "Status"],
                 ["AUTO-0001", "RUA1A11", "C1", "a@b.example", None],
                 ["AUTO-0002", "RUA1A11", "C1", "a@b.example", "Concluída"],
                 ["AUTO-0003", "RUA1A11", "C1", "a@b.example", None])
    pr = PlanilhaResultado(p, tmp_path / "out", f.perfil, f.status(), selecionadas={2, 3})
    assert [ln.auto for ln in pr.aptas()] == ["AUTO-0001"]   # 3 já rodou; 4 não foi marcada
    ws = load_workbook(pr.saida).active
    assert [ws.cell(i, 5).value for i in (2, 3, 4)] == ["Pendente", "Concluída", "Não selecionado"]


def test_registrar_grava_status_detalhe_e_resumo(tmp_path):
    f = FATURAMENTO
    p = planilha(tmp_path, ["Auto", "Placa", "Código", "Email"], ["AUTO-0001", "RUA1A11", "C1", "a@b.example"])
    pr = PlanilhaResultado(p, tmp_path / "out", f.perfil, f.status())
    item = ItemFila(2, "AUTO-0001")
    assert pr.conferir(item) and not pr.conferir(ItemFila(2, "AUTO-9"))
    assert pr.registrar(item, "Mais de um Resultado", "MAIS_DE_UM_RESULTADO", ("PESQUISA", "GRAVAR")).confirmado
    assert [pr.ws.cell(2, c).value for c in (pr.col_status, pr.col_resultado, pr.col_detalhe)] == \
        ["Verificar", "Mais de um Resultado", "Etapas: PESQUISA > GRAVAR"]
    pr.gravar_resumo("Demo", "FILA_CONCLUIDA")
    assert pr.contagem() == {"Verificar": 1}
    assert load_workbook(pr.saida)["Resumo Gerenciador"]["A5"].value == "Verificar"


# ---------------------------------------------------------------------- fluxo base
class FluxoUmPasso(FluxoBase):
    """Uma etapa sem efeito (LER) e uma com efeito (GRAVAR), como as automações de verdade."""
    sem_efeito = frozenset({"LER"})

    def sequencia(self, item, ctx, etapas):
        self.exigir_processar(self.passo("LER", {"auto": item.auto}, etapas), mensagem="Falha ao ler")
        dados = self.passo("GRAVAR", {"auto": item.auto}, etapas)
        self.exigir_processar(dados, mensagem="Falha ao gravar")
        ctx["efeito"] = "gravação"
        fim = self.passo("CONFERIR", {}, etapas)
        if fim["situacao"] != "PROCESSAR":
            raise FimLinha("Não conferiu")
        return "ok"


ITENS = (ItemFila(2, "A1"), ItemFila(3, "A2"))


def rodar(ex, destino=None, **kw):
    destino = destino or DestinoFalso()
    return FluxoUmPasso(ex, destino, **kw).executar_lote(ITENS), destino


def test_fila_concluida_e_eventos_de_passo():
    passos = []
    lote, dest = rodar(ExecutorFalso(), ao_passo=lambda item, etapa: passos.append((item.auto, etapa)))
    assert lote.motivo == "FILA_CONCLUIDA" and [g[1] for g in dest.gravados] == ["PROCESSAR"] * 2
    assert passos[:3] == [("A1", "LER"), ("A1", "GRAVAR"), ("A1", "CONFERIR")]


def test_erro_depois_do_ponto_sem_volta_vira_verificar():
    lote, dest = rodar(ExecutorFalso(CONFERIR={"situacao": "ERRO"}))
    assert dest.gravados[0][1] == "VERIFICAR" and "gravação feita" in dest.gravados[0][2]
    assert not lote.interrompido


def test_excecao_sem_efeito_e_erro_repetivel_com_efeito_para_a_fila():
    lote, dest = rodar(ExecutorFalso(LER=RuntimeError("x")))
    assert [g[1] for g in dest.gravados] == ["ERRO", "ERRO"] and not lote.interrompido
    lote, dest = rodar(ExecutorFalso(GRAVAR=RuntimeError("x")))
    assert lote.motivo == "EXECUCAO_INDETERMINADA" and len(dest.gravados) == 1
    assert dest.gravados[0][2].startswith("Estado incerto | etapa GRAVAR")


def test_retorno_invalido_e_situacao_desconhecida_param():
    lote, _ = rodar(ExecutorFalso(LER={"sem": "situacao"}))
    assert lote.motivo == "RETORNO_INVALIDO"
    lote, _ = rodar(ExecutorFalso(LER={"situacao": "QUALQUER"}))
    assert lote.motivo == "RETORNO_INVALIDO"


def test_interromper_lote_vira_verificar_e_segue():
    lote, dest = rodar(ExecutorFalso(GRAVAR={"situacao": "ERRO", "interromper_lote": True,
                                             "resultado_planilha": "conferir"}))
    assert dest.gravados[0][1] == "VERIFICAR" and "etapa GRAVAR" in dest.gravados[0][2]
    assert not lote.interrompido and len(dest.gravados) == 2


def test_linha_alterada_preparacao_e_parada():
    lote, dest = rodar(ExecutorFalso(), DestinoFalso(confere=False))
    assert lote.motivo == "LINHA_ALTERADA" and dest.gravados == []
    lote, _ = rodar(ExecutorFalso(PREPARACAO={"situacao": "ERRO", "resultado_planilha": "Login recusado"}))
    assert lote.motivo == "PREPARACAO_FALHOU" and lote.detalhe == "Login recusado"

    def antes(item):
        if item.auto == "A2":
            raise ParadaSolicitada

    ex = ExecutorFalso()
    lote, dest = rodar(ex, antes_linha=antes)
    assert lote.motivo == "PARADA_SOLICITADA" and len(lote.linhas) == 1 and ex.chamadas.count("LER") == 1


def test_apos_linha_que_falha_para_a_fila():
    def depois(r):
        raise OSError("disco")

    lote, _ = rodar(ExecutorFalso(), apos_linha=depois)
    assert lote.motivo == "REGISTRO_EXECUCAO_NAO_CONFIRMADO"


def test_limite_e_fila_vazia():
    lote = FluxoUmPasso(ExecutorFalso(), DestinoFalso()).executar_lote(ITENS, limite_itens=1)
    assert lote.motivo == "LIMITE_ATINGIDO" and len(lote.linhas) == 1
    assert FluxoUmPasso(ExecutorFalso(), DestinoFalso()).executar_lote(()).motivo == "FILA_VAZIA"
    with pytest.raises(ValueError):
        FluxoUmPasso(ExecutorFalso(), DestinoFalso()).executar_lote((ItemFila(2, "A"), ItemFila(3, "A")))


# ---------------------------------------------------------------------- catálogo e fichas
def test_catalogo_na_ordem_do_setor_e_obter():
    assert [f.chave for f in catalogo()] == ["CADASTRO", "DESPESA", "FATURAMENTO"]
    assert obter("despesa").chave == "DESPESA" and obter(" Cadastro ").nome == "Cadastro"
    with pytest.raises(KeyError):
        obter("nada")


def test_status_da_ficha_junta_comuns_e_especificos():
    s = FATURAMENTO.status()
    assert s["JA_FEITO"] == "Já faturado" and s["CONEXAO_PERDIDA"] == "Verificar" and s["PROCESSAR"] == "Concluída"


def test_validar_parametros(tmp_path):
    base = obter("despesa")
    ficha = Ficha(**{**base.__dict__, "parametros": (
        Parametro("pasta", "Pasta", "pasta"), Parametro("forn", "Fornecedor", "lista", ("A", "B")))})
    assert ficha.validar_parametros({}) == ["Escolha Pasta.", "Escolha Fornecedor."]
    assert ficha.validar_parametros({"pasta": str(tmp_path / "x"), "forn": "C"}) == [
        "Pasta: pasta não encontrada.", "Fornecedor: opção fora da lista."]
    assert ficha.validar_parametros({"pasta": str(tmp_path), "forn": "A"}) == []


@pytest.mark.parametrize("ficha", catalogo(), ids=lambda f: f.chave)
def test_exemplo_de_cada_ficha_le_sem_erro_e_traz_parametros_validos(ficha, tmp_path):
    caminho, params = ficha.gerar_exemplo(tmp_path, False)
    leitura = ler_planilha(caminho, ficha.perfil)
    assert leitura.linhas and any(ln.apta for ln in leitura.linhas)
    assert ficha.validar_parametros(params) == []
    assert {c for c, _ in ficha.colunas_tabela} <= {c.chave for c in ficha.perfil.colunas}


# ---------------------------------------------------------------- repetição, cópias e linhas resolvidas
CAB = ["Auto", "Placa", "Código", "Email"]


def linha(auto):
    return [auto, "RUA1A11", "C1", "a@b.example"]


def test_auto_repetido_com_pontuacao_diferente_e_barrado(tmp_path):
    p = planilha(tmp_path, CAB, linha("AUTO-0001"), linha("AUTO 0001"))
    with pytest.raises(PlanilhaInvalida, match="repetido"):
        ler_planilha(p, FATURAMENTO.perfil)


def test_repetir_roda_so_as_linhas_pedidas_e_preserva_as_outras(tmp_path):
    f = FATURAMENTO
    p = planilha(tmp_path, CAB, linha("AUTO-0001"), linha("AUTO-0002"), linha("AUTO-0003"))
    um = PlanilhaResultado(p, tmp_path / "out", f.perfil, f.status(), selecionadas={2, 3})
    um.registrar(ItemFila(2, "AUTO-0001"), "Boleto Titulo", "ERRO", ("PESQUISA",), "Explicação")
    um.registrar(ItemFila(3, "AUTO-0002"), "Verificar Cadastro", "NAO_ENCONTRADO", ("PESQUISA",))
    dois = PlanilhaResultado(um.saida, tmp_path / "out", f.perfil, f.status(), selecionadas={2}, repetir={2})
    assert [ln.auto for ln in dois.aptas()] == ["AUTO-0001"] and dois.saida != um.saida
    assert dois.saida.name.count("resultado_") == 1   # a cópia da cópia mantém o nome da planilha original
    status = [dois.ws.cell(r, dois.col_status).value for r in (2, 3, 4)]
    assert status == ["Erro", "Verificar", "Não selecionado"]   # a repetida só muda quando rodar
    lidas = ler_planilha(um.saida, f.perfil).linhas
    assert (lidas[0].anterior, lidas[0].resultado_anterior, lidas[0].detalhe_anterior) == \
        ("Erro", "Boleto Titulo", "Explicação")
    assert not lidas[0].apta and lidas[2].apta   # "Não selecionado" pode rodar depois


def test_ja_lancada_com_complemento_conta_como_ja_lancada(tmp_path):
    f = FATURAMENTO
    p = planilha(tmp_path, CAB, linha("AUTO-0001"))
    pr = PlanilhaResultado(p, tmp_path / "out", f.perfil, f.status())
    pr.registrar(ItemFila(2, "AUTO-0001"), "7001", "JA_FEITO", (), complemento="Fornecedor 01/12/2026 R$10,00")
    assert pr.ws.cell(2, pr.col_status).value == "Já faturado Fornecedor 01/12/2026 R$10,00"
    assert pr.contagem() == {"Já faturado": 1}


def test_placa_antiga_e_mercosul_do_mesmo_veiculo():
    from gerenciador.nucleo.texto import mesma_placa
    assert mesma_placa("RUA1A11", "RUA1011") and mesma_placa("rua-1011", "RUA1011")
    assert not mesma_placa("RUA1A11", "RUA1111") and not mesma_placa("", "")


def test_resolvida_some_quando_a_linha_roda_de_novo(tmp_path):
    from gerenciador.interface import historico
    from gerenciador.nucleo.config import Config
    from gerenciador.nucleo.diario import Diario
    cfg = Config(pasta_saida=tmp_path)
    historico.resolver(cfg, "DESPESA", ["TESTE_AUTO_001"], "feito à mão")
    assert historico.resolvidas(cfg, "DESPESA")["TESTE_AUTO_001"][2] == "feito à mão"
    assert historico.resolvidas(cfg, "CADASTRO") == {}
    d = Diario(cfg.banco, automacao="DESPESA")
    d.iniciar("TESTE_AUTO_001")
    d.fechar()
    assert historico.resolvidas(cfg, "DESPESA") == {}


def test_fila_nao_comeca_se_a_linha_marcada_mudou_no_arquivo(tmp_path):
    from gerenciador.controlador import FilaBloqueada, executar
    from gerenciador.nucleo.config import Config
    p = planilha(tmp_path, CAB, linha("AUTO-0001"), linha("AUTO-0002"))
    lidas = {ln.linha: ln.assinatura() for ln in ler_planilha(p, FATURAMENTO.perfil).linhas}
    wb = load_workbook(p)
    wb.active["C2"] = "C999"
    wb.save(p)
    with pytest.raises(FilaBloqueada, match="mudou"):
        executar(FATURAMENTO, p, Config(pasta_saida=tmp_path / "s"), selecionadas={2}, esperadas={2: lidas[2]},
                 console=False)
    assert not list((tmp_path / "s").rglob("resultado_*.xlsx"))
