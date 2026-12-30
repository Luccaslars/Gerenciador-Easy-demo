"""Fluxo do Faturamento com executor e destino falsos (sem navegador)."""
import pytest
from conftest import OK, PRONTO, DestinoFalso, ExecutorFalso

from gerenciador.automacoes.faturamento.fluxo import FluxoFaturamento
from gerenciador.automacoes.faturamento.regras import classificar_faturamento
from gerenciador.nucleo.fluxo import ItemFila

DADOS = {"placa": "AAA1A11", "codigo": "C100", "email": "a@b.example"}
ITEM = ItemFila(2, "AUTO-1", DADOS)
ITEM2 = ItemFila(3, "AUTO-2", DADOS)
Destino = DestinoFalso


class Executor(ExecutorFalso):
    """Responde cada etapa com o padrão de sucesso; `respostas` sobrescreve etapas específicas."""
    def __init__(self, pesquisa=None, **respostas):
        super().__init__(**respostas)
        self.pesquisa = pesquisa or {"situacao": "PROCESSAR", "filial": "CENTRO",
                                     "situacao_contrato": "COM_CONTRATO", "situacao_lct": "COM_LCT"}

    def padrao(self, etapa, p):
        padrao = {
            **PRONTO,
            "PESQUISA": self.pesquisa, "DOCUMENTOS": OK,
            "CONTRATO": {**OK, "resultado": "SEM_ALTERACAO" if p.get("acao_lct") == "OK" else
                         "LCT_LANCADO" if p.get("acao_lct") == "LANCAR" else "LCT_CANCELADO"},
            "FATURAMENTO": {**OK, "fatura": "FT-1"}, "GERAR_BOLETO": OK, "FINALIZAR_BOLETO": OK,
            "SALVAR_PDF": {**OK, "auto": p.get("auto"), "pdf_validado": True, "arquivo_novo_confirmado": True,
                           "caminho_pdf": "b.pdf"},
            "ANEXO": {**OK, "resultado": "ANEXO_OK", "boleto_encontrado": True},
            "EMAIL": {**OK, "resultado": "EMAIL_OK", "email_enviado": True},
        }
        if etapa == "CLASSIFICACAO":
            return classificar_faturamento(**p)
        return padrao[etapa]


def rodar(executor, destino=None, itens=(ITEM,)):
    destino = destino or Destino()
    return FluxoFaturamento(executor, destino).executar_lote(tuple(itens)), destino


def test_padrao_completo():
    ex = Executor()
    lote, dest = rodar(ex)
    assert dest.gravados == [("AUTO-1", "PROCESSAR", "Boleto Gerado e Enviado")]
    assert ex.chamadas == ["PREPARACAO", "PESQUISA", "CLASSIFICACAO", "DOCUMENTOS", "CONTRATO", "FATURAMENTO",
                           "GERAR_BOLETO", "SALVAR_PDF", "FINALIZAR_BOLETO", "ANEXO", "EMAIL"]
    assert not lote.interrompido


@pytest.mark.parametrize("erro", ["CLIENTE_NAO_ENCONTRADO", "AUTO_NAO_ENCONTRADO_FATURA"])
def test_padrao_sem_cliente_ou_sem_item_vira_faturamento_manual_sem_plano_b(erro):
    ex = Executor(pesquisa={"situacao": "PROCESSAR", "filial": "CENTRO", "situacao_contrato": "COM_CONTRATO",
                            "situacao_lct": "SEM_LCT"},
                  FATURAMENTO={"situacao": "ERRO", "resultado_planilha": "Registro Inexistente", "erro": erro})
    itens = (ITEM, ITEM2)
    lote, dest = rodar(ex, itens=itens)
    situacao, resultado = dest.gravados[0][1:]
    assert situacao == "VERIFICAR" and resultado.startswith("Faturamento Manual |")
    assert "nada faturado" in resultado and "Lcto lançado nesta linha" in resultado
    # Nada de refazer como AVULSO nem de mexer no contrato depois do faturamento
    assert ex.chamadas.count("CONTRATO") == 2 and ex.chamadas.count("FATURAMENTO") == 2
    assert "GERAR_BOLETO" not in ex.chamadas[:ex.chamadas.index("RECUPERAR_AMBIENTE")]
    assert not lote.interrompido and len(dest.gravados) == 2


@pytest.mark.parametrize("texto", ["Falta Documento da Infração", "Boleto anterior anexado"])
def test_documentos_reprovados_param_antes_do_contrato(texto):
    ex = Executor(DOCUMENTOS={"situacao": "VERIFICAR", "resultado_planilha": texto, "detalhe": "Nada foi faturado"})
    lote, dest = rodar(ex, itens=(ITEM, ITEM2))
    assert [g[1:] for g in dest.gravados] == [("VERIFICAR", texto)] * 2 and not lote.interrompido
    assert dest.detalhes == ["Nada foi faturado"] * 2
    assert not {"CONTRATO", "FATURAMENTO"} & set(ex.chamadas)


def test_cliente_do_avulso_diferente_nao_fatura():
    ex = Executor(FATURAMENTO={"situacao": "VERIFICAR", "resultado_planilha": "Cliente do Avulso Não Confirmado"})
    lote, dest = rodar(ex)
    assert dest.gravados[0][1:] == ("VERIFICAR", "Cliente do Avulso Não Confirmado")
    assert "GERAR_BOLETO" not in ex.chamadas and not lote.interrompido


def test_avulso_sem_registro_continua_erro_comum():
    ex = Executor(pesquisa={"situacao": "PROCESSAR", "filial": "VALE", "situacao_contrato": "SEM_CONTRATO",
                            "situacao_lct": "SEM_LCT"},
                  FATURAMENTO={"situacao": "ERRO", "resultado_planilha": "Registro Inexistente",
                               "erro": "CLIENTE_NAO_ENCONTRADO"})
    lote, dest = rodar(ex)
    assert dest.gravados[0][1] == "ERRO" and not lote.interrompido


def test_contrato_nao_confirmado_vira_verificar_e_a_fila_segue():
    ex = Executor(pesquisa={"situacao": "PROCESSAR", "filial": "CENTRO", "situacao_contrato": "COM_CONTRATO",
                            "situacao_lct": "SEM_LCT"},
                  CONTRATO={"situacao": "ERRO", "resultado": "RETORNO_NAO_CONFIRMADO", "interromper_lote": True,
                            "resultado_planilha": "Lcto esperado: LANCADO"})
    itens = (ITEM, ITEM2)
    lote, dest = rodar(ex, itens=itens)
    assert dest.gravados[0][1] == "VERIFICAR" and dest.gravados[0][2].startswith("Contrato não confirmado")
    assert ex.chamadas.count("CONTRATO") == 2 and "FATURAMENTO" not in ex.chamadas
    assert not lote.interrompido


def test_conexao_perdida_na_pesquisa_recupera_e_segue():
    ex = Executor(pesquisa={"situacao": "CONEXAO_PERDIDA", "erro": "SESSAO_EXPIRADA"})
    itens = (ITEM, ITEM2)
    lote, dest = rodar(ex, itens=itens)
    assert dest.gravados[0][1:] == ("CONEXAO_PERDIDA", "Conexão Perdida | etapa PESQUISA")
    assert ex.chamadas.count("RECUPERAR_AMBIENTE") == 2 and not lote.interrompido


def test_falha_conhecida_depois_da_fatura_vira_verificar_nunca_erro_repetivel():
    ex = Executor(ANEXO={"situacao": "ERRO", "resultado_planilha": "Falha ao Anexar Boleto"})
    itens = (ITEM, ITEM2)
    lote, dest = rodar(ex, itens=itens)
    assert dest.gravados[0][1] == "VERIFICAR" and "fatura FT-1 incluída" in dest.gravados[0][2]
    assert not lote.interrompido and len(dest.gravados) == 2


@pytest.mark.parametrize("situacao,esperado", [
    ("SEM_REGISTRO", ("NAO_ENCONTRADO", "Verificar Cadastro")),
    ("MULTIPLO", ("MAIS_DE_UM_RESULTADO", "Mais de um Resultado")),
    ("JA_FATURADO", ("JA_FEITO", "Já Faturado")),
    ("JA_FATURADO_LOTE", ("JA_FEITO", "Avulso Faturado em Lote")),
    ("BOLETO_TITULO", ("ERRO", "Boleto Titulo")),
    ("MULTA_CANCELADA", ("MULTA_CANCELADA", "Multa Cancelada")),
])
def test_resultados_da_pesquisa_encerram_a_linha_sem_faturar(situacao, esperado):
    ex = Executor(pesquisa={"situacao": situacao})
    lote, dest = rodar(ex)
    assert dest.gravados[0][1:] == esperado
    assert "FATURAMENTO" not in ex.chamadas and not lote.interrompido


def test_erro_conhecido_grava_recupera_ambiente_e_segue_a_fila():
    ex = Executor(pesquisa={"situacao": "PROCESSAR", "filial": "NOVA", "situacao_contrato": "COM_CONTRATO",
                            "situacao_lct": "COM_LCT"})
    itens = (ITEM, ITEM2)
    lote, dest = rodar(ex, itens=itens)
    assert [g[1] for g in dest.gravados] == ["ERRO", "ERRO"]
    assert ex.chamadas.count("RECUPERAR_AMBIENTE") == 2 and not lote.interrompido


def test_estado_incerto_para_a_fila_e_nao_repete_nada():
    ex = Executor(EMAIL={"situacao": "ERRO", "resultado": "ENVIO_EMAIL_INDETERMINADO",
                         "resultado_planilha": "Email Pendente de Confirmação"})
    itens = (ITEM, ITEM2)
    lote, dest = rodar(ex, itens=itens)
    assert lote.interrompido and lote.motivo == "ESTADO_INDETERMINADO"
    assert dest.gravados[0][1] == "VERIFICAR" and dest.gravados[0][2].startswith("Estado incerto | etapa EMAIL")
    assert len(dest.gravados) == 1 and ex.chamadas.count("EMAIL") == 1  # AUTO-2 não roda; nada é repetido


def test_excecao_em_etapa_com_efeito_para_a_fila():
    lote, _ = rodar(Executor(CONTRATO=RuntimeError("caiu no meio")))
    assert lote.interrompido and lote.motivo == "EXECUCAO_INDETERMINADA"


def test_excecao_na_classificacao_nao_para_a_fila():
    lote, dest = rodar(Executor(CLASSIFICACAO=RuntimeError("bug")))
    assert dest.gravados[0][1] == "ERRO" and not lote.interrompido


def test_pdf_nao_confirmado_vira_verificar_sem_anexar_nem_enviar():
    ex = Executor(SALVAR_PDF={**OK, "auto": "AUTO-1", "pdf_validado": True, "arquivo_novo_confirmado": False,
                              "caminho_pdf": "b.pdf"})
    lote, dest = rodar(ex)
    assert dest.gravados[0][1] == "VERIFICAR" and dest.gravados[0][2].startswith("Boleto não confirmado")
    assert "ANEXO" not in ex.chamadas and "EMAIL" not in ex.chamadas and not lote.interrompido


def test_resultado_nao_gravado_para_a_fila():
    lote, _ = rodar(Executor(), Destino(confirma=False))
    assert lote.interrompido and lote.motivo == "RESULTADO_NAO_REGISTRADO"


def test_recuperacao_nao_confirmada_para_a_fila():
    ex = Executor(pesquisa={"situacao": "BOLETO_TITULO"},
                  RECUPERAR_AMBIENTE={"situacao": "ERRO", "multas_ok": False})
    lote, _ = rodar(ex)
    assert lote.interrompido and lote.motivo == "RECUPERACAO_NAO_CONFIRMADA"


def test_autos_repetidos_na_fila_sao_recusados():
    with pytest.raises(ValueError):
        rodar(Executor(), itens=(ITEM, ItemFila(3, "AUTO-1", DADOS)))
