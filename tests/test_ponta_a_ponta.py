"""Roda a automação de verdade (Playwright + portal fictício)."""
import socket
import threading
import time
import urllib.request
from collections import Counter

import pytest

pytest.importorskip("playwright")

from openpyxl import load_workbook  # noqa: E402

from faturamento.cli import gerar_planilha  # noqa: E402
from faturamento.config import Config  # noqa: E402
from faturamento.controlador import FilaBloqueada, executar  # noqa: E402
from faturamento.diario import Diario  # noqa: E402
from portal_demo.app import criar_app  # noqa: E402

ESPERADO = {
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
    "AUTO-0014": ("Dados insuficientes", "Auto ou Placa ausente ou inválido"),
    "AUTO-0015": ("Fazer manualmente", "Código ou E-mail ausente ou inválido"),
}


def subir(**kw):
    app = criar_app(**kw)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    threading.Thread(target=lambda: app.run(port=porta, use_reloader=False), daemon=True).start()
    for _ in range(50):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{porta}/saude")
            break
        except OSError:
            time.sleep(0.1)
    return app, f"http://127.0.0.1:{porta}"


def resultado(caminho):
    ws = load_workbook(caminho).active
    return {r[0]: (r[4], r[5]) for r in ws.iter_rows(min_row=2, values_only=True)}


def cfg(url, tmp_path):
    return Config(url_portal=url, pasta_saida=tmp_path / "saida", espera_base_s=0.1, timeout_envio_ms=1500)


@pytest.mark.e2e
def test_todos_os_cenarios_com_popup_em_toda_tela(tmp_path):
    app, url = subir(instabilidade=0, chance_popup=1.0, seed=42)
    c = cfg(url, tmp_path)
    resumo = executar(gerar_planilha(tmp_path / "fila.xlsx"), c)
    assert not resumo.lote.interrompido
    assert resultado(resumo.planilha) == ESPERADO

    db = app.config["DB"]
    m = {x["auto"]: x for x in db["multas"]}
    m = {x["auto"]: x for x in db["multas"] if not x["cancelada"]}
    assert m["AUTO-0002"]["lct"] is True and m["AUTO-0004"]["lct"] is False
    assert m["AUTO-0005"]["lct"] is True and not m["AUTO-0005"]["faturado"]  # Faturamento Manual: nada tocado
    tipos = {f["auto"]: (f["tipo"], f["item"]) for f in db["faturas"]}
    assert tipos["AUTO-0004"] == ("AVULSO", "Desconto Especial (-)") and "AUTO-0005" not in tipos
    assert tipos["AUTO-0016"][0] == "PADRAO" and "AUTO-0017" not in tipos
    assert len(db["emails"]) == 6 and len(list(c.pasta_boletos.glob("*.pdf"))) == 6

    # Segunda rodada com a mesma planilha: o histórico não bloqueia; a pesquisa barra o que já foi faturado
    segunda = resultado(executar(gerar_planilha(tmp_path / "fila2.xlsx"), c).planilha)
    assert segunda["AUTO-0001"] == ("Já faturado", "Já Faturado") and segunda["AUTO-0008"][0] == "Erro"
    assert segunda["AUTO-0018"] == ("Concluída", "Boleto Gerado e Enviado")  # a sessão voltou
    assert max(Counter(f["auto"] for f in db["faturas"]).values()) == 1


@pytest.mark.e2e
def test_estado_incerto_para_a_fila_e_bloqueia_ate_conferencia(tmp_path):
    _, url = subir(instabilidade=0, chance_popup=0, seed=42)
    c = cfg(url, tmp_path)
    resumo = executar(gerar_planilha(tmp_path / "fila.xlsx", incerto=True), c)
    assert resumo.lote.interrompido and resumo.lote.motivo == "ESTADO_INDETERMINADO"
    res = resultado(resumo.planilha)
    assert res["AUTO-0013"][0] == "Verificar" and res["AUTO-0013"][1].startswith("Estado incerto | etapa EMAIL")
    assert res["AUTO-0005"][0] == "Pendente"  # depois da interrupção, nada mais roda

    with pytest.raises(FilaBloqueada):
        executar(gerar_planilha(tmp_path / "fila2.xlsx", incerto=True), c)
    d = Diario(c.banco)
    assert d.confirmar_recuperacao("AUTO-0013", "conferido")
    d.fechar()
    terceira = executar(gerar_planilha(tmp_path / "fila3.xlsx", incerto=True), c)
    assert not terceira.lote.interrompido
    assert resultado(terceira.planilha)["AUTO-0013"] == ("Já faturado", "Já Faturado")  # roda de novo, sem faturar


@pytest.mark.e2e
def test_paginas_instaveis_nao_duplicam_nada(tmp_path):
    app, url = subir(instabilidade=0.15, chance_popup=0.5, seed=42)
    resumo = executar(gerar_planilha(tmp_path / "fila.xlsx"), cfg(url, tmp_path))
    res = resultado(resumo.planilha)
    for auto, (status, texto) in res.items():
        # o que terminou sem falha de página terminou igual ao portal estável
        if status not in ("Pendente", "Erro") and not str(texto).startswith("Estado incerto"):
            assert status == ESPERADO[auto][0], auto
    db = app.config["DB"]
    assert max(Counter(f["auto"] for f in db["faturas"]).values()) == 1
    assert max(Counter(e["auto"] for e in db["emails"]).values(), default=1) == 1
