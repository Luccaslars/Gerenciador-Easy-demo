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
    p.goto(URL + "/multas?auto=AUTO-0002"); p.screenshot(path=DESTINO / "01-grade-multas.png")
    p.goto(URL + "/contratos/CT-1002?multa=2"); p.screenshot(path=DESTINO / "02-lcto-contrato.png")
    p.goto(URL + "/faturamento?multa=1")
    p.select_option("#tipo", "PADRAO"); p.fill("#codigo", "C100"); p.select_option("#filial-emissao", "Filial Centro")
    p.select_option("#filial-financeira", "FrotaDemo Locadora"); p.select_option("#banco", "Banco Demo / CC 0001")
    p.set_viewport_size({"width": 1100, "height": 700}); p.screenshot(path=DESTINO / "03-faturamento-padrao.png")
    p.click("#gerar-fatura"); p.click("#gerar-boleto")
    p.set_viewport_size({"width": 900, "height": 300}); p.screenshot(path=DESTINO / "04-previa-boleto.png")
    b.close()
print("Imagens salvas em", DESTINO)
