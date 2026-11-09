import pytest

from faturamento.regras import classificar_faturamento as cf


@pytest.mark.parametrize("filial,contrato,lct,tipo,acao", [
    ("CENTRO", "COM_CONTRATO", "COM_LCT", "PADRAO", "OK"),
    ("CENTRO", "COM_CONTRATO", "SEM_LCT", "PADRAO", "LANCAR"),
    ("VALE", "SEM_CONTRATO", "SEM_LCT", "AVULSO", "OK"),
    ("VALE", "SEM_CONTRATO", "COM_LCT", "AVULSO", "CANCELAR"),
    ("ASSINATURA", "COM_CONTRATO", "COM_LCT", "AVULSO", "CANCELAR"),  # filial sempre avulsa
])
def test_tipo_e_acao_do_lcto(filial, contrato, lct, tipo, acao):
    r = cf(filial, contrato, lct)
    assert (r["situacao"], r["tipo_faturamento"], r["acao_lct"]) == ("PROCESSAR", tipo, acao)


def test_filial_define_dados_da_fatura():
    r = cf("ASSINATURA", "COM_CONTRATO", "SEM_LCT")
    assert r["motivo_avulso"] == "FILIAL_AVULSA" and r["tratamento_avulso"] == "DESCONTO"
    assert cf("LITORAL", "COM_CONTRATO", "COM_LCT")["banco_fatura"] == "Banco Exemplo / CC 0002"


def test_registro_inexistente_forca_avulso_mesmo_com_contrato():
    r = cf("CENTRO", "COM_CONTRATO", "COM_LCT", "REGISTRO_INEXISTENTE")
    assert (r["tipo_faturamento"], r["motivo_avulso"], r["acao_lct"]) == ("AVULSO", "REGISTRO_INEXISTENTE", "CANCELAR")


def test_entrada_normalizada():
    assert cf(" centro ", "com_contrato", "com_lct")["tipo_faturamento"] == "PADRAO"


@pytest.mark.parametrize("args,erro", [
    (("NOVA-FILIAL", "COM_CONTRATO", "COM_LCT"), "FILIAL_NAO_MAPEADA"),
    (("CENTRO", "???", "COM_LCT"), "SITUACAO_CONTRATO_DESCONHECIDA"),
    (("CENTRO", "COM_CONTRATO", "LCT_DESCONHECIDO"), "SITUACAO_LCT_DESCONHECIDA"),
    (("CENTRO", "COM_CONTRATO", "COM_LCT", "OUTRO"), "MOTIVO_CLASSIFICACAO_INVALIDO"),
])
def test_erros_de_classificacao(args, erro):
    r = cf(*args)
    assert r["situacao"] == "ERRO" and r["erro"] == erro
