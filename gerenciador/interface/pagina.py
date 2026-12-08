"""Página de uma automação: planilha, aba, parâmetros da ficha, tabela de linhas e controles da fila."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..automacoes.base import Ficha
from ..controlador import Evento
from ..nucleo.config import Config
from ..nucleo.planilha import PENDENTE, ler_planilha
from . import estilo
from .trabalhador import Trabalhador
from .util import abrir_pasta


def _cores(status: str) -> tuple[str, str] | None:
    return estilo.STATUS_CORES.get(status)


class PaginaAutomacao(QWidget):
    iniciou = Signal(object)     # esta página
    terminou = Signal(object)
    evento = Signal(object, object)  # (página, Evento): o widget flutuante escuta

    def __init__(self, ficha: Ficha, cfg: Config, pasta_exemplos: Path) -> None:
        super().__init__()
        self.ficha, self.cfg, self.pasta_exemplos = ficha, cfg, pasta_exemplos
        self.trabalhador: Trabalhador | None = None
        self.linhas_tabela: dict[int, int] = {}
        self.contagem: dict[str, int] = {}
        self.total = self.feitas = 0
        self.saida: str = ""
        self._widgets_param: dict[str, QWidget] = {}
        self._montar()

    # ---------------------------------------------------------------- montagem
    def _montar(self) -> None:
        f = self.ficha
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(28, 24, 28, 20)
        raiz.setSpacing(12)
        t = QLabel(f.nome)
        t.setObjectName("titulo")
        d = QLabel(f.descricao)
        d.setObjectName("suave")
        d.setWordWrap(True)
        raiz.addWidget(t)
        raiz.addWidget(d)

        cartao = QFrame()
        cartao.setObjectName("cartao")
        form = QFormLayout(cartao)
        form.setContentsMargins(16, 14, 16, 14)
        self.caminho = QLineEdit()
        self.caminho.setPlaceholderText("Escolha a planilha (.xlsx) ou use a de exemplo")
        self.caminho.editingFinished.connect(self.carregar)
        b_proc, b_ex = QPushButton("Procurar…"), QPushButton("Gerar planilha de exemplo")
        b_proc.clicked.connect(self._procurar)
        b_ex.clicked.connect(self.usar_exemplo)
        linha = QHBoxLayout()
        linha.addWidget(self.caminho, 1)
        linha.addWidget(b_proc)
        linha.addWidget(b_ex)
        form.addRow("Planilha", linha)
        self.aba = QComboBox()
        self.aba.currentIndexChanged.connect(lambda _: self.carregar(trocou_aba=True))
        form.addRow("Aba", self.aba)
        for p in f.parametros:
            if p.tipo == "lista":
                w: QWidget = QComboBox()
                w.addItems(list(p.opcoes))
                caixa = w
            else:
                w = QWidget()
                lh = QHBoxLayout(w)
                lh.setContentsMargins(0, 0, 0, 0)
                campo = QLineEdit()
                bt = QPushButton("Escolher pasta…")
                bt.clicked.connect(lambda _=False, c=campo: self._escolher_pasta(c))
                lh.addWidget(campo, 1)
                lh.addWidget(bt)
                w.campo = campo  # type: ignore[attr-defined]
                caixa = w
            if p.ajuda:
                w.setToolTip(p.ajuda)
            self._widgets_param[p.chave] = caixa
            form.addRow(p.rotulo, w)
        raiz.addWidget(cartao)

        self.aviso = QLabel("")
        self.aviso.setObjectName("suave")
        self.aviso.setWordWrap(True)
        raiz.addWidget(self.aviso)

        cols = ["", *[r for _, r in f.colunas_tabela], "Status", "Resultado"]
        self.tabela = QTableWidget(0, len(cols))
        self.tabela.setHorizontalHeaderLabels(cols)
        self.tabela.verticalHeader().setVisible(False)
        self.tabela.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabela.setAlternatingRowColors(False)
        h = self.tabela.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(len(cols) - 1, QHeaderView.ResizeMode.Stretch)
        raiz.addWidget(self.tabela, 1)

        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.estado = QLabel("Nenhuma execução.")
        self.estado.setObjectName("suave")
        raiz.addWidget(self.barra)
        raiz.addWidget(self.estado)

        botoes = QHBoxLayout()
        self.b_iniciar = QPushButton(f.verbo)
        self.b_iniciar.setObjectName("primario")
        self.b_pausar = QPushButton("Pausar")
        self.b_parar = QPushButton("Parar")
        self.b_parar.setObjectName("perigo")
        self.b_abrir = QPushButton("Abrir resultados")
        self.b_iniciar.clicked.connect(self.iniciar)
        self.b_pausar.clicked.connect(self._alternar_pausa)
        self.b_parar.clicked.connect(self.parar)
        self.b_abrir.clicked.connect(lambda: abrir_pasta(Path(self.saida).parent if self.saida
                                                         else self.cfg.pasta_resultados))
        botoes.addWidget(self.b_iniciar)
        botoes.addWidget(self.b_pausar)
        botoes.addWidget(self.b_parar)
        botoes.addStretch(1)
        botoes.addWidget(self.b_abrir)
        raiz.addLayout(botoes)
        self._modo_ocioso(True)

    def _modo_ocioso(self, ocioso: bool) -> None:
        self.b_iniciar.setEnabled(ocioso and bool(self.linhas_tabela))
        self.b_pausar.setEnabled(not ocioso)
        self.b_parar.setEnabled(not ocioso)
        self.caminho.setEnabled(ocioso)
        self.aba.setEnabled(ocioso)

    def bloquear(self, bloqueado: bool) -> None:
        """Outra automação está rodando: esta página só consulta."""
        self.b_iniciar.setEnabled(not bloqueado and bool(self.linhas_tabela) and self.trabalhador is None)

    # ---------------------------------------------------------------- planilha
    def _procurar(self) -> None:
        arq, _ = QFileDialog.getOpenFileName(self, "Planilha", str(Path.cwd()), "Planilhas (*.xlsx)")
        if arq:
            self.caminho.setText(arq)
            self.carregar()

    def _escolher_pasta(self, campo: QLineEdit) -> None:
        pasta = QFileDialog.getExistingDirectory(self, "Pasta", campo.text() or str(Path.cwd()))
        if pasta:
            campo.setText(pasta)

    def usar_exemplo(self, *_) -> None:
        planilha, params = self.ficha.gerar_exemplo(self.pasta_exemplos, False)
        self.caminho.setText(str(planilha))
        for chave, valor in params.items():
            w = self._widgets_param.get(chave)
            if isinstance(w, QComboBox):
                w.setCurrentText(valor)
            elif w is not None:
                w.campo.setText(valor)  # type: ignore[attr-defined]
        self.carregar()

    def carregar(self, trocou_aba: bool = False) -> None:
        caminho = Path(self.caminho.text().strip())
        if not caminho.is_file():
            if self.caminho.text().strip():
                self._aviso(f"Arquivo não encontrado: {caminho}")
            return
        try:
            leitura = ler_planilha(caminho, self.ficha.perfil, self.aba.currentText() if trocou_aba else None)
        except Exception as exc:  # noqa: BLE001 - a mensagem da planilha inválida vai para a tela
            self._aviso(f"Planilha não pôde ser lida: {exc}")
            self._limpar_tabela()
            return
        self._aviso("")
        if not trocou_aba:
            self.aba.blockSignals(True)
            self.aba.clear()
            self.aba.addItems(leitura.abas)
            self.aba.setCurrentText(leitura.aba)
            self.aba.blockSignals(False)
        self._preencher(leitura)

    def _aviso(self, texto: str) -> None:
        self.aviso.setText(texto)
        self.aviso.setStyleSheet("color:#b42318;" if texto else "")

    def _limpar_tabela(self) -> None:
        self.tabela.setRowCount(0)
        self.linhas_tabela.clear()
        self._modo_ocioso(True)

    def _preencher(self, leitura) -> None:
        self._limpar_tabela()
        self.tabela.setRowCount(len(leitura.linhas))
        for i, ln in enumerate(leitura.linhas):
            self.linhas_tabela[ln.linha] = i
            caixa = QTableWidgetItem()
            apta = ln.apta
            caixa.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled if apta
                           else Qt.ItemFlag.NoItemFlags)
            caixa.setCheckState(Qt.CheckState.Checked if apta else Qt.CheckState.Unchecked)
            caixa.setData(Qt.ItemDataRole.UserRole, ln.linha)
            self.tabela.setItem(i, 0, caixa)
            for j, (chave, _) in enumerate(self.ficha.colunas_tabela, start=1):
                v = ln.dados.get(chave)
                if hasattr(v, "strftime"):
                    v = v.strftime("%d/%m/%Y")
                self.tabela.setItem(i, j, QTableWidgetItem("" if v is None else str(v)))
            n = len(self.ficha.colunas_tabela)
            status = PENDENTE if apta else (ln.anterior or ln.status)
            self.tabela.setItem(i, n + 1, QTableWidgetItem(status))
            self.tabela.setItem(i, n + 2, QTableWidgetItem(ln.motivo))
            self._pintar(i, status)
        self._modo_ocioso(self.trabalhador is None)
        aptas = sum(1 for ln in leitura.linhas if ln.apta)
        self.estado.setText(f"{len(leitura.linhas)} linhas lidas · {aptas} aptas para processar.")

    def _pintar(self, i: int, status: str) -> None:
        cores = _cores(status) or (estilo.COR_JA_FEITO if status == self.ficha.ja_feito else None)
        if not cores:
            return
        for j in range(1, self.tabela.columnCount()):
            it = self.tabela.item(i, j)
            if it:
                it.setBackground(QBrush(QColor(cores[0])))
                it.setForeground(QBrush(QColor(cores[1])))

    # ---------------------------------------------------------------- execução
    def parametros(self) -> dict[str, str]:
        saida = {}
        for chave, w in self._widgets_param.items():
            saida[chave] = w.currentText() if isinstance(w, QComboBox) else w.campo.text().strip()  # type: ignore
        return saida

    def selecionadas(self) -> set[int]:
        return {self.tabela.item(i, 0).data(Qt.ItemDataRole.UserRole) for i in range(self.tabela.rowCount())
                if self.tabela.item(i, 0).checkState() == Qt.CheckState.Checked}

    def iniciar(self, *_) -> None:
        if self.trabalhador is not None:
            return
        erros = self.ficha.validar_parametros(self.parametros())
        if erros:
            QMessageBox.warning(self, "Parâmetros", "\n".join(erros))
            return
        sel = self.selecionadas()
        if not sel:
            QMessageBox.information(self, "Sem linhas", "Marque ao menos uma linha apta.")
            return
        self.contagem.clear()
        self.feitas = 0
        self._modo_ocioso(False)
        t = Trabalhador(self.ficha, Path(self.caminho.text()), self.cfg, self.parametros(),
                        self.aba.currentText() or None, sel, self)
        t.evento.connect(self._ao_evento)
        t.falhou.connect(self._ao_falhar)
        t.finished.connect(self._ao_terminar)
        self.trabalhador = t
        self.iniciou.emit(self)
        t.start()

    def _alternar_pausa(self) -> None:
        if self.trabalhador:
            c = self.trabalhador.controle
            c.continuar() if c.pausado else c.pausar()
            self.b_pausar.setText("Continuar" if c.pausado else "Pausar")
            self.evento.emit(self, Evento("pausa_pedida" if c.pausado else "retomada_pedida"))

    def pausar(self) -> None:
        if self.trabalhador and not self.trabalhador.controle.pausado:
            self._alternar_pausa()

    def continuar(self) -> None:
        if self.trabalhador and self.trabalhador.controle.pausado:
            self._alternar_pausa()

    def parar(self) -> None:
        if self.trabalhador:
            self.trabalhador.controle.parar()
            self.estado.setText("Parando após o registro atual…")

    def _ao_falhar(self, msg: str) -> None:
        self._aviso(msg)
        self.estado.setText("Execução não iniciada." if not self.total else "Execução encerrada com erro.")
        QMessageBox.warning(self, self.ficha.nome, msg)

    def _ao_terminar(self) -> None:
        self.trabalhador = None
        self.b_pausar.setText("Pausar")
        self._modo_ocioso(True)
        self.terminou.emit(self)

    def _ao_evento(self, e: Evento) -> None:
        d = e.dados
        n = len(self.ficha.colunas_tabela)
        if e.tipo == "inicio":
            self.total, self.saida = d["total"], d["saida"]
            self.barra.setMaximum(max(self.total, 1))
            self.barra.setValue(0)
            self.estado.setText(f"{self.total} linhas na fila.")
        elif e.tipo == "linha_inicio":
            i = self.linhas_tabela.get(d["linha"])
            if i is not None:
                self.tabela.item(i, n + 1).setText("Processando…")
                self.tabela.scrollToItem(self.tabela.item(i, 0))
            self.estado.setText(f"{d['indice']} de {self.total} · {d['auto']}")
        elif e.tipo == "etapa":
            self.estado.setText(f"{self.estado.text().split(' · ')[0]} · {d['auto']} · {d['etapa']}")
        elif e.tipo == "linha_fim":
            i = self.linhas_tabela.get(d["linha"])
            if i is not None:
                self.tabela.item(i, n + 1).setText(d["status"])
                self.tabela.item(i, n + 2).setText(d["resultado"] or "")
                self._pintar(i, d["status"])
            self.feitas += 1
            self.contagem[d["status"]] = self.contagem.get(d["status"], 0) + 1
            self.barra.setValue(self.feitas)
        elif e.tipo == "pausado":
            self.estado.setText("Em pausa. Clique em Continuar para seguir.")
        elif e.tipo == "fim":
            r = d["resumo"]
            partes = " · ".join(f"{v} {k}" for k, v in sorted(r.contagem.items(), key=lambda kv: -kv[1]))
            interrompida = r.lote and r.lote.interrompido
            self.estado.setText(("Fila interrompida" if interrompida else "Fila concluída")
                                + f" em {r.duracao_s:.0f}s · {partes}")
            self.saida = r.planilha
        self.evento.emit(self, e)
