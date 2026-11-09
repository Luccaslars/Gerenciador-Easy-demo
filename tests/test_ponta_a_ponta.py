"""Roda a automação de verdade (Playwright + portal fictício)."""
import socket
import threading
import time
import urllib.request
from collections import Counter

import pytest

pytest.importorskip("playwright")

from faturamento.cli import gerar_planilha  # noqa: E402
from faturamento.config import Config  # noqa: E402
from faturamento.modelos import Status  # noqa: E402
from faturamento.pipeline import executar  # noqa: E402
from portal_demo.app import criar_app  # noqa: E402

ESPERADO = {
    "AIT-90001": Status.CONCLUIDO, "AIT-90002": Status.CONCLUIDO, "AIT-90003": Status.CONCLUIDO,
    "AIT-90004": Status.CONCLUIDO, "AIT-90005": Status.CONCLUIDO,
    "AIT-90006": Status.PENDENCIA,    # nenhum contrato cobre a data
    "AIT-90007": Status.CONCLUIDO,
    "AIT-90008": Status.JA_FATURADO,
    "AIT-90009": Status.CONCLUIDO,    # tentativa anterior com erro -> pode repetir
    "AIT-90010": Status.PENDENCIA,    # placa sem contratos
    "AIT-90011": Status.CONCLUIDO, "AIT-90012": Status.CONCLUIDO,
    "AIT-99999": Status.PENDENCIA,    # AIT inexistente
}


def subir(instabilidade, chance_popup, seed):
    app = criar_app(instabilidade=instabilidade, chance_popup=chance_popup, seed=seed)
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


def rodar(url, tmp_path, **cfg):
    planilha = gerar_planilha(tmp_path / "fila.xlsx")
    config = Config(url_portal=url, pasta_saida=tmp_path / "saida", espera_base_s=0.05, **cfg)
    return config, executar(planilha, config)


@pytest.mark.e2e
def test_portal_estavel_todos_os_cenarios(tmp_path):
    _, url = subir(instabilidade=0, chance_popup=1.0, seed=1)  # popup em TODAS as telas
    cfg, resumo = rodar(url, tmp_path)
    assert {r.ait: r.status for r in resumo.resultados} == ESPERADO
    for r in resumo.resultados:
        if r.status is Status.CONCLUIDO:
            assert (cfg.pasta_boletos / f"boleto_{r.fatura}_{r.ait}.pdf").read_bytes().startswith(b"%PDF")
            assert (cfg.pasta_emails / f"{r.ait}_{r.fatura}.eml").exists()


@pytest.mark.e2e
def test_portal_instavel_nao_duplica_fatura(tmp_path):
    app, url = subir(instabilidade=0.2, chance_popup=0.5, seed=42)  # ~1 em cada 5 requisições falha
    _, resumo = rodar(url, tmp_path, max_tentativas=4)

    # Itens que não esgotaram as tentativas chegam ao mesmo resultado do portal estável
    for r in resumo.resultados:
        if r.status is not Status.ERRO:
            assert r.status is ESPERADO[r.ait], r.mensagem

    # E, principalmente: nenhuma falha de rede pode gerar cobrança duplicada
    faturas_por_auto = Counter(f["ait"] for f in app.config["DB"]["faturas"])
    assert max(faturas_por_auto.values()) == 1, faturas_por_auto
