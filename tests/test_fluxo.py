"""Regras de controle do fluxo, com executor e destino falsos (sem navegador)."""
import pytest

from faturamento.fluxo import ConfirmacaoResultado, FluxoFaturamento, ItemFila
from faturamento.regras import classificar_faturamento

ITEM = ItemFila(2, "AUTO-1", "AAA1A11", "C100")
OK = {"situacao": "PROCESSAR"}


class Destino:
    def __init__(self, confirma=True):
        self.gravados, self.confirma = [], confirma

    def conferir(self, item):
        return True

    def registrar(self, item, resultado, situacao, etapas):
        self.gravados.append((item.auto, situacao, resultado))
        return ConfirmacaoResultado(item.linha, self.confirma)


class Executor:
    """Responde cada etapa com o padrão de sucesso; `respostas` sobrescreve etapas específicas."""
    def __init__(self, pesquisa=None, **respostas):
        self.chamadas, self.respostas = [], respostas
        self.pesquisa = pesquisa or {"situacao": "PROCESSAR", "filial": "CENTRO",
                                     "situacao_contrato": "COM_CONTRATO", "situacao_lct": "COM_LCT"}

    def executar(self, etapa, p):
        self.chamadas.append(etapa)
        if etapa in self.respostas:
            r = self.respostas[etapa]
            if isinstance(r, Exception):
                raise r
            return r(p) if callable(r) else r
        padrao = {
            "PREPARACAO": {"situacao": "PRONTO", "avisos_verificados": True},
            "PESQUISA": self.pesquisa,
            "CONTRATO": {**OK, "resultado": "SEM_ALTERACAO" if p.get("acao_lct") == "OK" else
                         "LCT_LANCADO" if p.get("acao_lct") == "LANCAR" else "LCT_CANCELADO"},
            "FATURAMENTO": {**OK, "fatura": "FT-1"}, "GERAR_BOLETO": OK, "FINALIZAR_BOLETO": OK,
            "SALVAR_PDF": {**OK, "auto": p.get("auto"), "pdf_validado": True, "arquivo_novo_confirmado": True,
                           "caminho_pdf": "b.pdf"},
            "ANEXO": {**OK, "resultado": "ANEXO_OK", "boleto_encontrado": True},
            "EMAIL": {**OK, "resultado": "EMAIL_OK", "email_enviado": True},
            "RECUPERAR_AMBIENTE": {"situacao": "PRONTO", "multas_ok": True},
        }
        padrao["CONTRATO_AVULSO"] = padrao["CONTRATO"]
        padrao["FATURAMENTO_AVULSO"] = {**OK, "fatura": "FT-2"}
        if etapa in ("CLASSIFICACAO", "RECLASSIFICACAO_AVULSO"):
            return classificar_faturamento(**p)
        return padrao[etapa]


def rodar(executor, destino=None, itens=(ITEM,)):
    destino = destino or Destino()
    return FluxoFaturamento(executor, destino).executar_lote(tuple(itens)), destino


def test_padrao_completo():
    ex = Executor()
    lote, dest = rodar(ex)
    assert dest.gravados == [("AUTO-1", "PROCESSAR", "Boleto Gerado e Enviado")]
    assert ex.chamadas == ["PREPARACAO", "PESQUISA", "CLASSIFICACAO", "CONTRATO", "FATURAMENTO", "GERAR_BOLETO",
                           "SALVAR_PDF", "FINALIZAR_BOLETO", "ANEXO", "EMAIL"]
    assert not lote.interrompido


def test_registro_inexistente_refaz_como_avulso_e_cancela_lcto():
    ex = Executor(FATURAMENTO={"situacao": "ERRO", "resultado_planilha": "Registro Inexistente", "fallback_avulso": True})
    lote, dest = rodar(ex)
    assert dest.gravados[0][1] == "PROCESSAR"
    i = ex.chamadas.index("RECLASSIFICACAO_AVULSO")
    assert ex.chamadas[i:i + 3] == ["RECLASSIFICACAO_AVULSO", "CONTRATO_AVULSO", "FATURAMENTO_AVULSO"]
    assert lote.linhas[0].tipo_faturamento == "AVULSO" and lote.linhas[0].fatura == "FT-2"


@pytest.mark.parametrize("situacao,esperado", [
    ("SEM_REGISTRO", ("NAO_ENCONTRADO", "Verificar Cadastro")),
    ("MULTIPLO", ("MAIS_DE_UM_RESULTADO", "Mais de um Resultado")),
    ("JA_FATURADO", ("JA_FATURADO", "Já Faturado")),
    ("JA_FATURADO_LOTE", ("JA_FATURADO", "Avulso Faturado em Lote")),
    ("BOLETO_TITULO", ("ERRO", "Boleto Titulo")),
])
def test_resultados_da_pesquisa_encerram_a_linha_sem_faturar(situacao, esperado):
    ex = Executor(pesquisa={"situacao": situacao})
    lote, dest = rodar(ex)
    assert dest.gravados[0][1:] == esperado
    assert "FATURAMENTO" not in ex.chamadas and not lote.interrompido


def test_erro_conhecido_grava_recupera_ambiente_e_segue_a_fila():
    ex = Executor(pesquisa={"situacao": "PROCESSAR", "filial": "NOVA", "situacao_contrato": "COM_CONTRATO",
                            "situacao_lct": "COM_LCT"})
    itens = (ITEM, ItemFila(3, "AUTO-2", "AAA1A11", "C100"))
    lote, dest = rodar(ex, itens=itens)
    assert [g[1] for g in dest.gravados] == ["ERRO", "ERRO"]
    assert ex.chamadas.count("RECUPERAR_AMBIENTE") == 2 and not lote.interrompido


def test_estado_incerto_para_a_fila_e_nao_repete_nada():
    ex = Executor(EMAIL={"situacao": "ERRO", "resultado": "ENVIO_EMAIL_INDETERMINADO",
                         "resultado_planilha": "Email Pendente de Confirmação"})
    itens = (ITEM, ItemFila(3, "AUTO-2", "AAA1A11", "C100"))
    lote, dest = rodar(ex, itens=itens)
    assert lote.interrompido and lote.motivo == "ESTADO_INDETERMINADO"
    assert len(dest.gravados) == 1 and ex.chamadas.count("EMAIL") == 1  # AUTO-2 não roda; nada é repetido


def test_excecao_em_etapa_com_efeito_para_a_fila():
    lote, _ = rodar(Executor(CONTRATO=RuntimeError("caiu no meio")))
    assert lote.interrompido and lote.motivo == "EXECUCAO_INDETERMINADA"


def test_excecao_na_classificacao_nao_para_a_fila():
    lote, dest = rodar(Executor(CLASSIFICACAO=RuntimeError("bug")))
    assert dest.gravados[0][1] == "ERRO" and not lote.interrompido


def test_pdf_nao_confirmado_para_a_fila():
    ex = Executor(SALVAR_PDF={**OK, "auto": "AUTO-1", "pdf_validado": True, "arquivo_novo_confirmado": False,
                              "caminho_pdf": "b.pdf"})
    lote, _ = rodar(ex)
    assert lote.interrompido and lote.motivo == "PDF_NAO_CONFIRMADO" and "ANEXO" not in ex.chamadas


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
        rodar(Executor(), itens=(ITEM, ItemFila(3, "AUTO-1", "AAA1A11", "C100")))
