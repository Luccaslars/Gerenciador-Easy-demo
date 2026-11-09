"""Testa as regras de controle de estado do pipeline sem abrir navegador."""
from faturamento.config import Config
from faturamento.erros import ErroTransitorio, JaFaturado, Pendencia
from faturamento.historico import Historico
from faturamento.modelos import ItemPlanilha, Resultado, Status
from faturamento.pipeline import Etapa, processar_item

CFG = Config(max_tentativas=3, espera_base_s=0)


def etapas(*funcoes):
    return [Etapa(f"E{i}", f) for i, f in enumerate(funcoes, start=1)]


def item():
    return ItemPlanilha(linha=2, ait="AIT-1")


def test_tudo_certo_conclui():
    executadas = []
    r = processar_item(item(), etapas(lambda c: executadas.append(1), lambda c: executadas.append(2)), CFG, None)
    assert r.status is Status.CONCLUIDO
    assert executadas == [1, 2]


def test_erro_transitorio_e_repetido_ate_dar_certo():
    chamadas = {"n": 0}

    def instavel(ctx):
        chamadas["n"] += 1
        if chamadas["n"] < 3:
            raise ErroTransitorio("503")

    seguinte = []
    r = processar_item(item(), etapas(instavel, lambda c: seguinte.append(True)), CFG, None)
    assert r.status is Status.CONCLUIDO
    assert chamadas["n"] == 3 and seguinte == [True]


def test_erro_transitorio_persistente_vira_erro_e_para_o_item():
    seguinte = []

    def sempre_falha(ctx):
        raise ErroTransitorio("503")

    r = processar_item(item(), etapas(sempre_falha, lambda c: seguinte.append(True)), CFG, None)
    assert r.status is Status.ERRO and "3 tentativas" in r.mensagem and r.etapa == "E1"
    assert seguinte == []  # a etapa seguinte não roda


def test_pendencia_nao_e_repetida():
    chamadas = {"n": 0}

    def regra(ctx):
        chamadas["n"] += 1
        raise Pendencia("sem contrato")

    r = processar_item(item(), etapas(regra), CFG, None)
    assert r.status is Status.PENDENCIA and chamadas["n"] == 1


def test_ja_faturado_e_pulado():
    def faturado(ctx):
        raise JaFaturado("já faturado")

    assert processar_item(item(), etapas(faturado), CFG, None).status is Status.JA_FATURADO


def test_historico_impede_reprocessar_concluido_mas_permite_repetir_erro(tmp_path):
    h = Historico(tmp_path / "h.sqlite3")
    ex = h.iniciar_execucao("x.xlsx")
    h.registrar(ex, Resultado(2, "AIT-OK", Status.CONCLUIDO, "ok", fatura="FT-0001"))
    h.registrar(ex, Resultado(3, "AIT-ERRO", Status.ERRO, "falhou"))

    rodou = []
    r = processar_item(ItemPlanilha(2, "AIT-OK"), etapas(lambda c: rodou.append(1)), CFG, None, h)
    assert r.status is Status.JA_FATURADO and rodou == []

    processar_item(ItemPlanilha(3, "AIT-ERRO"), etapas(lambda c: rodou.append(1)), CFG, None, h)
    assert rodou == [1]
