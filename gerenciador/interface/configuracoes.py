"""Página "Configurações e ajuda": cartão do aplicativo com a versão, pastas (resultados e histórico), fornecedores da
Despesa (só leitura na demo), atalhos e segurança. Só lê; não altera histórico, planilhas nem fornecedores."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import __version__
from ..automacoes.base import Ficha
from ..nucleo.config import Config
from . import estilo, historico, icones, paleta
from .componentes import Selo, cartao, dois_textos, item_lista, rotulo, teclas
from .util import abrir_pasta

README = Path(__file__).resolve().parents[2] / "README.md"
ATALHOS = (("Pausar ou continuar a fila", ("Ctrl", "Alt", "P")),
           ("Abrir planilha (na tela da automação)", ("Ctrl", "O")),
           ("Buscar na tabela (na tela da automação)", ("Ctrl", "F")), ("Abrir esta página", ("F1",)))
SEGURANCA = (("Planilha original", "Nunca é alterada"), ("Pausar e Parar", "Só entre um registro e outro"),
             ("Pendência", "Bloqueia a próxima fila até conferir"),
             ("Navegador", "Chromium próprio, só no portal fictício local"))


def fornecedores(fichas: list[Ficha]) -> list[tuple[str, str]]:
    """(nome, código) dos fornecedores da Despesa: a lista fixa que o portal fictício conhece."""
    for f in fichas:
        for p in f.parametros:
            if p.chave == "fornecedor":
                return [(t.split(" - ", 1)[1], t.split(" - ", 1)[0]) if " - " in t else (t, "") for t in p.opcoes]
    return []


class PaginaConfiguracoes(QWidget):
    def __init__(self, cfg: Config, fichas: list[Ficha]) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.cfg = cfg
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(30, 24, 30, 20)
        raiz.setSpacing(16)
        raiz.addWidget(rotulo("Configurações e ajuda", "titulo"))
        raiz.addWidget(rotulo("Versão, pastas, atalhos e segurança.", "suave"))

        app = cartao()
        la = QHBoxLayout(app)
        la.setContentsMargins(20, 18, 20, 18)
        la.setSpacing(18)
        ic = QLabel()
        ic.setPixmap(icones.pixmap("app", "", 72))
        la.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
        textos = dois_textos(estilo.TITULO_JANELA.replace(" · Demo", ""),
                             "Versão de demonstração: executa Cadastro de Multas, Despesa e Faturamento num portal "
                             "fictício local, a partir de planilhas com dados fictícios.")
        textos.titulo.setStyleSheet("font-size:18px;font-weight:800;")
        la.addWidget(textos, 1)
        direita = QVBoxLayout()
        direita.setSpacing(10)
        self.selo_versao = Selo(f"Versão {__version__}", "informacao", ponto=False)
        direita.addWidget(self.selo_versao, 0, Qt.AlignmentFlag.AlignRight)
        if README.is_file():
            b = QPushButton("Abrir o README")
            b.setIcon(icones.icone("documento", paleta.AZUL_ESCURO, 16))
            b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(README))))
            direita.addWidget(b, 0, Qt.AlignmentFlag.AlignRight)
        direita.addStretch(1)
        la.addLayout(direita)
        raiz.addWidget(app)

        grade = QGridLayout()
        grade.setSpacing(16)
        # pastas
        c_pastas, lp = self._cartao("Pastas")
        abrir = QPushButton("Abrir")
        abrir.setIcon(icones.icone("pasta", paleta.AZUL_ESCURO, 16))
        abrir.clicked.connect(lambda: abrir_pasta(self.cfg.pasta_resultados))
        lp.addWidget(item_lista(dois_textos("Resultados das execuções", "Uma cópia da planilha por execução"),
                                abrir, primeiro=True))
        self.selo_historico = Selo()
        lp.addWidget(item_lista(dois_textos("Histórico", "Local · usado na auditoria e na recuperação"),
                                self.selo_historico))
        grade.addWidget(c_pastas, 0, 0)
        # fornecedores (só leitura: o portal fictício tem uma lista fixa)
        lista = fornecedores(fichas)
        coluna = 1
        if lista:
            c_forn, lf = self._cartao("Fornecedores da Despesa")
            for k, (nome, codigo) in enumerate(lista):
                lf.addWidget(item_lista(dois_textos(nome, f"Código {codigo}" if codigo else ""), primeiro=k == 0))
            lf.addWidget(rotulo("Lista fixa da demonstração: o portal fictício só conhece estes fornecedores.",
                                "terciario", True))
            grade.addWidget(c_forn, 0, 1)
            coluna = 0
        # atalhos e segurança
        c_at, lat = self._cartao("Atalhos")
        for k, (texto, keys) in enumerate(ATALHOS):
            t = rotulo(texto)
            t.setStyleSheet("font-weight:600;")
            lat.addWidget(item_lista(t, teclas(*keys), primeiro=k == 0))
        c_seg, ls = self._cartao("Segurança")
        for k, (texto, valor) in enumerate(SEGURANCA):
            t = rotulo(texto)
            t.setStyleSheet("font-weight:600;")
            lat_valor = rotulo(valor, "suave")
            ls.addWidget(item_lista(t, lat_valor, primeiro=k == 0))
        if coluna == 0:
            grade.addWidget(c_at, 1, 0)
            grade.addWidget(c_seg, 1, 1)
        else:
            grade.addWidget(c_at, 0, 1)
            grade.addWidget(c_seg, 1, 0)
        raiz.addLayout(grade)
        raiz.addStretch(1)
        self.atualizar()

    @staticmethod
    def _cartao(titulo: str):
        c = cartao()
        lay = QVBoxLayout(c)
        lay.setContentsMargins(18, 14, 18, 12)
        lay.setSpacing(0)
        t = rotulo(titulo, "secao")
        t.setContentsMargins(0, 0, 0, 6)
        lay.addWidget(t)
        corpo = QVBoxLayout()
        corpo.setSpacing(0)
        lay.addLayout(corpo)
        lay.addStretch(1)
        return c, corpo

    def atualizar(self) -> None:
        self.selo_historico.definir(*historico.estado(self.cfg))
