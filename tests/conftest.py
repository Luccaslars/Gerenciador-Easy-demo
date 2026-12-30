"""Peças comuns dos testes: executor e destino falsos (sem navegador) e o portal fictício numa porta livre."""
from __future__ import annotations

import socket
import threading
import time
import urllib.request

import pytest

from gerenciador.nucleo.fluxo import ConfirmacaoResultado

OK = {"situacao": "PROCESSAR"}
PRONTO = {"PREPARACAO": {"situacao": "PRONTO", "avisos_verificados": True},
          "RECUPERAR_AMBIENTE": {"situacao": "PRONTO", "multas_ok": True}}


class DestinoFalso:
    """Guarda (auto, situação, resultado) de cada linha gravada."""

    def __init__(self, confirma: bool = True, confere: bool = True):
        self.gravados, self.confirma, self.confere = [], confirma, confere
        self.detalhes, self.complementos = [], []

    def conferir(self, item):
        return self.confere

    def registrar(self, item, resultado, situacao, etapas, detalhe="", complemento=""):
        self.detalhes.append(detalhe)
        self.complementos.append(complemento)
        self.gravados.append((item.auto, situacao, resultado))
        return ConfirmacaoResultado(item.linha, self.confirma)


class ExecutorFalso:
    """Responde cada etapa com `padrao(etapa, parametros)`; `respostas` sobrescreve etapas específicas.

    Uma resposta pode ser um dicionário, uma exceção (levantada) ou uma função dos parâmetros.
    """

    def __init__(self, **respostas):
        self.chamadas, self.parametros, self.respostas = [], [], respostas

    def padrao(self, etapa: str, p: dict) -> dict:
        return PRONTO.get(etapa, OK)

    def executar(self, etapa, p):
        self.chamadas.append(etapa)
        self.parametros.append((etapa, dict(p)))
        if etapa in self.respostas:
            r = self.respostas[etapa]
            if isinstance(r, Exception):
                raise r
            return r(p) if callable(r) else r
        return self.padrao(etapa, p)

    def params(self, etapa: str) -> dict:
        return next(p for e, p in self.parametros if e == etapa)


def subir_portal(**kw):
    """Sobe o portal fictício numa thread, numa porta livre. Devolve (app, url)."""
    from portal_demo.app import criar_app

    app = criar_app(**kw)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    threading.Thread(target=lambda: app.run(port=porta, use_reloader=False), daemon=True).start()
    url = f"http://127.0.0.1:{porta}"
    for _ in range(50):
        try:
            urllib.request.urlopen(url + "/saude")
            break
        except OSError:
            time.sleep(0.1)
    return app, url


@pytest.fixture
def portal():
    return subir_portal
