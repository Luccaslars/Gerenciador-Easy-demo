"""Gera as imagens usadas no README (python scripts/capturar_telas.py).

O GIF da interface precisa do ffmpeg; sem ele, só as imagens são refeitas. Os GIFs do portal não saem daqui.
"""
import shutil
import subprocess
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
    """Páginas das automações, Visão Geral e widget flutuante (compacto e expandido), com dados fictícios."""
    import os
    import tempfile
    # em máquina sem tela, defina QT_QPA_PLATFORM=offscreen (as fontes ficam piores)
    os.environ.setdefault("QT_SCALE_FACTOR", "1.5")
    from PySide6.QtWidgets import QApplication

    from gerenciador.cli import subir_portal
    from gerenciador.interface.app import criar_janela
    from gerenciador.interface.dialogos import Resposta
    from gerenciador.nucleo.config import Config

    tmp = Path(tempfile.mkdtemp())
    app = QApplication.instance() or QApplication([])
    cfg = Config(pasta_saida=tmp / "saida")
    cfg.url_portal = subir_portal(5098, 0.0, 1)
    j = criar_janela(cfg)
    j.resize(1280, 820)
    j.show()

    quadros = tmp / "quadros"
    quadros.mkdir()

    def quadro(vezes=1):
        """Um quadro do GIF: a janela com o widget por cima, no canto de baixo."""
        from PySide6.QtGui import QPainter
        app.processEvents()
        tela = j.grab()
        if j.flutuante.isVisible():
            mini = j.flutuante.grab()
            pintor = QPainter(tela)
            pintor.drawPixmap(j.width() - j.flutuante.width() - 24, j.height() - j.flutuante.height() - 84, mini)
            pintor.end()
        n = len(list(quadros.iterdir()))
        for k in range(vezes):
            tela.save(str(quadros / f"{n + k:04d}.png"))

    def esperar(cond, limite=180, gravar=False):
        t0 = ultimo = time.time()
        while not cond() and time.time() - t0 < limite:
            app.processEvents(); time.sleep(0.02)
            if gravar and time.time() - ultimo >= 1 / 6:
                ultimo = time.time()
                quadro()

    def pagina(chave):
        p = next(x for x in j.paginas if x.ficha.chave.lower() == chave)
        p.pasta_exemplos = tmp / "dados"
        p.perguntar = lambda *a, **k: Resposta("sim")      # a confirmação do Iniciar, respondida aqui
        p.usar_exemplo()
        return p

    def foto(nome):
        for _ in range(5):                                 # a lista só fica pronta depois de medir a tela
            app.processEvents(); time.sleep(0.02)
        j.grab().save(str(DESTINO / nome))

    desp = pagina("despesa")
    j.ir_para(j.paginas.index(desp) + 1)
    foto("05-pagina-despesa-pronta.png")
    quadro(9)
    desp.iniciar()
    esperar(lambda: desp.feitas >= 4 and desp.agora, gravar=True)   # fila em andamento: widget flutuante
    j.flutuante.move(60, 60)
    j.flutuante.expandir(False); app.processEvents()
    j.flutuante.grab().save(str(DESTINO / "07-widget-compacto.png"))
    j.flutuante.expandir(True); app.processEvents()
    j.flutuante.grab().save(str(DESTINO / "08-widget-expandido.png"))
    j.flutuante.expandir(False)
    esperar(lambda: not desp.rodando, gravar=True)
    quadro(12)
    foto("06-pagina-despesa-resultado.png")
    desp.filtrar("pendencias")
    desp.alternar(2)
    foto("13-pendencias.png")
    quadro(15)
    desp.alternar(2)
    app.processEvents()
    j.flutuante.grab().save(str(DESTINO / "11-widget-fila-concluida.png"))

    cad = pagina("cadastro")
    j.ir_para(j.paginas.index(cad) + 1)
    cad.iniciar()
    esperar(lambda: not cad.rodando)
    foto("09-pagina-cadastro-resultado.png")
    fat = pagina("faturamento")
    j.ir_para(j.paginas.index(fat) + 1)
    fat.iniciar()
    esperar(lambda: not fat.rodando)
    j.flutuante.hide()
    j.ir_para(0)
    foto("10-visao-geral.png")
    quadro(18)
    j.ir_para(j.pilha.count() - 1)                        # Configurações e ajuda (F1)
    foto("12-configuracoes-e-ajuda.png")
    j.flutuante.close()
    j.close()
    if shutil.which("ffmpeg"):
        filtro = ("scale=900:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];"
                  "[b][p]paletteuse=dither=none:diff_mode=rectangle")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", "6", "-i", str(quadros / "%04d.png"),
                        "-vf", filtro, str(DESTINO / "demo-interface.gif")], check=True)


capturar_interface()
print("Capturas da interface salvas em", DESTINO)
