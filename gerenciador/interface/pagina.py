"""Página de uma automação: planilha, aba, parâmetros da ficha, indicadores, tabela de linhas e controles da fila."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QStyledItemDelegate,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..automacoes.base import Ficha
from ..controlador import Evento
from ..nucleo.config import Config
from ..nucleo.planilha import PENDENTE, ler_planilha
from . import estilo
from .trabalhador import Trabalhador
from .util import abrir_pasta

#: o que a tabela mostra para uma linha apta que ainda não rodou ("Pronta para cadastrar")
VERBO_PRONTA = {"CADASTRO": "cadastrar", "DESPESA": "lançar", "FATURAMENTO": "faturar"}
FILTROS = {"Todas": None, "Prontas": "Pronta", "Concluídas": "Concluída", "Erros": "Erro", "Verificar": "Verificar"}


def cartao() -> QFrame:
    q = QFrame()
    q.setObjectName("cartao")
    return q


class Indicador(QFrame):
    """Cartão com um rótulo e um número grande (Total, Concluídas, Erros, Restantes)."""

    def __init__(self, rotulo: str, cor: str) -> None:
        super().__init__()
        self.setObjectName("cartao")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 12)
        lay.setSpacing(0)
        r = QLabel(rotulo)
        r.setObjectName("rotulo-tile")
        self.numero = QLabel("0")
        self.numero.setObjectName("numero")
        self.numero.setStyleSheet(f"color:{cor};")
        lay.addWidget(r)
        lay.addWidget(self.numero)

    def definir(self, valor: int | str) -> None:
        self.numero.setText(str(valor))


class PilulaDelegate(QStyledItemDelegate):
    """Desenha o Status como uma pílula colorida (o texto continua sendo o do item)."""

    def __init__(self, ficha: Ficha, pai=None) -> None:
        super().__init__(pai)
        self.ja_feito = ficha.ja_feito

    def _cores(self, texto: str):
        if texto.startswith("Pronta"):
            return estilo.STATUS_CORES["Pronta"]
        if texto == self.ja_feito:
            return estilo.COR_JA_FEITO
        return estilo.STATUS_CORES.get(texto)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        largura = QFontMetrics(option.font).horizontalAdvance(index.data() or "") + 40
        return QSize(largura, 40)

    def paint(self, painter, option, index) -> None:  # noqa: N802
        texto = index.data() or ""
        cores = self._cores(texto)
        if not cores or not texto:
            return super().paint(painter, option, index)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fonte = option.font
        fonte.setWeight(fonte.Weight.DemiBold)
        painter.setFont(fonte)
        largura = QFontMetrics(fonte).horizontalAdvance(texto) + 28
        r = QRect(option.rect.left() + 4, option.rect.center().y() - 13, min(largura, option.rect.width() - 8), 26)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(cores[0]))
        painter.drawRoundedRect(r, 13, 13)
        painter.setPen(QColor(cores[1]))
        painter.drawText(r, Qt.AlignmentFlag.AlignCenter, texto)
        painter.restore()


class PastaParametro(QWidget):
    """Valor de um parâmetro do tipo pasta: o texto fica em `campo` (oculto) e aparece no cartão."""

    def __init__(self) -> None:
        super().__init__()
        self.campo = QLineEdit()
        self.campo.setVisible(False)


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
        self._manuais = 0
        self._widgets_param: dict[str, QWidget] = {}
        self.setAcceptDrops(True)
        self._montar()

    # ---------------------------------------------------------------- montagem
    def _cartao_param(self, icone: str, titulo: str, sub: str, acao: QWidget) -> tuple[QFrame, QLabel, QLabel]:
        c = cartao()
        lay = QHBoxLayout(c)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(14)
        ic = QLabel(icone)
        ic.setObjectName("icone")
        ic.setFixedSize(46, 46)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        t, s = QLabel(titulo), QLabel(sub)
        t.setObjectName("cartao-titulo")
        s.setObjectName("suave")
        textos.addWidget(t)
        textos.addWidget(s)
        lay.addWidget(ic)
        lay.addLayout(textos, 1)
        lay.addWidget(acao)
        return c, t, s

    def _montar(self) -> None:
        f = self.ficha
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(32, 28, 32, 20)
        raiz.setSpacing(12)
        t = QLabel(f.nome)
        t.setObjectName("titulo")
        d = QLabel("Selecione a planilha, acompanhe as etapas e consulte os resultados.")
        d.setObjectName("suave")
        raiz.addWidget(t)
        raiz.addWidget(d)

        # planilha (+ parâmetros da ficha)
        self.caminho = QLineEdit()
        self.caminho.setVisible(False)
        self.caminho.textChanged.connect(self._mostrar_arquivo)
        botoes_planilha = QWidget()
        bl = QHBoxLayout(botoes_planilha)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        b_ex, b_proc = QPushButton("Usar exemplo"), QPushButton("Selecionar planilha")
        b_ex.clicked.connect(self.usar_exemplo)
        b_proc.clicked.connect(self._procurar)
        bl.addWidget(b_ex)
        bl.addWidget(b_proc)
        c_planilha, _, self.sub_planilha = self._cartao_param(
            "XLS", "Planilha", "Arraste uma planilha .xlsx ou selecione", botoes_planilha)
        linha1 = QHBoxLayout()
        linha1.setSpacing(16)
        linha1.addWidget(c_planilha, 1)
        for p in f.parametros:
            if p.tipo == "lista":
                w: QWidget = QComboBox()
                w.addItems(list(p.opcoes))
                w.setMinimumWidth(240)
                c, _, _ = self._cartao_param("≡", p.rotulo + " *", f"Escolha {p.rotulo.lower()}", w)
            else:
                w = PastaParametro()
                b = QPushButton("Selecionar pasta")
                c, _, sub = self._cartao_param("▭", p.rotulo + " *", p.ajuda or f"Escolha {p.rotulo.lower()}", b)
                b.clicked.connect(lambda _=False, campo=w.campo: self._escolher_pasta(campo))
                w.campo.textChanged.connect(lambda txt, s=sub, ajuda=p.ajuda: s.setText(self._abreviar(txt) or ajuda))
            if p.ajuda:
                w.setToolTip(p.ajuda)
            self._widgets_param[p.chave] = w
            linha1.addWidget(c, 1)
        raiz.addLayout(linha1)

        c_aba = cartao()
        la = QHBoxLayout(c_aba)
        la.setContentsMargins(16, 10, 16, 10)
        la.setSpacing(12)
        ia = QLabel("ABA")
        ia.setObjectName("icone-aba")
        ia.setFixedSize(46, 34)
        ia.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ta = QLabel("Aba da planilha")
        ta.setObjectName("cartao-titulo")
        self.aba = QComboBox()
        self.aba.currentIndexChanged.connect(lambda _: self.carregar(trocou_aba=True))
        la.addWidget(ia)
        la.addWidget(ta)
        la.addWidget(self.aba, 1)
        raiz.addWidget(c_aba)

        # indicadores e progresso
        tiles = QHBoxLayout()
        tiles.setSpacing(16)
        self.t_total = Indicador("Total", estilo.TEXTO)
        self.t_concluidas = Indicador("Concluídas", estilo.COR_VERDE)
        self.t_erros = Indicador("Erros", estilo.COR_VERMELHO)
        self.t_restantes = Indicador("Restantes", estilo.COR_AZUL)
        for w in (self.t_total, self.t_concluidas, self.t_erros, self.t_restantes):
            tiles.addWidget(w)
        raiz.addLayout(tiles)
        prog = QHBoxLayout()
        prog.setSpacing(12)
        prog.addWidget(QLabel("Progresso"))
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.pct = QLabel("0/0 · 0%")
        self.pct.setStyleSheet("font-weight:700;")
        prog.addWidget(self.barra, 1)
        prog.addWidget(self.pct)
        raiz.addLayout(prog)

        self.aviso = QLabel("")
        self.aviso.setObjectName("alerta")
        self.aviso.setWordWrap(True)
        self.aviso.setVisible(False)
        self.estado = QLabel("Selecione uma planilha para começar.")
        self.estado.setObjectName("info")
        self.estado.setWordWrap(True)
        demo = QLabel("Modo demonstração: todas as ações acontecem num portal fictício local e os resultados "
                      "vão para uma cópia da planilha.")
        demo.setObjectName("demo")
        demo.setWordWrap(True)
        raiz.addWidget(self.aviso)
        raiz.addWidget(self.estado)
        raiz.addWidget(demo)

        # seleção
        sel = QHBoxLayout()
        sel.setSpacing(16)
        b_todas, b_limpar = QPushButton("Selecionar todas as aptas"), QPushButton("Limpar seleção")
        b_todas.clicked.connect(lambda: self._marcar_todas(True))
        b_limpar.clicked.connect(lambda: self._marcar_todas(False))
        self.filtro = QComboBox()
        self.filtro.addItems(list(FILTROS))
        self.filtro.currentIndexChanged.connect(lambda _: self._filtrar())
        self.contadores = QLabel("Aptas: 0 | Selecionadas: 0 | Manuais: 0")
        sel.addWidget(b_todas, 2)
        sel.addWidget(b_limpar, 2)
        sel.addWidget(self.filtro, 2)
        sel.addWidget(self.contadores, 2, Qt.AlignmentFlag.AlignRight)
        raiz.addLayout(sel)

        # tabela
        cols = ["", *[r for _, r in f.colunas_tabela], "Situação", "Resultado"]
        quadro = cartao()
        ql = QVBoxLayout(quadro)
        ql.setContentsMargins(8, 6, 8, 6)
        self.tabela = QTableWidget(0, len(cols))
        self.tabela.setHorizontalHeaderLabels(cols)
        self.tabela.verticalHeader().setVisible(False)
        self.tabela.verticalHeader().setDefaultSectionSize(40)
        self.tabela.setShowGrid(False)
        self.tabela.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabela.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabela.setItemDelegateForColumn(len(cols) - 2, PilulaDelegate(f, self.tabela))
        h = self.tabela.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(len(cols) - 1, QHeaderView.ResizeMode.Stretch)
        h.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.tabela.itemChanged.connect(lambda *_: self._atualizar_contadores())
        ql.addWidget(self.tabela)
        raiz.addWidget(quadro, 1)

        botoes = QHBoxLayout()
        botoes.setSpacing(12)
        self.b_iniciar = QPushButton(f.verbo)
        self.b_iniciar.setObjectName("primario")
        self.b_pausar = QPushButton("Pausar")
        self.b_parar = QPushButton("Parar")
        self.b_parar.setObjectName("perigo")
        self.b_abrir = QPushButton("Abrir resultados")
        self.b_salvar = QPushButton("Salvar resultado como…")
        self.b_iniciar.clicked.connect(self.iniciar)
        self.b_pausar.clicked.connect(self._alternar_pausa)
        self.b_parar.clicked.connect(self.parar)
        self.b_abrir.clicked.connect(lambda: abrir_pasta(Path(self.saida).parent if self.saida
                                                         else self.cfg.pasta_resultados))
        self.b_salvar.clicked.connect(self._salvar_como)
        botoes.addStretch(1)
        for b in (self.b_iniciar, self.b_pausar, self.b_parar, self.b_abrir, self.b_salvar):
            botoes.addWidget(b)
        raiz.addLayout(botoes)
        self._modo_ocioso(True)

    @staticmethod
    def _abreviar(caminho: str) -> str:
        partes = Path(caminho).parts if caminho else ()
        return caminho if len(partes) <= 3 else ".../" + "/".join(partes[-2:])

    def _mostrar_arquivo(self, texto: str) -> None:
        self.sub_planilha.setText(Path(texto).name if texto.strip() else "Arraste uma planilha .xlsx ou selecione")

    def _modo_ocioso(self, ocioso: bool) -> None:
        self.b_iniciar.setEnabled(ocioso and bool(self.selecionadas()))
        self.b_pausar.setEnabled(not ocioso)
        self.b_parar.setEnabled(not ocioso)
        self.b_salvar.setEnabled(ocioso and bool(self.saida) and Path(self.saida).is_file())
        self.b_abrir.setEnabled(True)
        self.aba.setEnabled(ocioso)
        for w in self.findChildren(QPushButton):
            if w.text() in ("Selecionar planilha", "Usar exemplo", "Selecionar pasta",
                            "Selecionar todas as aptas", "Limpar seleção"):
                w.setEnabled(ocioso)

    def bloquear(self, bloqueado: bool) -> None:
        """Outra automação está rodando: esta página só consulta."""
        self.b_iniciar.setEnabled(not bloqueado and bool(self.selecionadas()) and self.trabalhador is None)

    # ---------------------------------------------------------------- planilha
    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(".xlsx") for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        for u in e.mimeData().urls():
            if u.toLocalFile().lower().endswith(".xlsx") and self.trabalhador is None:
                self.caminho.setText(u.toLocalFile())
                self.carregar()
                break

    def _procurar(self) -> None:
        arq, _ = QFileDialog.getOpenFileName(self, "Planilha", str(Path.cwd()), "Planilhas (*.xlsx)")
        if arq:
            self.caminho.setText(arq)
            self.carregar()

    def _escolher_pasta(self, campo: QLineEdit) -> None:
        pasta = QFileDialog.getExistingDirectory(self, "Pasta", campo.text() or str(Path.cwd()))
        if pasta:
            campo.setText(pasta)

    def _salvar_como(self) -> None:
        if not (self.saida and Path(self.saida).is_file()):
            return
        destino, _ = QFileDialog.getSaveFileName(self, "Salvar resultado como", str(Path.cwd() / Path(self.saida).name),
                                                 "Planilhas (*.xlsx)")
        if destino:
            shutil.copyfile(self.saida, destino)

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
        self.aviso.setVisible(bool(texto))

    def _limpar_tabela(self) -> None:
        self.tabela.setRowCount(0)
        self.linhas_tabela.clear()
        self._manuais = 0
        self._atualizar_contadores()
        self._modo_ocioso(True)

    def _preencher(self, leitura) -> None:
        self.tabela.blockSignals(True)
        self.tabela.setRowCount(0)
        self.linhas_tabela.clear()
        self.tabela.setRowCount(len(leitura.linhas))
        pronta = f"Pronta para {VERBO_PRONTA.get(self.ficha.chave, 'processar')}"
        self._manuais = 0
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
            status = pronta if apta else (ln.anterior or ln.status)
            if status == "Fazer manualmente":
                self._manuais += 1
            self.tabela.setItem(i, n + 1, QTableWidgetItem(status))
            self.tabela.setItem(i, n + 2, QTableWidgetItem(ln.motivo))
        self.tabela.blockSignals(False)
        self.total, self.feitas = len(leitura.linhas), 0
        self.contagem.clear()
        self.barra.setMaximum(max(self.total, 1))
        self.barra.setValue(0)
        self._filtrar()
        self._modo_ocioso(self.trabalhador is None)
        aptas = sum(1 for ln in leitura.linhas if ln.apta)
        self.estado.setText(f"{len(leitura.linhas)} linhas importadas. Selecione as linhas aptas que deseja "
                            f"processar. Os resultados serão gravados em uma cópia.")
        self._atualizar_indicadores(restantes=aptas)
        self._atualizar_contadores()

    def _marcar_todas(self, marcar: bool) -> None:
        self.tabela.blockSignals(True)
        for i in range(self.tabela.rowCount()):
            it = self.tabela.item(i, 0)
            if it.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                it.setCheckState(Qt.CheckState.Checked if marcar else Qt.CheckState.Unchecked)
        self.tabela.blockSignals(False)
        self._atualizar_contadores()

    def _filtrar(self) -> None:
        prefixo = FILTROS.get(self.filtro.currentText())
        n = len(self.ficha.colunas_tabela)
        for i in range(self.tabela.rowCount()):
            situacao = self.tabela.item(i, n + 1).text()
            self.tabela.setRowHidden(i, bool(prefixo) and not situacao.startswith(prefixo))

    def _atualizar_contadores(self) -> None:
        sel = len(self.selecionadas())
        aptas = sum(1 for i in range(self.tabela.rowCount())
                    if self.tabela.item(i, 0).flags() & Qt.ItemFlag.ItemIsUserCheckable)
        self.contadores.setText(f"Aptas: {aptas} | Selecionadas: {sel} | Manuais: {self._manuais}")
        verbo = self.ficha.verbo
        self.b_iniciar.setText(f"{verbo} ({sel} {'linha' if sel == 1 else 'linhas'})" if sel else verbo)
        if self.trabalhador is None:
            self.b_iniciar.setEnabled(bool(sel))

    def _atualizar_indicadores(self, restantes: int | None = None) -> None:
        self.t_total.definir(len(self.linhas_tabela) or self.total)
        self.t_concluidas.definir(self.contagem.get("Concluída", 0))
        self.t_erros.definir(self.contagem.get("Erro", 0))
        self.t_restantes.definir(restantes if restantes is not None else max(self.total - self.feitas, 0))
        pct = round(100 * self.feitas / max(self.total, 1))
        self.pct.setText(f"{self.feitas}/{self.total} · {pct}%")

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
        self.total = len(sel)
        self._atualizar_indicadores()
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
            self._atualizar_indicadores()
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
            self.feitas += 1
            self.contagem[d["status"]] = self.contagem.get(d["status"], 0) + 1
            self.barra.setValue(self.feitas)
            self._atualizar_indicadores()
        elif e.tipo == "pausado":
            self.estado.setText("Em pausa. Clique em Continuar para seguir.")
        elif e.tipo == "fim":
            r = d["resumo"]
            partes = " · ".join(f"{v} {k}" for k, v in sorted(r.contagem.items(), key=lambda kv: -kv[1]))
            interrompida = r.lote and r.lote.interrompido
            self.estado.setText(("Fila interrompida" if interrompida else "Fila concluída")
                                + f" em {r.duracao_s:.0f}s · {partes}")
            self.saida = r.planilha
            self.sub_planilha.setText(f"{Path(self.caminho.text()).name} · última execução")
        self.evento.emit(self, e)
