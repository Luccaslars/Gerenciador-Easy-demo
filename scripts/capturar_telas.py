"""Gera as imagens usadas no README (python scripts/capturar_telas.py)."""
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import sync_playwright  # noqa: E402

from portal_demo.app import criar_app  # noqa: E402

DESTINO = Path(__file__).resolve().parents[1] / "docs" / "img"
DESTINO.mkdir(parents=True, exist_ok=True)
app = criar_app(instabilidade=0, chance_popup=0, seed=1)
threading.Thread(target=lambda: app.run(port=5099, use_reloader=False), daemon=True).start()
for _ in range(50):
    try:
        urllib.request.urlopen("http://127.0.0.1:5099/saude"); break
    except OSError:
        time.sleep(0.1)

URL = "http://127.0.0.1:5099"
with sync_playwright() as pw:
    b = pw.chromium.launch()
    p = b.new_page(viewport={"width": 1100, "height": 560}, device_scale_factor=1.5)
    p.goto(URL + "/login"); p.fill("#usuario", "demo"); p.fill("#senha", "demo123"); p.click("#entrar")
    p.goto(URL + "/multas?auto=AUTO-0016"); p.screenshot(path=DESTINO / "01-grade-multas.png")
    p.goto(URL + "/contratos/CT-1002?multa=2"); p.screenshot(path=DESTINO / "02-lcto-contrato.png")
    p.goto(URL + "/faturamento?multa=1")
    p.select_option("#tipo", "PADRAO"); p.fill("#codigo", "C100"); p.select_option("#filial-emissao", "Filial Centro")
    p.select_option("#filial-financeira", "FrotaDemo Locadora"); p.select_option("#banco", "Banco Demo / CC 0001")
    p.set_viewport_size({"width": 1100, "height": 700}); p.screenshot(path=DESTINO / "03-faturamento-padrao.png")
    p.click("#gerar-fatura"); p.click("#gerar-boleto")
    p.set_viewport_size({"width": 900, "height": 300}); p.screenshot(path=DESTINO / "04-previa-boleto.png")
    b.close()
print("Imagens salvas em", DESTINO)


def capturar_interface() -> None:
    """Janela principal (página de uma automação), Visão Geral e widget flutuante, com dados fictícios."""
    import os
    import tempfile
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from gerenciador.cli import subir_portal
    from gerenciador.interface.app import criar_janela
    from gerenciador.nucleo.config import Config

    tmp = Path(tempfile.mkdtemp())
    app = QApplication.instance() or QApplication([])
    cfg = Config(pasta_saida=tmp / "saida")
    cfg.url_portal = subir_portal(5098, 0.0, 1)
    j = criar_janela(cfg)
    j.resize(1180, 720)
    j.show()

    def esperar(cond, limite=180):
        t0 = time.time()
        while not cond() and time.time() - t0 < limite:
            app.processEvents(); time.sleep(0.02)

    def rodar(chave):
        p = next(x for x in j.paginas if x.ficha.chave.lower() == chave)
        p.pasta_exemplos = tmp / "dados"
        p.usar_exemplo(); p.iniciar()
        return p

    desp = rodar("despesa")                     # fila pausada no meio: widget flutuante com andamento
    esperar(lambda: desp.feitas >= 3)
    desp.pausar(); esperar(lambda: j.flutuante.botao_pausa.text() == "Continuar", 5)
    j.flutuante.move(60, 60); j.flutuante.show(); app.processEvents()
    j.flutuante.grab().save(str(DESTINO / "07-widget-flutuante.png"))
    desp.continuar(); esperar(lambda: desp.trabalhador is None)

    cad = rodar("cadastro")                     # fila completa: página com todos os desfechos
    esperar(lambda: cad.trabalhador is None)
    j.ir_para(j.paginas.index(cad) + 1); app.processEvents()
    j.grab().save(str(DESTINO / "05-interface-cadastro.png"))
    j.ir_para(0); app.processEvents()
    j.grab().save(str(DESTINO / "06-visao-geral.png"))
    j.close()


capturar_interface()
print("Capturas da interface salvas em", DESTINO)
