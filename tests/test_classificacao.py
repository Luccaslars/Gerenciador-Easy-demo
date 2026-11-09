from datetime import date

import pytest

from faturamento.classificacao import classificar
from faturamento.erros import Pendencia
from faturamento.modelos import Auto, Contrato, TipoFaturamento


def contrato(numero, inicio, fim, modalidade="CORPORATIVO"):
    return Contrato(numero, "Cliente", "00.000.000/0001-00", "x@y.example", date.fromisoformat(inicio),
                    date.fromisoformat(fim), modalidade)


def auto(dia, *contratos):
    return Auto("AIT-1", "AAA0A00", date.fromisoformat(dia), 100.0, "ORG", "Infração", "PENDENTE", tuple(contratos))


def test_contrato_corporativo_vigente_gera_padrao():
    c = classificar(auto("2026-05-10", contrato("CT-1", "2026-01-01", "2026-12-31")))
    assert c.tipo is TipoFaturamento.PADRAO and c.contrato.numero == "CT-1"


def test_locacao_avulsa_gera_avulso():
    c = classificar(auto("2026-06-15", contrato("LA-1", "2026-06-10", "2026-06-20", "AVULSO")))
    assert c.tipo is TipoFaturamento.AVULSO


def test_escolhe_o_contrato_do_periodo_certo():
    a = auto("2026-10-18", contrato("CT-ANTIGO", "2026-03-01", "2026-09-30"), contrato("CT-NOVO", "2026-10-01", "2027-03-31"))
    assert classificar(a).contrato.numero == "CT-NOVO"


def test_ultimo_dia_do_contrato_ainda_conta():
    assert classificar(auto("2026-09-30", contrato("CT-1", "2026-03-01", "2026-09-30"))).contrato.numero == "CT-1"


def test_sem_contratos_vira_pendencia():
    with pytest.raises(Pendencia, match="sem contratos"):
        classificar(auto("2026-05-10"))


def test_data_fora_de_qualquer_contrato_vira_pendencia():
    with pytest.raises(Pendencia, match="cobre a data"):
        classificar(auto("2026-09-01", contrato("CT-1", "2026-02-15", "2026-08-15")))


def test_dois_contratos_sobrepostos_vira_pendencia():
    with pytest.raises(Pendencia, match="Mais de um"):
        classificar(auto("2026-05-10", contrato("CT-1", "2026-01-01", "2026-12-31"), contrato("CT-2", "2026-05-01", "2026-05-31")))
