"""As três automações de verdade (Playwright + portal fictício local). Nenhum sistema real é acessado."""
from __future__ import annotations

from collections import Counter

import pytest

pytest.importorskip("playwright")

from conftest import subir_portal  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from gerenciador.automacoes import obter  # noqa: E402
from gerenciador.controlador import Controle, FilaBloqueada, executar  # noqa: E402
from gerenciador.nucleo.config import Config  # noqa: E402
from gerenciador.nucleo.diario import Diario  # noqa: E402

pytestmark = pytest.mark.e2e

FATURAMENTO = {
    "AUTO-0001": ("Concluída", "Boleto Gerado e Enviado"),
    "AUTO-0002": ("Concluída", "Boleto Gerado e Enviado"),   # lança o Lcto antes
    "AUTO-0003": ("Concluída", "Boleto Gerado e Enviado"),   # avulso (sem contrato)
    "AUTO-0004": ("Concluída", "Boleto Gerado e Enviado"),   # filial avulsa: cancela o Lcto
    "AUTO-0005": ("Verificar", "Faturamento Manual | cliente sem registro no faturamento; nada faturado"),
    "AUTO-0006": ("Já faturado", "Já Faturado"),
    "AUTO-0007": ("Já faturado", "Avulso Faturado em Lote"),
    "AUTO-0008": ("Erro", "Boleto Titulo"),
    "AUTO-0009": ("Verificar", "Mais de um Resultado"),
    "AUTO-0010": ("Verificar", "Verificar Cadastro"),
    "AUTO-0011": ("Erro", "Verificar Filial | NOVA-FILIAL"),
    "AUTO-0012": ("Concluída", "Boleto Gerado e Enviado"),
    "AUTO-0016": ("Concluída", "Boleto Gerado e Enviado"),   # ignora o cadastro cancelado
    "AUTO-0017": ("Verificar", "Multa Cancelada"),
    "AUTO-0018": ("Verificar", "Conexão Perdida | etapa PESQUISA"),  # refaz o login e a fila segue
    "AUTO-0019": ("Verificar", "Falta Documento da Infração"),
    "AUTO-0020": ("Verificar", "Boleto anterior anexado"),
    "AUTO-0021": ("Verificar", "Cliente do Avulso Não Confirmado"),
    "AUTO-0014": ("Dados insuficientes", "Auto ou Placa ausente ou inválido"),
    "AUTO-0015": ("Fazer manualmente", "Código ou E-mail ausente ou inválido"),
}
CADASTRO = {
    "AUTO-0201": ("Concluída", "Cadastrada"),
    "AUTO-0202": ("Concluída", "Cadastrada | Anexar Notificação"),
    "AUTO-0203": ("Verificar", "Notificação Duplicada | AUTO-0203 (2).pdf, AUTO-0203.pdf"),
    "AUTO-0204": ("Já cadastrada", "Já Cadastrada"),
    "AUTO-0205": ("Erro", "Falta Órgão Autuador"),
    "AUTO-0206": ("Erro", "Verificar Placa"),
    "AUTO-0207": ("Erro", "Enquadramento sem desdobramento"),
    "AUTO-0208": ("Verificar", "Multa Cancelada"),
    "AUTO-0209": ("Concluída", "NIC Cadastrada"),
    "AUTO-0211": ("Verificar", "Cadastrar Originária"),
    "AUTO-0213": ("Verificar", "Originária com NIC"),
    "AUTO-0214": ("Verificar", "AIT cadastrado com outra placa"),
    "AUTO-0215": ("Verificar", "Conferir Originária"),   # originária de outro veículo
    "AUTO-0217": ("Verificar", "Enquadramento sem Descrição ou Valor no sistema"),
    "AUTO-0218": ("Verificar", "Notificação com mais de um AIT no nome"),
}
DESPESA = {   # o número da despesa vem do portal e é conferido contra o banco dele
    "AUTO-0101": "Concluída",
    "AUTO-0102": ("Já lançada Assessoria Exemplo 05/12/2026 R$130,16", "7001"),
    "AUTO-0103": ("Verificar", "Verificar Cadastro"),
    "AUTO-0104": ("Verificar", "Falta Órgão Autuador"),
    "AUTO-0105": "Concluída",       # exigência fiscal: preenche a nota e confirma
    "AUTO-0106": "Concluída",       # número atrasado: reconfere pela pesquisa
    "AUTO-0107": "Concluída",       # ignora o cadastro antigo cancelado
    "AUTO-0109": ("Verificar", "Popup desconhecido"),
    "AUTO-0110": ("Confirmar Lançamento", "Despesa enviada e número não apareceu; conferir no sistema"),
    "AUTO-0108": ("Dados insuficientes", "VALOR PAGO inválido (maior que zero, até 2 casas)"),
}


def cfg(url, tmp_path):
    return Config(url_portal=url, pasta_saida=tmp_path / "saida", espera_base_s=0.1, timeout_envio_ms=1500)


def rodar(nome, url, tmp_path, rodada="1", incerto=False, **kw):
    ficha = obter(nome)
    planilha, params = ficha.gerar_exemplo(tmp_path / f"dados{rodada}", incerto)
    return executar(ficha, planilha, cfg(url, tmp_path), parametros=params, console=False, **kw)


def resultado(caminho, coluna_resultado="Resultado"):
    """{Auto: (Status, Resultado)} lido pelos nomes do cabeçalho da cópia de resultado."""
    ws = load_workbook(caminho).worksheets[0]
    for linha in ws.iter_rows(min_row=1, max_row=3):
        nomes = {str(c.value or "").strip(): c.column - 1 for c in linha}
        if "Status" in nomes:
            cab = linha[0].row
            break
    auto = next(i for n, i in nomes.items() if n in ("Auto", "Série/AIT"))
    return {r[auto]: (r[nomes["Status"]], r[nomes[coluna_resultado]])
            for r in ws.iter_rows(min_row=cab + 1, values_only=True) if r[auto]}


def sem_duplicadas(db) -> bool:
    """Nenhum Auto ativo repetido, fora o AUTO-0009, que o portal já traz duplicado de propósito."""
    vezes = Counter(m["auto"] for m in db["multas"] if not m["cancelada"] and m["auto"] != "AUTO-0009")
    return max(vezes.values()) == 1


def ativas(db):
    return {m["auto"]: m for m in db["multas"] if not m["cancelada"]}


# ---------------------------------------------------------------------- Faturamento
def test_faturamento_todos_os_cenarios_com_comunicado_em_toda_tela(tmp_path):
    app, url = subir_portal(instabilidade=0, chance_popup=1.0, seed=42)
    resumo = rodar("faturamento", url, tmp_path)
    assert not resumo.lote.interrompido
    assert resultado(resumo.planilha) == FATURAMENTO

    db = app.config["DB"]
    m = ativas(db)
    assert m["AUTO-0002"]["lct"] is True and m["AUTO-0004"]["lct"] is False
    assert m["AUTO-0005"]["lct"] is True and not m["AUTO-0005"]["faturado"]  # Faturamento Manual: nada tocado
    tipos = {f["auto"]: (f["tipo"], f["item"]) for f in db["faturas"]}
    assert tipos["AUTO-0004"] == ("AVULSO", "Desconto Especial (-)") and "AUTO-0005" not in tipos
    assert tipos["AUTO-0016"][0] == "PADRAO" and "AUTO-0017" not in tipos
    assert len(db["emails"]) == 6 and len(list(cfg(url, tmp_path).pasta_boletos.glob("*.pdf"))) == 6

    # Segunda rodada: o histórico não bloqueia; a pesquisa barra o que já foi faturado
    segunda = resultado(rodar("faturamento", url, tmp_path, "2").planilha)
    assert segunda["AUTO-0001"] == ("Já faturado", "Já Faturado") and segunda["AUTO-0008"][0] == "Erro"
    assert segunda["AUTO-0018"] == ("Concluída", "Boleto Gerado e Enviado")  # a sessão voltou
    assert max(Counter(f["auto"] for f in db["faturas"]).values()) == 1


def test_estado_incerto_para_a_fila_e_bloqueia_qualquer_automacao_ate_conferencia(tmp_path):
    _, url = subir_portal(instabilidade=0, chance_popup=0, seed=42)
    resumo = rodar("faturamento", url, tmp_path, incerto=True)
    assert resumo.lote.interrompido and resumo.lote.motivo == "ESTADO_INDETERMINADO"
    res = resultado(resumo.planilha)
    assert res["AUTO-0013"][0] == "Verificar" and res["AUTO-0013"][1].startswith("Estado incerto | etapa EMAIL")
    assert res["AUTO-0005"][0] == "Pendente"  # depois da interrupção, nada mais roda

    with pytest.raises(FilaBloqueada, match="AUTO-0013"):
        rodar("despesa", url, tmp_path, "2")   # a pendência do Faturamento bloqueia a Despesa também
    d = Diario(cfg(url, tmp_path).banco)
    assert d.confirmar_recuperacao("AUTO-0013", "conferido") == ["FATURAMENTO|AUTO-0013"]
    d.fechar()
    terceira = rodar("faturamento", url, tmp_path, "3", incerto=True)
    assert not terceira.lote.interrompido
    assert resultado(terceira.planilha)["AUTO-0013"] == ("Já faturado", "Já Faturado")  # roda de novo, sem faturar


# ---------------------------------------------------------------------- Cadastro
def test_cadastro_todos_os_cenarios_inclusive_nic(tmp_path):
    app, url = subir_portal(instabilidade=0, chance_popup=1.0, seed=7)
    resumo = rodar("cadastro", url, tmp_path)
    assert not resumo.lote.interrompido
    assert resultado(resumo.planilha) == CADASTRO

    db = app.config["DB"]
    m = ativas(db)
    nova = m["AUTO-0201"]
    # Órgão "100" escolhe "100 - DETRAN DEMO", nunca "100100 - ..."; data, hora e notificação gravadas
    assert (nova["orgao"], nova["placa"], nova["enquadramento"], nova["data"], nova["hora"], nova["notificacao"]) == \
        ("100 - DETRAN DEMO", "RUA1A11", "74550", "05/11/2026", "14:20", "AUTO-0201.pdf")
    assert m["AUTO-0202"]["notificacao"] is None and m["AUTO-0202"]["orgao"] == "200 - DER DEMO"
    nic, origem = m["AUTO-0209"], m["AUTO-0210"]
    assert nic["nic"] and nic["origem"] == origem["id"] and origem["nic_gerada"]
    assert (nic["placa"], nic["enquadramento"], nic["valor"], nic["notificacao"]) == \
        ("RUA3C33", "50020", 293.47, "NIC AUTO-0209.pdf")
    for auto in ("AUTO-0203", "AUTO-0205", "AUTO-0206", "AUTO-0207", "AUTO-0211", "AUTO-0213", "AUTO-0215",
                 "AUTO-0217", "AUTO-0218"):
        assert auto not in m, auto
    assert len([x for x in db["multas"] if x["auto"] == "AUTO-0208"]) == 1   # a cancelada não é refeita

    segunda = resultado(rodar("cadastro", url, tmp_path, "2").planilha)
    assert segunda["AUTO-0201"] == ("Já cadastrada", "Já Cadastrada")
    assert segunda["AUTO-0209"] == ("Já cadastrada", "Já Cadastrada")
    assert sem_duplicadas(db)


def test_cadastro_recusado_depois_do_incluir_vira_verificar(tmp_path):
    app, url = subir_portal(instabilidade=0, chance_popup=0, seed=1)
    # Outro usuário cadastra o mesmo Auto entre a pesquisa e o Incluir: o sistema recusa
    original = app.view_functions["incluir_multa"]

    def concorrente(*a, **kw):
        from flask import request
        if request.method == "POST" and request.form.get("auto") == "AUTO-0202":
            db = app.config["DB"]
            db["multas"].append({**db["multas"][0], "id": 999, "auto": "AUTO-0202", "cancelada": False})
        return original(*a, **kw)

    app.view_functions["incluir_multa"] = concorrente
    res = resultado(rodar("cadastro", url, tmp_path, limite=2).planilha)
    assert res["AUTO-0201"] == ("Concluída", "Cadastrada")
    assert res["AUTO-0202"][0] == "Verificar"
    assert res["AUTO-0202"][1].startswith("Sistema recusou | Auto já cadastrado.")


# ---------------------------------------------------------------------- Despesa
def test_despesa_todos_os_cenarios(tmp_path):
    app, url = subir_portal(instabilidade=0, chance_popup=1.0, seed=3)
    resumo = rodar("despesa", url, tmp_path)
    assert not resumo.lote.interrompido
    res = resultado(resumo.planilha, "Despesa")
    db = app.config["DB"]
    numeros = {d["auto"]: d["numero"] for d in db["despesas"]}
    for auto, esperado in DESPESA.items():
        if esperado == "Concluída":
            assert res[auto] == ("Concluída", str(numeros[auto])), auto
        else:
            assert res[auto] == esperado, auto
    assert set(numeros) == {"AUTO-0101", "AUTO-0105", "AUTO-0106", "AUTO-0107", "AUTO-0110"}
    m = ativas(db)
    assert len(m["AUTO-0105"]["nota_fiscal"]) == 6 and m["AUTO-0104"]["despesa"] is None
    assert m["AUTO-0102"]["despesa"] == 7001
    lancada = next(d for d in db["despesas"] if d["auto"] == "AUTO-0101")
    assert (lancada["fornecedor"], lancada["vencimento"], lancada["liquido"]) == \
        ("F001 - Despachante Demo", "20/12/2026", "195,23")

    segunda = resultado(rodar("despesa", url, tmp_path, "2").planilha, "Despesa")
    assert segunda["AUTO-0101"] == ("Já lançada Despachante Demo 20/12/2026 R$195,23", str(numeros["AUTO-0101"]))
    assert len(db["despesas"]) == 5   # nada lançado duas vezes, nem a AUTO-0110, que não mostrou o número


def test_parar_antes_da_primeira_linha_nao_toca_o_sistema(tmp_path):
    app, url = subir_portal(instabilidade=0, chance_popup=0, seed=1)
    controle = Controle()
    controle.parar()
    eventos = []
    resumo = rodar("despesa", url, tmp_path, controle=controle, eventos=eventos.append)
    assert resumo.lote.motivo == "PARADA_SOLICITADA" and app.config["DB"]["despesas"] == []
    assert [e.tipo for e in eventos] == ["inicio", "fim"]
    assert Diario(cfg(url, tmp_path).banco).pendencias() == []


# ---------------------------------------------------------------------- instabilidade
@pytest.mark.parametrize("nome,esperado", [("faturamento", FATURAMENTO), ("cadastro", CADASTRO)])
def test_paginas_instaveis_nao_duplicam_nada(tmp_path, nome, esperado):
    app, url = subir_portal(instabilidade=0.15, chance_popup=0.5, seed=42)
    res = resultado(rodar(nome, url, tmp_path).planilha)
    for auto, (status, texto) in res.items():
        # o que terminou sem falha de página terminou igual ao portal estável
        if status not in ("Pendente", "Erro") and not str(texto).startswith("Estado incerto"):
            assert status == esperado[auto][0], auto
    db = app.config["DB"]
    assert max(Counter(f["auto"] for f in db["faturas"]).values(), default=1) == 1
    assert max(Counter(e["auto"] for e in db["emails"]).values(), default=1) == 1
    assert sem_duplicadas(db)
