"""Fluxo e planilha da Despesa com executor e destino falsos (sem navegador)."""
from datetime import date

import pytest
from conftest import OK, DestinoFalso, ExecutorFalso

from gerenciador.automacoes.despesa.ficha import validar
from gerenciador.automacoes.despesa.fluxo import FluxoDespesa
from gerenciador.nucleo.fluxo import ItemFila

DADOS = {"vencimento_txt": "20/12/2026", "valor_txt": "195,23"}
ITENS = (ItemFila(3, "AUTO-1", DADOS), ItemFila(4, "AUTO-2", DADOS))
FORNECEDOR = "F001 - Despachante Demo"


class Executor(ExecutorFalso):
    def padrao(self, etapa, p):
        if etapa == "CONFIRMAR_DESPESA":
            return {**OK, "numero": "8001"}
        return super().padrao(etapa, p)


def rodar(ex, itens=ITENS):
    destino = DestinoFalso()
    lote = FluxoDespesa(ex, destino, parametros={"fornecedor": FORNECEDOR}).executar_lote(itens)
    return lote, destino


def test_lancamento_completo_grava_o_numero():
    ex = Executor()
    lote, dest = rodar(ex, ITENS[:1])
    assert dest.gravados == [("AUTO-1", "PROCESSAR", "8001")]
    assert ex.chamadas == ["PREPARACAO", "PESQUISA_DESPESA", "ABRIR_DETALHES", "PREENCHER", "ALTERAR",
                           "CONFIRMAR_DESPESA", "CONFERIR_LANCADA"]
    assert ex.params("PREENCHER") == {"auto": "AUTO-1", "fornecedor": FORNECEDOR, "vencimento": "20/12/2026",
                                      "liquido": "195,23"}
    assert lote.linhas[0].info == {"despesa": "8001"}


def test_numero_atrasado_reconfere_pela_pesquisa():
    ex = Executor(CONFIRMAR_DESPESA={**OK, "numero": ""}, RECONFERIR_DESPESA={**OK, "numero": "8003"})
    _, dest = rodar(ex, ITENS[:1])
    assert dest.gravados == [("AUTO-1", "PROCESSAR", "8003")]


def test_numero_que_nao_aparece_vira_confirmar_lancamento_e_a_fila_segue():
    ex = Executor(CONFIRMAR_DESPESA=OK, RECONFERIR_DESPESA=OK)
    lote, dest = rodar(ex)
    assert dest.gravados[0][1] == "CONFIRMAR_LANCAMENTO" and dest.gravados[0][2].startswith("Despesa enviada")
    assert not lote.interrompido and ex.chamadas.count("ALTERAR") == 2


@pytest.mark.parametrize("pesquisa,esperado", [
    ({"situacao": "JA_LANCADA", "numero": "7001"}, ("JA_FEITO", "7001")),
    ({"situacao": "JA_LANCADA"}, ("JA_FEITO", "Já Lançada")),
    ({"situacao": "SEM_REGISTRO"}, ("NAO_ENCONTRADO", "Verificar Cadastro")),
    ({"situacao": "MULTIPLO"}, ("MAIS_DE_UM_RESULTADO", "Mais de um Resultado")),
    ({"situacao": "MULTA_CANCELADA"}, ("MULTA_CANCELADA", "Multa Cancelada")),
    ({"situacao": "CONEXAO_PERDIDA"}, ("CONEXAO_PERDIDA", "Conexão Perdida | etapa PESQUISA_DESPESA")),
])
def test_pesquisa_encerra_a_linha_sem_lancar(pesquisa, esperado):
    ex = Executor(PESQUISA_DESPESA=pesquisa)
    lote, dest = rodar(ex, ITENS[:1])
    assert dest.gravados[0][1:] == esperado and "ALTERAR" not in ex.chamadas and not lote.interrompido


def test_aviso_de_orgao_antes_do_envio_e_verificar_e_a_fila_segue():
    aviso = {"situacao": "VERIFICAR", "resultado_planilha": "Falta Órgão Autuador"}
    ex = Executor(ALTERAR=lambda p: aviso if p["auto"] == "AUTO-1" else {**OK, "enviado": True})
    lote, dest = rodar(ex)
    assert dest.gravados[0][1:] == ("VERIFICAR", "Falta Órgão Autuador")
    assert dest.gravados[1][1] == "PROCESSAR" and not lote.interrompido


def test_falha_antes_do_alterar_e_erro_repetivel():
    ex = Executor(PREENCHER={"situacao": "ERRO", "resultado_planilha": "Formulário não conferiu"})
    lote, dest = rodar(ex)
    assert dest.gravados[0][1:] == ("ERRO", "Formulário não conferiu") and not lote.interrompido


def test_recusa_depois_do_alterar_e_estado_incerto():
    ex = Executor(CONFIRMAR_DESPESA={"situacao": "ERRO", "resultado": "RECUSA_INDETERMINADA",
                                     "resultado_planilha": "Sistema recusou depois do envio"})
    lote, dest = rodar(ex)
    assert lote.interrompido and lote.motivo == "ESTADO_INDETERMINADO" and len(dest.gravados) == 1
    assert dest.gravados[0][1] == "VERIFICAR"


LIDA = {**OK, "fornecedor": FORNECEDOR, "vencimento": "20/12/2026", "liquido": "195,23"}


def test_ja_lancada_traz_fornecedor_vencimento_e_valor_no_status():
    ex = Executor(PESQUISA_DESPESA={"situacao": "JA_LANCADA", "numero": "7001"}, LER_DESPESA=LIDA)
    _, dest = rodar(ex, ITENS[:1])
    assert dest.complementos == ["Despachante Demo 20/12/2026 R$195,23"] and "ALTERAR" not in ex.chamadas


def test_so_a_primeira_despesa_da_fila_e_conferida():
    ex = Executor(CONFERIR_LANCADA=LIDA)
    lote, dest = rodar(ex)
    assert ex.chamadas.count("CONFERIR_LANCADA") == 1 and not lote.interrompido
    assert dest.detalhes == ["Primeira despesa da fila conferida no sistema", ""]


def test_primeira_despesa_diferente_da_planilha_para_a_fila_sem_virar_estado_incerto():
    lote, dest = rodar(Executor(CONFERIR_LANCADA={**LIDA, "liquido": "19,52"}))
    assert lote.interrompido and lote.motivo == "DESPESA_DIFERENTE" and len(dest.gravados) == 1
    assert dest.gravados[0][1:] == ("VERIFICAR", "8001") and "esperado 195,23, lido 19,52" in dest.detalhes[0]


def test_pagina_ilegivel_deixa_a_conferencia_para_a_proxima_ate_tres_vezes():
    itens = tuple(ItemFila(n, f"AUTO-{n}", DADOS) for n in range(3, 9))
    ex = Executor(CONFERIR_LANCADA={"situacao": "ERRO"})
    lote, dest = rodar(ex, itens)
    assert ex.chamadas.count("CONFERIR_LANCADA") == 3 and not lote.interrompido
    assert [g[1] for g in dest.gravados] == ["PROCESSAR"] * 6


def test_popup_desconhecido_antes_do_envio_vira_verificar_e_a_fila_segue():
    aviso = {"situacao": "VERIFICAR", "resultado_planilha": "Popup desconhecido", "detalhe": "Aviso: ?"}
    lote, dest = rodar(Executor(ALTERAR=aviso))
    assert [g[1:] for g in dest.gravados] == [("VERIFICAR", "Popup desconhecido")] * 2 and not lote.interrompido


def test_retorno_indeterminado_no_alterar_para_a_fila():
    ex = Executor(ALTERAR={"situacao": "ERRO", "resultado": "ALTERAR_INDETERMINADO",
                           "resultado_planilha": "Popup desconhecido no Alterar | ?"})
    lote, _ = rodar(ex)
    assert lote.motivo == "ESTADO_INDETERMINADO"


def test_excecao_no_alterar_para_a_fila_e_na_pesquisa_nao():
    lote, _ = rodar(Executor(ALTERAR=RuntimeError("caiu")))
    assert lote.motivo == "EXECUCAO_INDETERMINADA"
    lote, dest = rodar(Executor(PESQUISA_DESPESA=RuntimeError("caiu")))
    assert [g[1] for g in dest.gravados] == ["ERRO", "ERRO"] and not lote.interrompido


@pytest.mark.parametrize("valor,venc,status", [
    (195.23, date(2026, 12, 20), "Pendente"),
    ("1.234,50", "20/12/2026", "Pendente"),
    (10.555, date(2026, 12, 20), "Dados insuficientes"),   # nunca arredonda
    (0, date(2026, 12, 20), "Dados insuficientes"),
    (10, "32/12/2026", "Dados insuficientes"),
])
def test_validacao_da_planilha(valor, venc, status):
    d = {"auto": "AUTO-1", "valor": valor, "vencimento": venc}
    assert validar(d)[0] == status
    if status == "Pendente":
        assert d["vencimento_txt"] == "20/12/2026" and "," in d["valor_txt"]
