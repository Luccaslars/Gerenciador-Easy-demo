"""Ponto de entrada da interface: sobe o portal fictício e abre a janela."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from ..automacoes.base import Ficha
from ..nucleo.config import Config


def fichas_disponiveis() -> list[Ficha]:
    """O catálogo completo; se uma automação ainda não existir, mostra as demais."""
    from .. import automacoes
    try:
        return automacoes.catalogo()
    except ImportError as exc:
        logging.getLogger(__name__).warning("Catálogo incompleto (%s); mostrando as automações disponíveis.", exc)
    import importlib
    fichas = []
    for nome in ("cadastro", "despesa", "faturamento"):
        try:
            fichas.append(importlib.import_module(f"gerenciador.automacoes.{nome}.ficha").FICHA)
        except ImportError:
            continue
    return fichas


def criar_janela(cfg: Config, fichas: list[Ficha] | None = None):
    from PySide6.QtWidgets import QApplication

    from .estilo import FOLHA
    from .icones import icone_app
    from .janela import JanelaPrincipal
    instancia = QApplication.instance()
    app = instancia if isinstance(instancia, QApplication) else QApplication(sys.argv[:1])
    app.setStyleSheet(FOLHA)
    app.setWindowIcon(icone_app())
    return JanelaPrincipal(fichas if fichas is not None else fichas_disponiveis(), cfg)


def abrir(pasta_saida: Path, porta: int = 5050) -> int:
    from PySide6.QtWidgets import QApplication

    from ..cli import subir_portal
    instancia = QApplication.instance()
    app = instancia if isinstance(instancia, QApplication) else QApplication(sys.argv[:1])
    cfg = Config(pasta_saida=Path(pasta_saida))
    cfg.url_portal = subir_portal(porta, 0.0, None)
    janela = criar_janela(cfg)
    janela.show()
    return app.exec()
