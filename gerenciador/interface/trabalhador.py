"""Executa o controlador numa QThread e repassa os eventos à interface por sinais."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..automacoes.base import Ficha
from ..controlador import Controle, FilaBloqueada, executar
from ..nucleo.config import Config


class Trabalhador(QThread):
    evento = Signal(object)      # controlador.Evento
    falhou = Signal(str)         # mensagem para o operador (fila bloqueada, erro inesperado)

    def __init__(self, ficha: Ficha, planilha: Path, cfg: Config, parametros: dict[str, str],
                 aba: str | None, selecionadas: set[int] | None, parent=None, repetir: set[int] | None = None,
                 esperadas: dict[int, tuple] | None = None) -> None:
        super().__init__(parent)
        self.ficha, self.planilha, self.cfg = ficha, planilha, cfg
        self.parametros, self.aba, self.selecionadas = parametros, aba, selecionadas
        self.repetir, self.esperadas = repetir, esperadas
        self.controle = Controle()

    def run(self) -> None:
        try:
            executar(self.ficha, self.planilha, self.cfg, parametros=self.parametros, aba=self.aba,
                     selecionadas=self.selecionadas, controle=self.controle, repetir=self.repetir,
                     esperadas=self.esperadas,
                     eventos=lambda e: self.evento.emit(e), console=False)
        except FilaBloqueada as exc:
            self.falhou.emit(str(exc))
        except Exception as exc:  # noqa: BLE001 - nada pode derrubar a janela
            self.falhou.emit(f"Erro inesperado: {exc}")
