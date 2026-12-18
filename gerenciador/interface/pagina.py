"""Tela de uma automação (igual para Cadastro, Despesa e Faturamento).

De cima para baixo: cabeçalho com o selo da situação; faixa de planilha, aba e parâmetros; números e progresso numa
linha; faixa colorida de avisos; filtros com contagem e busca; a tabela; e o rodapé com os botões do momento (antes,
durante e depois da fila). **Pausar** e **Parar** só agem entre um registro e outro: quem decide é o controlador.
"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..automacoes.base import Ficha
from ..controlador import Evento
from ..nucleo.config import Config
from ..nucleo.planilha import ler_planilha
from . import historico, icones, paleta
from . import situacao as S
from .componentes import Faixa, Numero, RotuloEncurtado, Selo, cartao, icone_cartao, rotulo
from .trabalhador import Trabalhador
from .util import abrir_pasta

#: colunas de identificação: nunca são cortadas e entram na busca
IDENTIFICADORES = ("auto", "placa", "codigo", "originaria")
#: filtros na ordem da tela; os de `SEMPRE` aparecem mesmo com zero ("ja" usa o Status da ficha no plural)
FILTROS = (("todas", "Todas"), ("prontas", "Prontas"), ("manuais", "Manuais"), ("fila", "Na fila"), ("ja", ""),
           ("concluidas", "Concluídas"), ("erros", "Erros"), ("conferir", "A conferir"))
SEMPRE = ("todas", "concluidas", "erros")
PAPEL_STATUS = Qt.ItemDataRole.UserRole + 3       # Status real da linha (a tela mostra a etiqueta)
PAPEL_APTA = Qt.ItemDataRole.UserRole + 1         # na caixa de seleção: a linha é apta
PAPEL_ATIVA = Qt.ItemDataRole.UserRole + 2        # a linha em andamento


class SituacaoDelegate(QStyledItemDelegate):
    """Desenha a Situação como etiqueta "● texto" no tom do grupo; a linha em andamento vira pílula azul cheia."""

    def __init__(self, ficha: Ficha, pai=None) -> None:
        super().__init__(pai)
        self.ja_feito = ficha.ja_feito

    @staticmethod
    def _fonte(option):
        fonte = option.font
        fonte.setWeight(fonte.Weight.DemiBold)
        return fonte

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        largura = QFontMetrics(self._fonte(option)).horizontalAdvance("● " + (index.data() or "")) + 44
        return QSize(largura, 40)

    def paint(self, painter, option, index) -> None:  # noqa: N802
        texto = index.data() or ""
        if not texto:
            return super().paint(painter, option, index)
        if index.data(PAPEL_ATIVA):
            painter.fillRect(option.rect, QColor(paleta.LINHA_ATIVA))
        grupo = S.categoria(index.data(PAPEL_STATUS) or texto, self.ja_feito)
        t = paleta.tom(S.TOM_DA_CATEGORIA.get(grupo or "", "neutro"))
        fundo, cor = (paleta.AZUL, paleta.TEXTO_SOBRE_AZUL) if grupo == "andamento" else (t.fundo, t.texto)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fonte = self._fonte(option)
        painter.setFont(fonte)
        etiqueta = "● " + texto
        largura = QFontMetrics(fonte).horizontalAdvance(etiqueta) + 26
        r = QRect(option.rect.left() + 6, option.rect.center().y() - 13, min(largura, option.rect.width() - 10), 26)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(fundo))
        painter.drawRoundedRect(QRectF(r), 13, 13)
        painter.setPen(QColor(cor))
        painter.drawText(r, Qt.AlignmentFlag.AlignCenter, etiqueta)
        painter.restore()


class CaixaDelegate(QStyledItemDelegate):
    """Coluna da caixa de seleção: a linha em andamento ganha uma barra azul à esquerda."""

    def paint(self, painter, option, index) -> None:  # noqa: N802
        super().paint(painter, option, index)
        if index.data(PAPEL_ATIVA):
            painter.fillRect(QRect(option.rect.left(), option.rect.top(), 3, option.rect.height()), QColor(paleta.AZUL))


class PaginaAutomacao(QWidget):
    iniciou = Signal(object)          # esta página
    terminou = Signal(object)
    evento = Signal(object, object)   # (página, Evento): o widget flutuante escuta
    mudou = Signal(object)            # a situação mudou (barra lateral e Visão Geral se atualizam)

    def __init__(self, ficha: Ficha, cfg: Config, pasta_exemplos: Path) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.ficha, self.cfg, self.pasta_exemplos = ficha, cfg, pasta_exemplos
        self.trabalhador: Trabalhador | None = None
        self.linhas_tabela: dict[int, int] = {}       # linha da planilha -> linha da tabela
        self.contagem: dict[str, int] = {}            # Status -> quantas, na fila atual
        self.total = self.feitas = 0
        self.saida: str = ""
        self.agora = self.etapa_atual = ""
        self.pedido = ""                              # "" | "pausa" | "parada": pedido do operador ainda não atendido
        self.pausado = False
        self.fim: tuple[str, str] | None = None       # (estado, tom) da última fila desta sessão
        self.fim_em: datetime | None = None
        self.lida_em: datetime | None = None
        self.outra_rodando = False
        self.pendencias: list[tuple[str, str, str, str]] = []
        self._mensagem: tuple[str, str] = ("", "informacao")
        self._linha_ativa: int | None = None
        self._filtro = "todas"
        self._widgets_param: dict[str, QWidget] = {}
        self._botoes_pasta: list[QPushButton] = []
        self.falha = ""
        self.silencioso = False                       # testes: sem caixa de diálogo na falha
        self._montado = False
        self.setAcceptDrops(True)
        self._montar()
        self._montado = True
        self.atualizar_pendencias()

    # ---------------------------------------------------------------- montagem
    def _cartao_campo(self, icone: str, titulo: str, valor: QWidget, *acoes: QWidget) -> QFrame:
        c = cartao()
        lay = QHBoxLayout(c)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(12)
        textos = QVBoxLayout()
        textos.setSpacing(1)
        textos.addWidget(rotulo(titulo, "rotulo-campo"))
        textos.addWidget(valor)
        lay.addWidget(icone_cartao(icone))
        lay.addLayout(textos, 1)
        for a in acoes:
            lay.addWidget(a)
        return c

    def _montar(self) -> None:
        f = self.ficha
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(30, 24, 30, 18)
        raiz.setSpacing(12)

        cab = QHBoxLayout()
        textos = QVBoxLayout()
        textos.setSpacing(2)
        textos.addWidget(rotulo(f.nome, "titulo"))
        self.subtitulo = rotulo("", "suave")
        textos.addWidget(self.subtitulo)
        cab.addLayout(textos, 1)
        self.selo = Selo()
        demo = Selo("Demo", "atencao", ponto=False)
        demo.setToolTip("Modo demonstração: tudo acontece num portal fictício local, com dados fictícios, "
                        "e os resultados vão para uma cópia da planilha.")
        cab.addWidget(self.selo, 0, Qt.AlignmentFlag.AlignTop)
        cab.addWidget(demo, 0, Qt.AlignmentFlag.AlignTop)
        raiz.addLayout(cab)

        # planilha, aba e parâmetros
        self.caminho = QLineEdit()
        self.caminho.setVisible(False)
        self.nome_planilha = RotuloEncurtado("Nenhuma planilha escolhida", "valor-campo")
        self.b_exemplo, self.b_trocar = QPushButton("Usar exemplo"), QPushButton("Escolher")
        self.b_trocar.setToolTip("Escolher ou trocar a planilha (Ctrl+O)")
        self.b_exemplo.clicked.connect(self.usar_exemplo)
        self.b_trocar.clicked.connect(self.trocar_planilha)
        campos = QHBoxLayout()
        campos.setSpacing(14)
        campos.addWidget(self._cartao_campo("documento", "Planilha", self.nome_planilha, self.b_exemplo,
                                            self.b_trocar), 4)  # o nome da planilha não fica cortado
        self.aba = QComboBox()
        self.aba.setMinimumWidth(130)
        self.aba.currentIndexChanged.connect(lambda _: self.carregar(trocou_aba=True))
        campos.addWidget(self._cartao_campo("aba", "Aba", self.aba), 1)
        for p in f.parametros:
            if p.tipo == "lista":
                lista = QComboBox()
                lista.addItems(list(p.opcoes))
                lista.currentIndexChanged.connect(lambda _: self._mudou())
                w: QWidget = lista
                campos.addWidget(self._cartao_campo("lista", p.rotulo + " *", w), 2)
            else:
                caminho = QLineEdit()
                caminho.setVisible(False)
                valor = rotulo(p.ajuda or f"Escolha {p.rotulo.lower()}", "suave")
                valor.setWordWrap(True)
                b = QPushButton("Escolher")
                b.clicked.connect(lambda _=False, campo=caminho: self._escolher_pasta(campo))
                caminho.textChanged.connect(lambda txt, v=valor, ajuda=p.ajuda: self._mostrar_pasta(v, txt, ajuda))
                w = caminho
                campos.addWidget(self._cartao_campo("pasta", p.rotulo + " *", valor, b), 2)
                self._botoes_pasta.append(b)
            if p.ajuda:
                w.setToolTip(p.ajuda)
            self._widgets_param[p.chave] = w
        raiz.addLayout(campos)

        # números e progresso numa linha
        c_num = cartao()
        ln = QHBoxLayout(c_num)
        ln.setContentsMargins(20, 12, 20, 12)
        ln.setSpacing(30)
        # "Selecionadas" e não "Total": a fila roda só as linhas marcadas, e a pílula Todas conta a planilha inteira
        self.n_total = Numero("Selecionadas", paleta.TEXTO)
        self.n_concluidas = Numero("Concluídas", paleta.TONS["sucesso"].forte)
        self.n_erros = Numero("Erros", paleta.TONS["erro"].forte)
        self.n_conferir = Numero(S.ROTULO_A_CONFERIR, paleta.TONS["atencao"].forte)
        self.n_restantes = Numero("Restantes", paleta.TONS["informacao"].forte)
        for w in (self.n_total, self.n_concluidas, self.n_erros, self.n_conferir, self.n_restantes):
            ln.addWidget(w)
        prog = QVBoxLayout()
        prog.setSpacing(8)
        topo = QHBoxLayout()
        self.agora_rotulo = rotulo("Nenhuma linha processada", "suave")
        self.pct = rotulo("0/0 · 0%")
        self.pct.setStyleSheet("font-weight:700;")
        topo.addWidget(self.agora_rotulo, 1)
        topo.addWidget(self.pct)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        prog.addLayout(topo)
        prog.addWidget(self.barra)
        ln.addLayout(prog, 1)
        raiz.addWidget(c_num)

        self.faixa = Faixa()
        raiz.addWidget(self.faixa)

        # filtros com contagem e busca
        filtros = QHBoxLayout()
        filtros.setSpacing(8)
        self.grupo_filtros = QButtonGroup(self)
        self.grupo_filtros.setExclusive(True)
        self.filtros: dict[str, QPushButton] = {}
        for chave, _ in FILTROS:
            b = QPushButton()
            b.setObjectName("filtro")
            b.setCheckable(True)
            b.setChecked(chave == "todas")
            b.clicked.connect(lambda _=False, k=chave: self.filtrar(k))
            self.grupo_filtros.addButton(b)
            self.filtros[chave] = b
            filtros.addWidget(b)
        filtros.addStretch(1)
        self.busca = QLineEdit()
        self.busca.setClearButtonEnabled(True)
        self.busca.setPlaceholderText(self._dica_busca())
        self.busca.setToolTip("Buscar na tabela (Ctrl+F)")
        self.busca.setMinimumWidth(250)
        self.busca.addAction(QAction(icones.icone("busca", paleta.TEXTO_SUAVE, 16), "", self.busca),
                             QLineEdit.ActionPosition.LeadingPosition)
        self.busca.textChanged.connect(lambda _: self._aplicar_filtro())
        filtros.addWidget(self.busca)
        raiz.addLayout(filtros)

        # tabela
        cols = ["Todas", *[r for _, r in f.colunas_tabela], "Situação", "Resultado"]
        self.col_situacao, self.col_resultado = len(cols) - 2, len(cols) - 1
        quadro = cartao()
        ql = QVBoxLayout(quadro)
        ql.setContentsMargins(8, 4, 8, 4)
        self.tabela = QTableWidget(0, len(cols))
        self.tabela.setHorizontalHeaderLabels(cols)
        cabecalho_caixas = self.tabela.horizontalHeaderItem(0)
        if cabecalho_caixas is not None:
            cabecalho_caixas.setToolTip("Marcar ou desmarcar todas as linhas aptas")
        self.tabela.verticalHeader().setVisible(False)
        self.tabela.verticalHeader().setDefaultSectionSize(42)
        self.tabela.setShowGrid(False)
        self.tabela.setWordWrap(False)
        self.tabela.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tabela.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabela.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabela.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tabela.setItemDelegateForColumn(0, CaixaDelegate(self.tabela))
        self.tabela.setItemDelegateForColumn(self.col_situacao, SituacaoDelegate(f, self.tabela))
        h = self.tabela.horizontalHeader()
        # Identificadores, dados e Situação nunca são cortados: quem encolhe é o Resultado;
        # sem espaço, a tabela rola na horizontal.
        h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(self.col_resultado, QHeaderView.ResizeMode.Stretch)
        h.setMinimumSectionSize(60)
        h.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        h.setSectionsClickable(True)
        h.sectionClicked.connect(lambda col: self.alternar_todas() if col == 0 else None)
        self.tabela.itemChanged.connect(lambda *_: self._mudou())
        ql.addWidget(self.tabela)
        raiz.addWidget(quadro, 1)

        # rodapé: os botões dependem do momento (antes, durante, depois da fila)
        rodape = QHBoxLayout()
        rodape.setSpacing(10)
        self.rodape_texto = rotulo("")
        self.rodape_texto.setTextFormat(Qt.TextFormat.RichText)
        rodape.addWidget(self.rodape_texto, 1)
        self.b_selecao = QPushButton("Limpar seleção")
        self.b_iniciar = QPushButton(f.verbo)
        self.b_iniciar.setObjectName("primario")
        self.b_iniciar.setIcon(icones.icone("iniciar", paleta.TEXTO_SOBRE_AZUL, 16))
        self.b_pausar = QPushButton("Pausar após o registro atual")
        self.b_parar = QPushButton("Parar")
        self.b_parar.setObjectName("perigo")
        self.b_parar.setIcon(icones.icone("parar", paleta.TONS["erro"].texto, 16))
        self.b_abrir = QPushButton("Abrir resultados")
        self.b_abrir.setIcon(icones.icone("abrir", paleta.TEXTO, 16))
        self.b_salvar = QPushButton("Salvar resultado como…")
        self.b_salvar.setObjectName("primario")
        self.b_salvar.setIcon(icones.icone("baixar", paleta.TEXTO_SOBRE_AZUL, 16))
        self.b_selecao.clicked.connect(self.alternar_todas)
        self.b_iniciar.clicked.connect(self.iniciar)
        self.b_pausar.clicked.connect(self._alternar_pausa)
        self.b_parar.clicked.connect(self.parar)
        self.b_abrir.clicked.connect(lambda: abrir_pasta(Path(self.saida).parent if self.saida
                                                         else self.cfg.pasta_resultados))
        self.b_salvar.clicked.connect(self._salvar_como)
        for b in (self.b_selecao, self.b_iniciar, self.b_pausar, self.b_parar, self.b_abrir, self.b_salvar):
            rodape.addWidget(b)
        raiz.addLayout(rodape)
        self._mensagem = ("Escolha uma planilha .xlsx: arraste para esta tela, use Ctrl+O ou Usar exemplo. Os "
                          "resultados vão para uma cópia; a planilha original nunca é alterada.", "informacao")

    def _dica_busca(self) -> str:
        nomes = ["AIT" if "AIT" in r else r if r == "Auto" else r.lower()
                 for k, r in self.ficha.colunas_tabela if k in IDENTIFICADORES]
        return "Buscar " + (", ".join(nomes[:-1]) + " ou " + nomes[-1] if len(nomes) > 1 else "".join(nomes))

    @staticmethod
    def _abreviar(caminho: str) -> str:
        partes = Path(caminho).parts if caminho else ()
        return caminho if len(partes) <= 3 else ".../" + "/".join(partes[-2:])

    def _mostrar_pasta(self, valor: QLabel, texto: str, ajuda: str) -> None:
        valor.setText(self._abreviar(texto) or ajuda)
        valor.setObjectName("valor-campo" if texto else "suave")
        valor.style().unpolish(valor)
        valor.style().polish(valor)
        self._mudou()

    # ---------------------------------------------------------------- situação
    @property
    def rodando(self) -> bool:
        return self.trabalhador is not None

    def momento(self) -> str:
        """antes | durante | depois: decide os botões do rodapé e o subtítulo."""
        if self.rodando:
            return "durante"
        if self.fim and not self.selecionadas():
            return "depois"
        return "antes"

    def falta_parametro(self) -> str:
        valores = self.parametros()
        return next((p.rotulo for p in self.ficha.parametros if not valores.get(p.chave)), "")

    def situacao(self) -> tuple[str, str]:
        """(texto, tom) do selo do cabeçalho; a Visão Geral usa o mesmo."""
        if self.rodando:
            if self.pedido == "parada":
                return "Parando…", "atencao"
            if self.pausado:
                return "Pausado", "atencao"
            if self.pedido == "pausa":
                return "Pausando…", "atencao"
            return "Executando", "informacao"
        if self.pendencias:
            return "Bloqueada", "erro"
        if self.outra_rodando:
            return "Outra fila rodando", "neutro"
        if not self.tabela.rowCount():
            return "Sem planilha", "neutro"
        if self.fim and not self.selecionadas():
            return self.fim
        if self.falta_parametro():
            return "Falta o parâmetro", "atencao"
        if self.selecionadas():
            return "Pronta para iniciar", "sucesso"
        return "Nenhuma linha selecionada", "neutro"

    def status_das_linhas(self) -> list[str]:
        return [self._status(i) for i in range(self.tabela.rowCount())]

    def contagem_por_grupo(self) -> dict[str, int]:
        return S.contar(self.status_das_linhas(), self.ficha.ja_feito)

    def erros_da_fila(self) -> int:
        """Linhas com Erro: falharam sem efeito no sistema e podem ser corrigidas e rodadas de novo."""
        return self.contagem.get("Erro", 0)

    def conferir_da_fila(self) -> int:
        """Linhas A conferir (o "Verificar" da planilha): podem ter tido efeito e pedem conferência no sistema."""
        return sum(v for k, v in self.contagem.items() if k.casefold().startswith("verificar"))

    def atencao(self) -> list[tuple[str, str, str, str]]:
        """Linhas desta sessão com Erro ou A conferir: (selo, tom, auto, resultado)."""
        saida = []
        col_auto = 1 + [k for k, _ in self.ficha.colunas_tabela].index("auto")
        for i in range(self.tabela.rowCount()):
            grupo = S.categoria(self._status(i), self.ficha.ja_feito)
            if grupo in ("erros", "conferir"):
                saida.append(("Erro" if grupo == "erros" else S.ROTULO_A_CONFERIR,
                              S.TOM_DA_CATEGORIA[grupo],  # o mesmo tom da etiqueta na tabela
                              self._item(i, col_auto).text(), self._item(i, self.col_resultado).text()))
        return saida

    def atualizar_pendencias(self) -> None:
        """Relê as pendências do histórico (só leitura): qualquer pendência bloqueia a próxima fila até `conferir`."""
        try:
            self.pendencias = historico.pendencias(self.cfg)
        except Exception:  # noqa: BLE001 - histórico ilegível: a fila não começa sem conferência
            self.pendencias = [("?", "?", "HISTORICO_ILEGIVEL", "")]
        self._mudou()

    def pendencias_desta(self) -> list[tuple[str, str, str, str]]:
        return [p for p in self.pendencias if p[0] == self.ficha.chave]

    def texto_bloqueio(self) -> str:
        if not self.pendencias:
            return ""
        lista = ", ".join(f"{auto} ({S.texto_legivel(estado).lower()})" for _, auto, estado, _ in self.pendencias[:3])
        mais = f" e mais {len(self.pendencias) - 3}" if len(self.pendencias) > 3 else ""
        exemplo = self.pendencias[0][1]
        return (f"Fila bloqueada: {lista}{mais} aguarda conferência de uma execução anterior. Confira no portal e "
                f"rode  python -m gerenciador conferir {exemplo} \"o que foi verificado\"  para liberar.")

    def _mudou(self) -> None:
        """Recalcula o que depende da situação: selo, subtítulo, faixa, filtros, números e rodapé."""
        if not self._montado:
            return
        self.selo.definir(*self.situacao())
        mom = self.momento()
        self.subtitulo.setText({"antes": "Escolha a planilha, confira as linhas aptas e inicie a fila.",
                                "durante": "Fila em andamento. Pausar e Parar agem só entre um registro e outro.",
                                "depois": "Fila encerrada. Os resultados estão na cópia da planilha."}[mom])
        self._atualizar_faixa()
        self._atualizar_filtros()
        self._atualizar_numeros()
        self._atualizar_rodape(mom)
        ocioso = not self.rodando
        for w in (self.b_exemplo, self.b_trocar, self.aba, *self._botoes_pasta, *self._widgets_param.values()):
            w.setEnabled(ocioso)
        self.mudou.emit(self)

    def _atualizar_faixa(self) -> None:
        if self.rodando and not self.fim:
            if self.pedido == "parada":
                self.faixa.definir("Parando após o registro atual… A linha em andamento termina antes.", "atencao")
            elif self.pausado:
                self.faixa.definir("Fila pausada entre dois registros. Clique em Continuar para seguir.", "atencao")
            elif self.pedido == "pausa":
                self.faixa.definir("Pausando após o registro atual…", "atencao")
            elif self.agora:
                agora = " · ".join(x for x in (self.agora, self.etapa_atual) if x)
                self.faixa.definir(f"Linha {self.feitas + 1} de {self.total} · {agora}", "informacao")
            else:
                self.faixa.definir("Preparando a fila…", "informacao")
            return
        texto, tom = self._mensagem
        bloqueio = self.texto_bloqueio()
        if bloqueio:
            texto, tom = (f"{texto}  {bloqueio}" if texto and self.fim else bloqueio), "erro"
        self.faixa.definir(texto, tom)

    def _atualizar_filtros(self) -> None:
        cont = self.contagem_por_grupo()
        total = self.tabela.rowCount()
        ja = self.ficha.ja_feito
        for chave, nome in FILTROS:
            n = S.contagem_da_pilula(chave, total, cont)
            b = self.filtros[chave]
            b.setText(f"{nome or ja + 's'}   {n}")
            b.setVisible(chave in SEMPRE or n > 0 or chave == self._filtro)
        self._aplicar_filtro()

    def _atualizar_numeros(self) -> None:
        if self.rodando or self.fim:
            total, feitas = self.total, self.feitas
            self.n_total.definir(total)
            self.n_concluidas.definir(self.contagem.get("Concluída", 0))
            self.n_erros.definir(self.erros_da_fila())
            self.n_conferir.definir(self.conferir_da_fila())
            self.n_restantes.definir(max(total - feitas, 0))
        else:
            total, feitas = len(self.selecionadas()), 0
            self.n_total.definir(total)
            for n in (self.n_concluidas, self.n_erros, self.n_conferir):
                n.definir(0)
            self.n_restantes.definir(total)
        self.barra.setMaximum(max(total, 1))
        self.barra.setValue(feitas)
        self.pct.setText(f"{feitas}/{total} · {round(100 * feitas / max(total, 1))}%")
        if self.rodando:
            agora = " · ".join(x for x in (self.agora, self.etapa_atual) if x)
            self.agora_rotulo.setText(f"Agora: {agora}" if agora else "Preparando a fila…")
        elif self.fim and self.fim_em:
            self.agora_rotulo.setText(f"Encerrada às {self.fim_em:%H:%M}")
        else:
            self.agora_rotulo.setText("Nenhuma linha processada")

    def _atualizar_rodape(self, mom: str) -> None:
        sel = len(self.selecionadas())
        visiveis = {"antes": (self.b_selecao, self.b_iniciar), "durante": (self.b_pausar, self.b_parar),
                    "depois": (self.b_abrir, self.b_salvar)}[mom]
        for b in (self.b_selecao, self.b_iniciar, self.b_pausar, self.b_parar, self.b_abrir, self.b_salvar):
            b.setVisible(b in visiveis)
        if mom == "antes":
            total = self.tabela.rowCount()
            if not total:
                self.rodape_texto.setText("Arraste uma planilha .xlsx para esta tela ou use Ctrl+O.")
            else:
                extra = " · as manuais ficam de fora" if self.contagem_por_grupo()["manuais"] else ""
                self.rodape_texto.setText(f"<b>{S.plural(sel, 'selecionada', 'selecionadas')}</b> de {total}{extra}")
            self.b_selecao.setText("Limpar seleção" if sel else "Selecionar todas")
            self.b_selecao.setEnabled(bool(self._aptas()))
            verbo = self.ficha.verbo
            self.b_iniciar.setText(f"{verbo} de {S.plural(sel, 'linha', 'linhas')}" if sel else verbo)
            self.b_iniciar.setEnabled(bool(sel) and not self.pendencias and not self.outra_rodando
                                      and not self.falta_parametro())
        elif mom == "durante":
            self.rodape_texto.setText("O widget flutuante acompanha a fila com o app minimizado · Ctrl+Alt+P pausa")
            pausa = bool(self.trabalhador and self.trabalhador.controle.pausado)
            self.b_pausar.setText("Continuar" if pausa else "Pausar após o registro atual")
            self.b_pausar.setIcon(icones.icone("iniciar" if pausa else "pausa", paleta.TEXTO, 16))
            self.b_pausar.setEnabled(self.pedido != "parada")
            self.b_parar.setEnabled(self.pedido != "parada")
        else:
            nome = Path(self.saida).name if self.saida else ""
            self.rodape_texto.setText(f"Resultado gravado numa cópia: <b>{nome}</b>" if nome else "")
            self.b_salvar.setEnabled(bool(self.saida) and Path(self.saida).is_file())

    def bloquear(self, bloqueado: bool) -> None:
        """Outra automação está rodando: esta página só consulta."""
        self.outra_rodando = bloqueado and not self.rodando
        self._mudou()

    # ---------------------------------------------------------------- tabela
    def _status(self, i: int) -> str:
        it = self._item(i, self.col_situacao)
        return (it.data(PAPEL_STATUS) or it.text()) if it else ""

    def _definir_status(self, i: int, status: str) -> None:
        it = self._item(i, self.col_situacao)
        it.setData(PAPEL_STATUS, status)
        it.setText(S.rotulo_da_situacao(status))

    def _item(self, linha: int, coluna: int) -> QTableWidgetItem:
        """Célula da tabela; toda linha é preenchida inteira em `_preencher`, então a célula sempre existe."""
        it = self.tabela.item(linha, coluna)
        if it is None:
            raise LookupError(f"Célula ({linha}, {coluna}) vazia na tabela")
        return it

    def _aptas(self) -> list[int]:
        return [i for i in range(self.tabela.rowCount()) if self._item(i, 0).data(PAPEL_APTA)]

    def _travar_caixas(self, travar: bool) -> None:
        """Durante a fila as caixas ficam travadas; fora dela, só as aptas são marcáveis."""
        sinais = self.tabela.blockSignals(True)
        for i in range(self.tabela.rowCount()):
            it = self._item(i, 0)
            apta = bool(it.data(PAPEL_APTA))
            it.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled if apta and not travar
                        else Qt.ItemFlag.NoItemFlags)
        self.tabela.blockSignals(sinais)
        self._cabecalho_caixas()

    def _cabecalho_caixas(self) -> None:
        """A coluna das caixas só se chama "Todas" quando há linha marcável; sem caixas, o cabeçalho fica vazio."""
        cab = self.tabela.horizontalHeaderItem(0)
        if cab is not None:
            cab.setText("Todas" if self._aptas() else "")

    def _marcar_ativa(self, i: int | None) -> None:
        """Destaca a linha em andamento (fundo claro e barra azul); `None` tira o destaque."""
        anterior = self._linha_ativa
        self._linha_ativa = i
        sinais = self.tabela.blockSignals(True)
        for linha, ativa in ((anterior, False), (i, True)):
            if linha is None or linha >= self.tabela.rowCount():
                continue
            for j in range(self.tabela.columnCount()):
                it = self._item(linha, j)
                it.setData(PAPEL_ATIVA, True if ativa else None)
                it.setBackground(QColor(paleta.LINHA_ATIVA) if ativa else QBrush())
        self.tabela.blockSignals(sinais)

    def linha_ativa(self) -> int | None:
        return self._linha_ativa

    def alternar_todas(self, *_) -> None:
        if self.rodando:
            return
        marcar = not self.selecionadas()
        sinais = self.tabela.blockSignals(True)
        for i in self._aptas():
            it = self._item(i, 0)
            if it.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                it.setCheckState(Qt.CheckState.Checked if marcar else Qt.CheckState.Unchecked)
        self.tabela.blockSignals(sinais)
        self._mudou()

    def filtrar(self, chave: str) -> None:
        self._filtro = chave
        self.filtros[chave].setChecked(True)
        self._aplicar_filtro()

    def _aplicar_filtro(self) -> None:
        busca = self.busca.text().strip().casefold()
        cols = [j for j, (k, _) in enumerate(self.ficha.colunas_tabela, start=1) if k in IDENTIFICADORES]
        for i in range(self.tabela.rowCount()):
            ok = S.corresponde(self._filtro, self._status(i), self.ficha.ja_feito)
            if ok and busca:
                ok = any(busca in self._item(i, j).text().casefold() for j in cols)
            self.tabela.setRowHidden(i, not ok)

    def focar_busca(self) -> None:
        self.busca.setFocus()
        self.busca.selectAll()

    def buscar(self, texto: str) -> None:
        """Mostra só a linha procurada (o "Ver" da Visão Geral usa isto)."""
        self.filtrar("todas")
        self.busca.setText(texto)

    # ---------------------------------------------------------------- planilha
    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(".xlsx") for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        for u in e.mimeData().urls():
            if u.toLocalFile().lower().endswith(".xlsx") and not self.rodando:
                self.caminho.setText(u.toLocalFile())
                self.carregar()
                break

    def trocar_planilha(self, *_) -> None:
        """Ctrl+O e o botão da planilha: nunca durante a fila."""
        if self.rodando:
            return
        arq, _filtro = QFileDialog.getOpenFileName(self, "Planilha", str(Path.cwd()), "Planilhas (*.xlsx)")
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
        if self.rodando:
            return
        planilha, params = self.ficha.gerar_exemplo(self.pasta_exemplos, False)
        for chave, valor in params.items():
            w = self._widgets_param.get(chave)
            if isinstance(w, QComboBox):
                w.setCurrentText(valor)
            elif isinstance(w, QLineEdit):
                w.setText(valor)
        self.caminho.setText(str(planilha))
        self.carregar()

    def carregar(self, trocou_aba: bool = False) -> None:
        if self.rodando:
            return
        caminho = Path(self.caminho.text().strip())
        if not caminho.is_file():
            if self.caminho.text().strip():
                self._mensagem = (f"Arquivo não encontrado: {caminho.name}", "erro")
                self._mudou()
            return
        try:
            leitura = ler_planilha(caminho, self.ficha.perfil, self.aba.currentText() if trocou_aba else None)
        except Exception as exc:  # noqa: BLE001 - a mensagem da planilha inválida vai para a tela
            self._limpar_tabela()
            self.nome_planilha.setText(caminho.name)
            self._mensagem = (f"Planilha não pôde ser lida: {S.mensagem_legivel(str(exc))}", "erro")
            self._mudou()
            return
        if not trocou_aba:
            self.aba.blockSignals(True)
            self.aba.clear()
            self.aba.addItems(leitura.abas)
            self.aba.setCurrentText(leitura.aba)
            self.aba.blockSignals(False)
        self.nome_planilha.setText(caminho.name)
        self._preencher(leitura)

    def _limpar_tabela(self) -> None:
        self._marcar_ativa(None)
        self.tabela.setRowCount(0)
        self.linhas_tabela.clear()
        self.contagem.clear()
        self.total = self.feitas = 0
        self.fim = self.fim_em = None

    def _preencher(self, leitura) -> None:
        sinais = self.tabela.blockSignals(True)
        self._limpar_tabela()
        self.tabela.setRowCount(len(leitura.linhas))
        pronta = f"Pronta para {S.VERBO_PRONTA.get(self.ficha.chave, 'processar')}"
        for i, ln in enumerate(leitura.linhas):
            self.linhas_tabela[ln.linha] = i
            caixa = QTableWidgetItem()
            caixa.setData(PAPEL_APTA, ln.apta)
            caixa.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled if ln.apta
                           else Qt.ItemFlag.NoItemFlags)
            caixa.setCheckState(Qt.CheckState.Checked if ln.apta else Qt.CheckState.Unchecked)
            caixa.setData(Qt.ItemDataRole.UserRole, ln.linha)
            self.tabela.setItem(i, 0, caixa)
            for j, (chave, _) in enumerate(self.ficha.colunas_tabela, start=1):
                self.tabela.setItem(i, j, QTableWidgetItem(S.texto_da_celula(chave, ln.dados.get(chave))))
            self.tabela.setItem(i, self.col_situacao, QTableWidgetItem())
            self._definir_status(i, pronta if ln.apta else (ln.anterior or ln.status))
            res = QTableWidgetItem(S.mensagem_legivel(ln.motivo))
            res.setToolTip(res.text())
            self.tabela.setItem(i, self.col_resultado, res)
        self.tabela.blockSignals(sinais)
        self._cabecalho_caixas()
        self.saida = ""
        self.lida_em = datetime.now()
        cont = self.contagem_por_grupo()
        partes = [S.plural(cont["prontas"], "pronta", "prontas")]
        if cont["manuais"]:
            partes.append(S.plural(cont["manuais"], "manual", "manuais") + " (veja a coluna Resultado)")
        outras = len(leitura.linhas) - cont["prontas"] - cont["manuais"]
        if outras:
            partes.append(f"{outras} com resultado anterior")
        lista = ", ".join(partes[:-1]) + " e " + partes[-1] if len(partes) > 1 else partes[0]
        self._mensagem = (f"{S.plural(len(leitura.linhas), 'linha importada', 'linhas importadas')}: {lista}. "
                          "Os resultados vão para uma cópia da planilha.", "informacao")
        self._mudou()

    # ---------------------------------------------------------------- execução
    def parametros(self) -> dict[str, str]:
        saida = {}
        for chave, w in self._widgets_param.items():
            saida[chave] = w.currentText() if isinstance(w, QComboBox) else w.text().strip()  # type: ignore
        return saida

    def selecionadas(self) -> set[int]:
        return {self._item(i, 0).data(Qt.ItemDataRole.UserRole) for i in range(self.tabela.rowCount())
                if self._item(i, 0).data(PAPEL_APTA)
                and self._item(i, 0).checkState() == Qt.CheckState.Checked}

    def iniciar(self, *_) -> None:
        if self.rodando or self.outra_rodando:
            return
        erros = self.ficha.validar_parametros(self.parametros())
        if erros:
            QMessageBox.warning(self, "Parâmetros", "\n".join(erros))
            return
        sel = self.selecionadas()
        if not sel:
            QMessageBox.information(self, "Sem linhas", "Marque ao menos uma linha apta.")
            return
        self.atualizar_pendencias()
        if self.pendencias:   # o controlador também bloqueia; aqui a tela só evita o clique inútil
            QMessageBox.warning(self, self.ficha.nome, self.texto_bloqueio())
            return
        self.contagem.clear()
        self.feitas, self.total, self.saida = 0, len(sel), ""
        self.agora = self.etapa_atual = self.pedido = ""
        self.pausado, self.fim, self.fim_em = False, None, None
        sinais = self.tabela.blockSignals(True)
        for linha in sel:
            self._definir_status(self.linhas_tabela[linha], S.NA_FILA)
        self.tabela.blockSignals(sinais)
        t = Trabalhador(self.ficha, Path(self.caminho.text()), self.cfg, self.parametros(),
                        self.aba.currentText() or None, sel, self)
        t.evento.connect(self._ao_evento)
        t.falhou.connect(self._ao_falhar)
        t.finished.connect(self._ao_terminar)
        self.trabalhador = t
        self._travar_caixas(True)
        self._mudou()
        self.iniciou.emit(self)
        t.start()

    def _alternar_pausa(self) -> None:
        """Pede a pausa (ou a retomada). A pausa só vale entre dois registros: o controlador atende lá."""
        if self.trabalhador and self.pedido != "parada":
            c = self.trabalhador.controle
            c.continuar() if c.pausado else c.pausar()
            self.pedido = "pausa" if c.pausado else ""
            if not c.pausado:
                self.pausado = False
            self.evento.emit(self, Evento("pausa_pedida" if c.pausado else "retomada_pedida"))
            self._mudou()

    alternar_pausa = _alternar_pausa

    def pausar(self) -> None:
        if self.trabalhador and not self.trabalhador.controle.pausado:
            self._alternar_pausa()

    def continuar(self) -> None:
        if self.trabalhador and self.trabalhador.controle.pausado:
            self._alternar_pausa()

    def parar(self) -> None:
        """Pede a parada: a linha em andamento termina e a fila acaba antes da próxima."""
        if self.trabalhador and self.pedido != "parada":
            self.trabalhador.controle.parar()
            self.pedido = "parada"
            self.evento.emit(self, Evento("parada_pedida"))
            self._mudou()

    def _devolver_fila(self) -> None:
        """Linhas que ficaram "Na fila" (parada ou falha antes do início) voltam a ser prontas: não rodaram."""
        pronta = f"Pronta para {S.VERBO_PRONTA.get(self.ficha.chave, 'processar')}"
        sinais = self.tabela.blockSignals(True)
        for i in range(self.tabela.rowCount()):
            if S.categoria(self._status(i), self.ficha.ja_feito) in ("fila", "andamento"):
                self._definir_status(i, pronta)
        self.tabela.blockSignals(sinais)

    def _ao_falhar(self, msg: str) -> None:
        self._devolver_fila()
        self.fim = (S.INTERROMPIDA, "erro") if self.feitas else None
        self._mensagem = (S.mensagem_legivel(msg), "erro")
        self.falha = S.mensagem_legivel(msg)
        if not self.silencioso:
            QMessageBox.warning(self, self.ficha.nome, self.falha)

    def _ao_terminar(self) -> None:
        self.trabalhador = None
        self._marcar_ativa(None)
        self._devolver_fila()
        self.pedido, self.pausado, self.agora, self.etapa_atual = "", False, "", ""
        # as linhas que rodaram deixam de ser aptas; as aptas que sobraram continuam marcáveis, desmarcadas
        sinais = self.tabela.blockSignals(True)
        for i in range(self.tabela.rowCount()):
            it = self._item(i, 0)
            if not self._status(i).startswith("Pronta para"):
                it.setData(PAPEL_APTA, False)
            it.setCheckState(Qt.CheckState.Unchecked)
        self.tabela.blockSignals(sinais)
        self._travar_caixas(False)
        self.atualizar_pendencias()
        self.terminou.emit(self)

    def resumo_fim(self, contagem: dict[str, int]) -> str:
        """"N concluídas · M erros" (+ a conferir e já feitas), o mesmo texto do widget."""
        conferir = sum(v for k, v in contagem.items() if k.casefold().startswith("verificar"))
        return S.resumo(contagem.get("Concluída", 0), contagem.get("Erro", 0), conferir,
                        contagem.get(self.ficha.ja_feito, 0), self.ficha.ja_feito)

    def _ao_evento(self, e: Evento) -> None:
        d = e.dados
        if e.tipo == "inicio":
            self.total, self.saida = d["total"], d["saida"]
        elif e.tipo == "linha_inicio":
            i = self.linhas_tabela.get(d["linha"])
            self.agora, self.etapa_atual = d["auto"], ""
            if i is not None:
                sinais = self.tabela.blockSignals(True)
                self._definir_status(i, S.EM_ANDAMENTO.get(self.ficha.chave, "Processando…"))
                self.tabela.blockSignals(sinais)
                self._marcar_ativa(i)
                self.tabela.scrollToItem(self._item(i, 0))
        elif e.tipo == "etapa":
            self.agora, self.etapa_atual = d["auto"], S.nome_etapa(d["etapa"])
        elif e.tipo == "linha_fim":
            i = self.linhas_tabela.get(d["linha"])
            if i is not None:
                self._marcar_ativa(None)
                sinais = self.tabela.blockSignals(True)
                self._definir_status(i, d["status"])
                res = self._item(i, self.col_resultado)
                res.setText(S.mensagem_legivel(d["resultado"] or ""))
                res.setToolTip(res.text())
                self.tabela.blockSignals(sinais)
            self.feitas += 1
            self.contagem[d["status"]] = self.contagem.get(d["status"], 0) + 1
            self.agora = self.etapa_atual = ""
        elif e.tipo == "pausado":
            self.pausado = True
        elif e.tipo == "retomado":
            self.pausado, self.pedido = False, ""
        elif e.tipo == "fim":
            r = d["resumo"]
            lote = r.lote
            motivo = lote.motivo if lote else "FILA_CONCLUIDA"
            self.fim = S.fim_da_fila(motivo, bool(lote and lote.interrompido))
            self.fim_em = datetime.now()
            self.saida = r.planilha
            texto = f"Execução encerrada: {S.texto_legivel(motivo)}."
            if lote and lote.detalhe:
                texto += f" {S.mensagem_legivel(lote.detalhe)}"
            if self.fim[0] == S.INTERROMPIDA:
                texto += " Confira no portal antes de continuar."
            texto += f" {self.resumo_fim(self.contagem)} em {r.duracao_s:.0f} s."
            self._mensagem = (texto, self.fim[1])
        self._mudou()
        self.evento.emit(self, e)
