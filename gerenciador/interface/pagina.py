"""Tela de uma automação (igual para Cadastro, Despesa e Faturamento).

De cima para baixo: os quatro números, os parâmetros e a planilha; o aviso do momento; filtros e busca; a lista; e o
rodapé com o andamento e os botões do momento (antes, durante e depois da fila). Em **Pendências** ficam as linhas com
Erro ou Verificar, com o que fazer em cada uma, **Repetir** e **Resolvido**. **Pausar** e **Parar** só agem entre um
registro e outro: quem decide é o controlador.
"""
from __future__ import annotations

import shutil
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon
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
    QMenu,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..automacoes.base import Ficha
from ..controlador import Evento
from ..nucleo.config import Config
from ..nucleo.planilha import ler_planilha
from . import dialogos, historico, icones, paleta
from . import situacao as S
from .componentes import Faixa, RotuloEncurtado, numeros, rotulo
from .dialogos import CANCELAR
from .tabela import (
    COPIAVEIS,
    IDENTIFICADORES,
    CaixaDelegate,
    CopiavelDelegate,
    LinhaTela,
    SituacaoDelegate,
    TextoDelegate,
    TrilhoDelegate,
)
from .trabalhador import Trabalhador
from .util import abrir_pasta

#: filtros na ordem da tela; "Todas" aparece sempre, os outros só quando há linha neles
FILTROS = (("todas", "Todas"), ("prontas", "Prontas"), ("manuais", "Manuais"), ("fila", "Na fila"),
           ("pendencias", "Pendências"), ("resolvidas", "Resolvidas"))
COL_CAIXA, COL_FILA = 0, 1
AUTOS_NA_CONFIRMACAO = 5


class PaginaAutomacao(QWidget):
    iniciou = Signal(object)          # esta página
    terminou = Signal(object)
    evento = Signal(object, object)   # (página, Evento): o widget flutuante escuta
    mudou = Signal(object)            # a situação mudou (menu e Visão Geral se atualizam)

    def __init__(self, ficha: Ficha, cfg: Config, pasta_exemplos: Path) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.ficha, self.cfg, self.pasta_exemplos = ficha, cfg, pasta_exemplos
        self.perguntar = dialogos.perguntar           # os testes trocam por uma resposta pronta
        self.trabalhador: Trabalhador | None = None
        self.linhas: list[LinhaTela] = []
        self.por_numero: dict[int, int] = {}          # linha da planilha -> posição na lista
        self.contagem: dict[str, int] = {}            # Status -> quantas, na fila atual
        self.total = self.feitas = 0
        self.saida = ""
        self.agora = self.etapa_atual = ""
        self.pedido = ""                              # "" | "pausa" | "parada": pedido ainda não atendido
        self.pausado = False
        self.fim: tuple[str, str] | None = None       # (estado, tom) da última fila desta sessão
        self.fim_em: datetime | None = None
        self.lida_em: datetime | None = None
        self.outra_rodando = False
        self.pendencias: list[tuple[str, str, str, str]] = []            # o que bloqueia a próxima fila
        self.resolvidas: dict[str, tuple[str, str, str]] = {}
        self._mensagem: tuple[str, str, str] = ("", "", "neutro")        # título, explicação e tom do aviso
        self._filtro = "todas"
        self._tipos: set[str] = set()                 # tipos marcados em Pendências; vazio = todos
        self._widgets_param: dict[str, QWidget] = {}
        self._botoes_pasta: list[QPushButton] = []
        self.falha = ""
        self._montado = False
        self.setAcceptDrops(True)
        self._montar()
        self._montado = True
        self.atualizar_pendencias()

    # ---------------------------------------------------------------- montagem
    def _montar(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(32, 18, 32, 18)
        raiz.setSpacing(16)
        self._montar_cabecalho(raiz)
        painel = QFrame()
        painel.setObjectName("painel")
        lay = QVBoxLayout(painel)
        lay.setContentsMargins(0, 0, 0, 10)
        lay.setSpacing(0)
        self.faixa = Faixa()
        self.faixa.acao.connect(self.liberar_fila)
        lay.addWidget(self.faixa)
        self._montar_filtros(lay)
        self._montar_pendencias(lay)
        self._montar_tabela(lay)
        raiz.addWidget(painel, 1)
        self._montar_rodape(raiz)
        self._mensagem = ("Escolha uma planilha .xlsx",
                          "Arraste para esta tela, use Ctrl+O ou Usar exemplo. Os resultados vão para uma cópia.",
                          "neutro")

    def _montar_cabecalho(self, raiz: QVBoxLayout) -> None:
        """Números, parâmetros da automação e a planilha com a aba."""
        cab = QHBoxLayout()
        cab.setSpacing(24)
        cab.setContentsMargins(24, 0, 8, 0)
        self.numeros = numeros(self.ficha.ja_feito)
        for n in self.numeros.values():
            cab.addWidget(n)
        cab.addStretch(1)
        for p in self.ficha.parametros:
            coluna = QVBoxLayout()
            coluna.setSpacing(1)
            coluna.addWidget(rotulo(p.rotulo, "rotulo-campo"))
            if p.tipo == "lista":
                lista = QComboBox()
                lista.setObjectName("plano")
                for opcao in p.opcoes:
                    lista.addItem(opcao.split(" - ", 1)[-1], opcao)
                lista.currentIndexChanged.connect(lambda _: self._mudou())
                w: QWidget = lista
                coluna.addWidget(lista)
                cab.addLayout(coluna)
            else:
                caminho = QLineEdit()
                caminho.setVisible(False)
                valor = rotulo("Escolha a pasta", "valor-campo")
                valor.setToolTip(p.ajuda)
                coluna.addWidget(valor)
                b = QPushButton("Pasta…")
                b.setToolTip(p.ajuda)
                b.clicked.connect(lambda _=False, campo=caminho: self._escolher_pasta(campo))
                caminho.textChanged.connect(lambda texto, v=valor: self._mostrar_pasta(v, texto))
                w = caminho
                cab.addLayout(coluna)
                cab.addWidget(b)
                self._botoes_pasta.append(b)
            self._widgets_param[p.chave] = w
        self.caminho = QLineEdit()
        self.caminho.setVisible(False)
        icone = QLabel()
        icone.setPixmap(icones.pixmap("documento", paleta.TEXTO_SUAVE, 22))
        self.nome_planilha = RotuloEncurtado("Nenhuma planilha", "valor-campo")
        self.nome_planilha.setMinimumWidth(150)
        self.aba = QComboBox()
        self.aba.setObjectName("aba")
        self.aba.setToolTip("Aba da planilha")
        self.aba.currentIndexChanged.connect(lambda _: self.carregar(trocou_aba=True))
        arquivo = QVBoxLayout()
        arquivo.setSpacing(1)
        arquivo.addWidget(self.nome_planilha)
        arquivo.addWidget(self.aba)
        self.b_exemplo, self.b_trocar = QPushButton("Usar exemplo"), QPushButton("Escolher")
        self.b_trocar.setToolTip("Escolher ou trocar a planilha (Ctrl+O)")
        self.b_exemplo.clicked.connect(self.usar_exemplo)
        self.b_trocar.clicked.connect(self.trocar_planilha)
        cab.addWidget(icone)
        cab.addLayout(arquivo)
        cab.addWidget(self.b_exemplo)
        cab.addWidget(self.b_trocar)
        raiz.addLayout(cab)

    def _montar_filtros(self, raiz: QVBoxLayout) -> None:
        filtros = QHBoxLayout()
        filtros.setContentsMargins(12, 10, 16, 6)
        filtros.setSpacing(4)
        self.grupo_filtros = QButtonGroup(self)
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
        self.busca.setObjectName("busca")
        self.busca.setClearButtonEnabled(True)
        self.busca.setPlaceholderText(self._dica_busca())
        self.busca.setToolTip("Buscar na lista (Ctrl+F)")
        self.busca.setMinimumWidth(240)
        self.busca.addAction(QAction(icones.icone("busca", paleta.TEXTO_SUAVE, 16), "", self.busca),
                             QLineEdit.ActionPosition.LeadingPosition)
        self.busca.textChanged.connect(lambda _: self._aplicar_filtro())
        filtros.addWidget(self.busca)
        raiz.addLayout(filtros)

    def _montar_pendencias(self, raiz: QVBoxLayout) -> None:
        """Linha que só aparece em Pendências e Resolvidas: Tipo, quantas marcadas e os botões."""
        self.barra_pendencias = QWidget()
        lay = QHBoxLayout(self.barra_pendencias)
        lay.setContentsMargins(24, 2, 20, 8)
        lay.setSpacing(12)
        self.rotulo_tipo = rotulo("Tipo", "suave")
        self.b_tipo = QPushButton()
        self.b_tipo.setObjectName("tipo")
        self.b_tipo.setMinimumWidth(190)
        self.menu_tipo = QMenu(self.b_tipo)
        self.b_tipo.setMenu(self.menu_tipo)
        self.marcadas_texto = rotulo("", "suave")
        self.b_repetir, self.b_resolver = QPushButton("Repetir"), QPushButton("Resolvido")
        self.b_desfazer = QPushButton("Desfazer")
        self.b_repetir.setToolTip("Rodar de novo só as linhas marcadas, numa cópia nova")
        self.b_resolver.setToolTip("Tirar das Pendências o que já foi resolvido por fora. Não muda a planilha.")
        self.b_repetir.clicked.connect(self.repetir)
        self.b_resolver.clicked.connect(self.resolver)
        self.b_desfazer.clicked.connect(self.desfazer)
        for w in (self.rotulo_tipo, self.b_tipo, self.marcadas_texto):
            lay.addWidget(w)
        lay.addStretch(1)
        for b in (self.b_repetir, self.b_resolver, self.b_desfazer):
            lay.addWidget(b)
        self.barra_pendencias.setVisible(False)
        raiz.addWidget(self.barra_pendencias)

    def _montar_tabela(self, raiz: QVBoxLayout) -> None:
        f = self.ficha
        cols = ["", "Fila", *[r for _, r in f.colunas_tabela], "Situação", "Resultado", "O que fazer"]
        self.col_situacao, self.col_resultado, self.col_fazer = len(cols) - 3, len(cols) - 2, len(cols) - 1
        t = self.tabela = QTableWidget(0, len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.verticalHeader().setVisible(False)
        t.verticalHeader().setDefaultSectionSize(48)
        t.setShowGrid(False)
        t.setTextElideMode(Qt.TextElideMode.ElideRight)
        t.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        base = (lambda: self.linhas, f.ja_feito)
        t.setItemDelegate(TextoDelegate(*base, t))
        t.setItemDelegateForColumn(COL_CAIXA, CaixaDelegate(*base, self._estado_da_caixa, t))
        t.setItemDelegateForColumn(COL_FILA, TrilhoDelegate(*base, t))
        t.setItemDelegateForColumn(self.col_situacao, SituacaoDelegate(*base, t))
        for j, (chave, _) in enumerate(f.colunas_tabela, start=2):
            if chave in COPIAVEIS:
                t.setItemDelegateForColumn(j, CopiavelDelegate(*base, t))
        h = t.horizontalHeader()
        # Identificadores, dados e Situação nunca são cortados: quem encolhe é o Resultado e O que fazer;
        # sem espaço, a tabela rola na horizontal.
        h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(COL_CAIXA, QHeaderView.ResizeMode.Fixed)
        h.resizeSection(COL_CAIXA, 44)
        h.setSectionResizeMode(self.col_resultado, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(self.col_fazer, QHeaderView.ResizeMode.Stretch)
        h.setMinimumSectionSize(44)
        h.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        h.setSectionsClickable(True)
        h.sectionClicked.connect(lambda col: self.alternar_todas() if col == COL_CAIXA else None)
        t.cellClicked.connect(self._clicou)
        raiz.addWidget(t, 1)

    def _montar_rodape(self, raiz: QVBoxLayout) -> None:
        rodape = QHBoxLayout()
        rodape.setSpacing(12)
        self.estado = rotulo("")
        self.estado.setStyleSheet("font-weight:800;font-size:14px;")
        self.rodape_texto = rotulo("", "suave")
        self.b_pendencias = QPushButton("")
        self.b_pendencias.setObjectName("link")
        self.b_pendencias.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_pendencias.clicked.connect(lambda: self.filtrar("pendencias"))
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedWidth(200)
        self.pct = rotulo("")
        self.pct.setStyleSheet("font-weight:700;")
        for w in (self.estado, self.rodape_texto, self.b_pendencias, self.barra, self.pct):
            rodape.addWidget(w)
        rodape.addStretch(1)
        self.b_selecao = QPushButton("Limpar seleção")
        self.b_iniciar = QPushButton(self.ficha.verbo)
        self.b_iniciar.setObjectName("primario")
        self.b_iniciar.setIcon(icones.icone("iniciar", paleta.TEXTO_SOBRE_AZUL, 16))
        self.b_pausar, self.b_parar = QPushButton("Pausar"), QPushButton("Parar")
        self.b_pausar.setToolTip("Pausar depois do registro atual (Ctrl+Alt+P)")
        self.b_parar.setToolTip("Parar depois do registro atual")
        self.b_parar.setObjectName("perigo")
        self.b_parar.setIcon(icones.icone("parar", paleta.TONS["erro"].texto, 16))
        self.b_abrir = QPushButton("Abrir resultados")
        self.b_abrir.setIcon(icones.icone("abrir", paleta.TEXTO, 16))
        self.b_salvar = QPushButton("Salvar resultado como…")
        self.b_salvar.setObjectName("primario")
        self.b_salvar.setIcon(icones.icone("baixar", paleta.TEXTO_SOBRE_AZUL, 16))
        self.b_selecao.clicked.connect(self.alternar_todas)
        self.b_iniciar.clicked.connect(self.iniciar)
        self.b_pausar.clicked.connect(self.alternar_pausa)
        self.b_parar.clicked.connect(self.parar)
        self.b_abrir.clicked.connect(lambda: abrir_pasta(Path(self.saida).parent if self.saida
                                                         else self.cfg.pasta_resultados))
        self.b_salvar.clicked.connect(self._salvar_como)
        for b in (self.b_selecao, self.b_iniciar, self.b_pausar, self.b_parar, self.b_abrir, self.b_salvar):
            rodape.addWidget(b)
        raiz.addLayout(rodape)

    def _dica_busca(self) -> str:
        nomes = ["AIT" if "AIT" in r else r.lower() for k, r in self.ficha.colunas_tabela if k in IDENTIFICADORES]
        return "Buscar " + (", ".join(nomes[:-1]) + " ou " + nomes[-1] if len(nomes) > 1 else "".join(nomes))

    def _mostrar_pasta(self, valor: QLabel, texto: str) -> None:
        valor.setText(Path(texto).name if texto else "Escolha a pasta")
        valor.setToolTip(texto)
        self._mudou()

    # ---------------------------------------------------------------- situação
    @property
    def rodando(self) -> bool:
        return self.trabalhador is not None

    def momento(self) -> str:
        """antes | durante | depois: decide o rodapé."""
        if self.rodando:
            return "durante"
        return "depois" if self.fim and not self.selecionadas() else "antes"

    def falta_parametro(self) -> str:
        valores = self.parametros()
        return next((p.rotulo for p in self.ficha.parametros if not valores.get(p.chave)), "")

    def situacao(self) -> tuple[str, str]:
        """(texto, tom) do estado no rodapé; a Visão Geral usa o mesmo."""
        if self.rodando:
            if self.pedido == "parada":
                return "Parando…", "atencao"
            if self.pausado:
                return "Pausada", "atencao"
            if self.pedido == "pausa":
                return "Pausando…", "atencao"
            return "Executando", "informacao"
        if self.pendencias:
            return "Bloqueada", "erro"
        if self.outra_rodando:
            return "Outra fila rodando", "neutro"
        if not self.linhas:
            return "Sem planilha", "neutro"
        if self.fim and not self.selecionadas():
            return self.fim
        if self.falta_parametro():
            return f"Falta: {self.falta_parametro()}", "atencao"
        if self.selecionadas():
            return "Pronta", "sucesso"
        return "Nenhuma linha marcada", "neutro"

    def grupo(self, linha: LinhaTela) -> str | None:
        return S.categoria(linha.status, self.ficha.ja_feito)

    def contagem_por_grupo(self) -> dict[str, int]:
        return S.contar([ln.status for ln in self.linhas], self.ficha.ja_feito)

    def contagem_da_fila(self) -> dict[str, int]:
        """Quantas em cada grupo na fila atual (o widget e o resumo do fim)."""
        saida = S.contar([], self.ficha.ja_feito)
        for status, n in self.contagem.items():
            grupo = S.categoria(status, self.ficha.ja_feito)
            if grupo:
                saida[grupo] += n
        return saida

    def bloqueia(self, linha: LinhaTela) -> bool:
        return any(p[0] == self.ficha.chave and p[1] == linha.auto for p in self.pendencias)

    def resolvida(self, linha: LinhaTela) -> bool:
        return linha.auto in self.resolvidas and self.grupo(linha) in S.PENDENTES and not self.bloqueia(linha)

    def abertas(self) -> list[LinhaTela]:
        """As Pendências: Erro ou Verificar que ninguém marcou como Resolvido."""
        return [ln for ln in self.linhas if self.grupo(ln) in S.PENDENTES and not self.resolvida(ln)]

    def fazer(self, linha: LinhaTela) -> tuple[str, bool]:
        return S.o_que_fazer(linha.status, linha.resultado, self.bloqueia(linha))

    def atualizar_pendencias(self) -> None:
        """Relê o histórico: qualquer pendência de conferência bloqueia a próxima fila até ser liberada."""
        try:
            self.pendencias = historico.pendencias(self.cfg)
        except Exception:  # noqa: BLE001 - histórico ilegível: a fila não começa sem conferência
            self.pendencias = [("?", "?", "HISTORICO_ILEGIVEL", "")]
        self.resolvidas = historico.resolvidas(self.cfg, self.ficha.chave)
        self._mudou()

    def pendencias_desta(self) -> list[tuple[str, str, str, str]]:
        return [p for p in self.pendencias if p[0] == self.ficha.chave]

    def _mudou(self) -> None:
        """Recalcula o que depende da situação: aviso, filtros, números, lista e rodapé."""
        if not self._montado:
            return
        self._atualizar_faixa()
        self._atualizar_filtros()
        cont = self.contagem_por_grupo()
        for chave, n in self.numeros.items():
            n.definir(cont[chave])
        self._atualizar_rodape()
        ocioso = not self.rodando
        for w in (self.b_exemplo, self.b_trocar, self.aba, *self._botoes_pasta, *self._widgets_param.values()):
            w.setEnabled(ocioso)
        self.b_exemplo.setVisible(not self.linhas)
        self.b_trocar.setText("Trocar" if self.linhas else "Escolher")
        self.mudou.emit(self)

    def _atualizar_faixa(self) -> None:
        if self.rodando:
            if self.pedido == "parada":
                self.faixa.definir("Parando depois do registro atual", "A linha em andamento termina antes.", "atencao")
            elif self.pausado:
                self.faixa.definir("Fila pausada", "Clique em Continuar para seguir da próxima linha.", "atencao")
            elif self.pedido == "pausa":
                self.faixa.definir("Pausando depois do registro atual", "", "atencao")
            elif self.agora:
                self.faixa.definir(f"Linha {self.feitas + 1} de {self.total} · {self.agora}", self.etapa_atual,
                                   "informacao")
            else:
                self.faixa.definir("Preparando a fila", "Abrindo o navegador e o portal.", "informacao")
            return
        if self.pendencias:
            automacao, auto, estado, _ = self.pendencias[0]
            outros = len(self.pendencias) - 1
            mais = f" (e mais {outros})" if outros else ""
            onde = "" if automacao == self.ficha.chave else f" em {automacao.capitalize()}"
            self.faixa.definir(f"Fila bloqueada: confira {auto}{mais}{onde}",
                               f"{S.texto_legivel(estado)}. Confira no portal se foi feito e depois libere a fila.",
                               "erro", "Liberar a fila" if auto != "?" else "")
            return
        confirmar = sum(1 for ln in self.abertas() if ln.status == S.CONFIRMAR_LANCAMENTO)
        if confirmar:
            self.faixa.definir(S.plural(confirmar, "linha", "linhas") + f" em {S.CONFIRMAR_LANCAMENTO}",
                               "Confira no portal e marque como Resolvido.", "destaque")
            return
        self.faixa.definir(*self._mensagem)

    def _no_filtro(self, linha: LinhaTela, chave: str) -> bool:
        if chave == "resolvidas":
            return self.resolvida(linha)
        if chave == "pendencias" and self.resolvida(linha):
            return False
        return S.corresponde(chave, linha.status, self.ficha.ja_feito)

    def _atualizar_filtros(self) -> None:
        for chave, nome in FILTROS:
            n = sum(1 for ln in self.linhas if self._no_filtro(ln, chave))
            b = self.filtros[chave]
            b.setText(f"{nome}   {n}")
            b.setVisible(chave == "todas" or n > 0)
            if not n and chave == self._filtro != "todas":
                self.filtrar("todas")
                return
        self._aplicar_filtro()

    def _atualizar_rodape(self) -> None:
        mom, sel = self.momento(), len(self.selecionadas())
        texto, tom = self.situacao()
        self.estado.setText(texto)
        cor = paleta.TEXTO if tom in ("neutro", "sucesso") else paleta.tom(tom).texto
        self.estado.setStyleSheet(f"font-weight:800;font-size:14px;color:{cor};")
        visiveis = {"antes": (self.b_selecao, self.b_iniciar), "durante": (self.b_pausar, self.b_parar),
                    "depois": (self.b_abrir, self.b_salvar)}[mom]
        for b in (self.b_selecao, self.b_iniciar, self.b_pausar, self.b_parar, self.b_abrir, self.b_salvar):
            b.setVisible(b in visiveis)
        for w in (self.barra, self.pct):
            w.setVisible(mom == "durante")
        abertas = len(self.abertas())
        self.b_pendencias.setText(S.plural(abertas, "pendência", "pendências"))
        self.b_pendencias.setVisible(bool(abertas))
        if mom == "antes":
            self.rodape_texto.setText(f"{S.plural(sel, 'marcada', 'marcadas')} de {len(self.linhas)}"
                                      if self.linhas else "")
            self.b_selecao.setText("Limpar seleção" if sel else "Marcar todas")
            self.b_selecao.setEnabled(any(ln.apta for ln in self.linhas))
            verbo = self.ficha.verbo
            self.b_iniciar.setText(f"{verbo} de {S.plural(sel, 'linha', 'linhas')}" if sel else verbo)
            self.b_iniciar.setEnabled(bool(sel) and self.pode_iniciar())
        elif mom == "durante":
            self.rodape_texto.setText("")
            self.barra.setMaximum(max(self.total, 1))
            self.barra.setValue(self.feitas)
            self.pct.setText(f"{self.feitas} de {self.total}")
            pausa = bool(self.trabalhador and self.trabalhador.controle.pausado)
            self.b_pausar.setText("Continuar" if pausa else "Pausar")
            self.b_pausar.setIcon(icones.icone("iniciar" if pausa else "pausa", paleta.TEXTO, 16))
            self.b_pausar.setEnabled(self.pedido != "parada")
            self.b_parar.setEnabled(self.pedido != "parada")
        else:
            self.rodape_texto.setText(f"às {self.fim_em:%H:%M}" if self.fim_em else "")
            self.b_salvar.setEnabled(bool(self.saida) and Path(self.saida).is_file())

    def pode_iniciar(self) -> bool:
        return not (self.rodando or self.pendencias or self.outra_rodando or self.falta_parametro())

    def bloquear(self, bloqueado: bool) -> None:
        """Outra automação está rodando: esta página só consulta."""
        self.outra_rodando = bloqueado and not self.rodando
        self._mudou()

    # ---------------------------------------------------------------- lista
    def _estado_da_caixa(self, linha: LinhaTela) -> bool | None:
        """Marcada, vazia ou None (sem caixa). Durante a fila ninguém marca nada."""
        if self.rodando:
            return None
        if self._filtro in ("pendencias", "resolvidas"):
            return linha.escolhida
        return linha.marcada if linha.apta else None

    def _clicou(self, i: int, coluna: int) -> None:
        if coluna == COL_CAIXA:
            self.alternar(i)
        elif 2 <= coluna < self.col_situacao and self.ficha.colunas_tabela[coluna - 2][0] in COPIAVEIS:
            it = self.tabela.item(i, coluna)
            QGuiApplication.clipboard().setText(it.text() if it else "")

    def alternar(self, i: int) -> None:
        """Marca ou desmarca a linha `i`, na fila ou nas Pendências conforme o filtro aberto."""
        linha = self.linhas[i]
        estado = self._estado_da_caixa(linha)
        if estado is None:
            return
        if self._filtro in ("pendencias", "resolvidas"):
            linha.escolhida = not estado
        else:
            linha.marcada = not estado
        self._mudou()

    def visiveis(self) -> list[LinhaTela]:
        return [ln for i, ln in enumerate(self.linhas) if not self.tabela.isRowHidden(i)]

    def alternar_todas(self, *_) -> None:
        """Marca ou desmarca as linhas que estão na tela; em Todas, sem busca, são todas as aptas."""
        alvos = [ln for ln in self.visiveis() if self._estado_da_caixa(ln) is not None]
        marcar = not any(self._estado_da_caixa(ln) for ln in alvos)
        for ln in alvos:
            if self._filtro in ("pendencias", "resolvidas"):
                ln.escolhida = marcar
            else:
                ln.marcada = marcar
        self._mudou()

    def filtrar(self, chave: str) -> None:
        """Troca de filtro. O que estava marcado para Repetir ou Resolvido não passa de um filtro para outro."""
        if chave != self._filtro:
            for ln in self.linhas:
                ln.escolhida = False
            self._tipos.clear()
        self._filtro = chave
        self.filtros[chave].setChecked(True)
        self._mudou()

    def filtrar_tipos(self, tipos: set[str]) -> None:
        """Mostra só os tipos marcados em Pendências; o que sair da vista é desmarcado."""
        self._tipos = set(tipos)
        for ln in self.linhas:
            if self._tipos and S.tipo_da_pendencia(ln.status, ln.resultado) not in self._tipos:
                ln.escolhida = False
        self._mudou()

    def _atualizar_barra_de_pendencias(self) -> None:
        em_pendencias, em_resolvidas = self._filtro == "pendencias", self._filtro == "resolvidas"
        self.barra_pendencias.setVisible(em_pendencias or em_resolvidas)
        self.tabela.setColumnHidden(self.col_fazer, not (em_pendencias or em_resolvidas))
        self.tabela.setColumnHidden(COL_FILA, em_pendencias or em_resolvidas)
        cab = self.tabela.horizontalHeaderItem(self.col_fazer)
        if cab is not None:
            cab.setText("Resolvido" if em_resolvidas else "O que fazer")
        if not (em_pendencias or em_resolvidas):
            return
        for w in (self.rotulo_tipo, self.b_tipo, self.b_repetir, self.b_resolver):
            w.setVisible(em_pendencias)
        self.b_desfazer.setVisible(em_resolvidas)
        tipos = Counter(S.tipo_da_pendencia(ln.status, ln.resultado) for ln in self.abertas())
        self._tipos &= set(tipos)
        self.menu_tipo.clear()
        for tipo, n in sorted(tipos.items()):
            acao = self.menu_tipo.addAction(f"{tipo}  ({n})")
            acao.setCheckable(True)
            acao.setChecked(tipo in self._tipos)
            acao.toggled.connect(lambda ligado, t=tipo: self.filtrar_tipos(
                self._tipos | {t} if ligado else self._tipos - {t}))
        nome = "Todos os tipos" if not self._tipos else ", ".join(sorted(self._tipos))
        self.b_tipo.setText("   " + (nome if len(self._tipos) < 2 else f"{len(self._tipos)} tipos"))
        self.b_tipo.setToolTip(nome)
        escolhidas = self.escolhidas()
        self.marcadas_texto.setText(S.plural(len(escolhidas), "marcada", "marcadas") if escolhidas else "")
        repetiveis = [ln for ln in escolhidas if self.fazer(ln)[1]]
        self.b_repetir.setEnabled(bool(repetiveis) and self.pode_iniciar())
        self.b_resolver.setEnabled(any(not self.bloqueia(ln) for ln in escolhidas) and not self.rodando)
        self.b_desfazer.setEnabled(bool(escolhidas) and not self.rodando)

    def _aplicar_filtro(self) -> None:
        self._atualizar_barra_de_pendencias()
        busca = self.busca.text().strip().casefold()
        cols = [j for j, (k, _) in enumerate(self.ficha.colunas_tabela, start=2) if k in IDENTIFICADORES]
        for i, ln in enumerate(self.linhas):
            ok = self._no_filtro(ln, self._filtro)
            if ok and self._filtro == "pendencias" and self._tipos:
                ok = S.tipo_da_pendencia(ln.status, ln.resultado) in self._tipos
            if ok and busca:
                ok = any(busca in self._item(i, j).text().casefold() for j in cols)
            self.tabela.setRowHidden(i, not ok)
            self._pintar(i)
        marcas = [e for ln in self.visiveis() if (e := self._estado_da_caixa(ln)) is not None]
        cab = self.tabela.horizontalHeaderItem(COL_CAIXA)
        if cab is not None:
            estado = "marcada" if marcas and all(marcas) else "parcial" if any(marcas) else "vazia"
            cab.setIcon(QIcon(icones.caixa(estado)) if marcas else QIcon())
        self.tabela.viewport().update()

    def _item(self, linha: int, coluna: int) -> QTableWidgetItem:
        """Célula da lista; `_preencher` cria a linha inteira, então a célula sempre existe."""
        it = self.tabela.item(linha, coluna)
        if it is None:
            raise LookupError(f"Célula ({linha}, {coluna}) vazia na lista")
        return it

    def _pintar(self, i: int) -> None:
        """Escreve na tabela o que a linha `i` tem agora."""
        ln = self.linhas[i]
        if self._filtro == "resolvidas" and ln.auto in self.resolvidas:
            quando, quem, obs = self.resolvidas[ln.auto]
            fazer = " · ".join(x for x in (f"{datetime.fromisoformat(quando):%d/%m %H:%M}", quem, obs) if x)
        else:
            fazer = self.fazer(ln)[0] if self.grupo(ln) in S.PENDENTES else ""
        for coluna, texto, dica in ((self.col_situacao, S.rotulo_da_situacao(ln.status), ln.detalhe or ln.status),
                                    (self.col_resultado, S.mensagem_legivel(ln.resultado), ln.resultado),
                                    (self.col_fazer, fazer, fazer)):
            it = self._item(i, coluna)
            if it.text() != texto:
                it.setText(texto)
            it.setToolTip(dica)

    def linha_ativa(self) -> int | None:
        return next((i for i, ln in enumerate(self.linhas) if ln.ativa), None)

    def focar_busca(self) -> None:
        self.busca.setFocus()
        self.busca.selectAll()

    def buscar(self, texto: str) -> None:
        """Mostra só a linha procurada (o "Ver" da Visão Geral usa isto)."""
        alvo = next((ln for ln in self.linhas if ln.auto == texto), None)
        self.filtrar("pendencias" if alvo in self.abertas() else "todas")
        self.busca.setText(texto)

    # ---------------------------------------------------------------- planilha
    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(".xlsx") for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        for u in e.mimeData().urls():
            if u.toLocalFile().lower().endswith(".xlsx"):
                self.abrir_planilha(u.toLocalFile())
                break

    def trocar_planilha(self, *_) -> None:
        """Ctrl+O e o botão da planilha: nunca durante a fila."""
        if self.rodando:
            return
        arq, _filtro = QFileDialog.getOpenFileName(self, "Planilha", str(Path.cwd()), "Planilhas (*.xlsx)")
        if arq:
            self.abrir_planilha(arq)

    def abrir_planilha(self, caminho: str) -> None:
        """Abre o arquivo escolhido. Se ele já foi usado numa fila, pergunta se é para continuar pela cópia."""
        if self.rodando:
            return
        anterior = historico.copia_anterior(self.cfg, self.ficha.chave, Path(caminho))
        if anterior:
            quando, copia = anterior
            r = self.perguntar(self, "Esta planilha já foi usada",
                               f"Uma fila começou com ela em {quando:%d/%m/%Y às %H:%M}, e os resultados estão em "
                               f"{copia.name}.\n\nContinuar pela cópia mostra o que já foi feito e o que falta.",
                               (("continuar", "Continuar pela cópia"), ("mesma", "Usar esta mesmo assim"),
                                (CANCELAR, "Cancelar")), padrao="continuar", primario="continuar")
            if r.botao == CANCELAR:
                return
            if r.botao == "continuar":
                caminho = str(copia)
        self.caminho.setText(caminho)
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
                w.setCurrentIndex(max(w.findData(valor), 0))
            elif isinstance(w, QLineEdit):
                w.setText(valor)
        self.caminho.setText(str(planilha))
        self.carregar()

    def carregar(self, trocou_aba: bool = False) -> None:
        if self.rodando or not self.caminho.text().strip():
            return
        caminho = Path(self.caminho.text().strip())
        try:
            if not caminho.is_file():
                raise FileNotFoundError(f"arquivo não encontrado ({caminho.name})")
            leitura = ler_planilha(caminho, self.ficha.perfil, self.aba.currentText() if trocou_aba else None)
        except Exception as exc:  # noqa: BLE001 - o motivo vai para a tela
            self._limpar()
            self.nome_planilha.setText(caminho.name)
            self._mensagem = ("A planilha não pôde ser lida", S.mensagem_legivel(str(exc)), "erro")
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

    def _limpar(self) -> None:
        self.tabela.setRowCount(0)
        self.linhas.clear()
        self.por_numero.clear()
        self.contagem.clear()
        self.total = self.feitas = 0
        self.saida = ""
        self.fim = self.fim_em = None
        self._tipos.clear()

    @property
    def pronta(self) -> str:
        return f"Pronta para {S.VERBO_PRONTA.get(self.ficha.chave, 'processar')}"

    def _preencher(self, leitura) -> None:
        self._limpar()
        for ln in leitura.linhas:
            tela = LinhaTela(ln, self.pronta if ln.apta else (ln.anterior or ln.status),
                             ln.resultado_anterior or ln.motivo, ln.detalhe_anterior, marcada=ln.apta)
            if ln.anterior and self.grupo(tela) is None:   # Status que o aplicativo não escreve: não adivinhar
                tela.detalhe = f"Status escrito na planilha: {ln.anterior}"
                tela.status = "Verificar"
            self.por_numero[ln.linha] = len(self.linhas)
            self.linhas.append(tela)
        self.tabela.setRowCount(len(self.linhas))
        for i, linha in enumerate(self.linhas):
            for j in range(self.tabela.columnCount()):
                self.tabela.setItem(i, j, QTableWidgetItem())
            for j, (chave, _) in enumerate(self.ficha.colunas_tabela, start=2):
                self._item(i, j).setText(S.texto_da_celula(chave, linha.origem.dados.get(chave)))
        self.lida_em = datetime.now()
        cont = self.contagem_por_grupo()
        partes = [S.plural(cont["prontas"], "pronta", "prontas")]
        if cont["manuais"]:
            partes.append(S.plural(cont["manuais"], "manual", "manuais"))
        outras = len(self.linhas) - cont["prontas"] - cont["manuais"]
        if outras:
            partes.append(f"{outras} com resultado anterior")
        self._mensagem = (f"{S.plural(len(self.linhas), 'linha', 'linhas')}: {', '.join(partes)}",
                          "A planilha original não é alterada: os resultados vão para uma cópia.", "neutro")
        self.filtrar("todas")

    # ---------------------------------------------------------------- execução
    def parametros(self) -> dict[str, str]:
        saida = {}
        for chave, w in self._widgets_param.items():
            if isinstance(w, QComboBox):
                saida[chave] = w.currentData() or ""
            elif isinstance(w, QLineEdit):
                saida[chave] = w.text().strip()
        return saida

    def marcadas(self) -> list[LinhaTela]:
        return [ln for ln in self.linhas if ln.apta and ln.marcada]

    def selecionadas(self) -> set[int]:
        """Números das linhas da planilha marcadas para a fila."""
        return {ln.origem.linha for ln in self.marcadas()}

    def escolhidas(self) -> list[LinhaTela]:
        """Linhas marcadas em Pendências ou Resolvidas."""
        return [ln for ln in self.linhas if ln.escolhida and self._no_filtro(ln, self._filtro)]

    def texto_da_confirmacao(self, linhas: list[LinhaTela]) -> str:
        """O que a pessoa confere antes de começar: arquivo, parâmetro, primeiros Autos, soma e o que não aparece."""
        autos = ", ".join(ln.auto for ln in linhas[:AUTOS_NA_CONFIRMACAO])
        resto = len(linhas) - AUTOS_NA_CONFIRMACAO
        partes = [f"Planilha: {Path(self.caminho.text()).name}",
                  *[f"{p.rotulo}: {self.parametros()[p.chave]}" for p in self.ficha.parametros if p.tipo == "lista"],
                  f"Primeiras: {autos}" + (f" e mais {resto}" if resto > 0 else "")]
        if self.ficha.chave == "DESPESA":
            soma = sum((Decimal(ln.origem.dados["valor_txt"].replace(".", "").replace(",", ".")) for ln in linhas),
                       Decimal(0))
            partes.append(f"Soma: {S.texto_da_celula('valor', soma)}")
        escondidas = len([ln for ln in linhas if self.tabela.isRowHidden(self.por_numero[ln.origem.linha])])
        if escondidas:
            verbo = S.plural(escondidas, "linha marcada não aparece", "linhas marcadas não aparecem")
            partes.append(f"Atenção: {verbo} na tela por causa do filtro ou da busca.")
        return "\n".join(partes)

    def iniciar(self, *_) -> None:
        self._comecar(self.marcadas(), repeticao=False)

    def repetir(self, *_) -> None:
        """Roda de novo só as escolhidas que podem ser repetidas; as outras linhas ficam como estão."""
        self._comecar([ln for ln in self.escolhidas() if self.fazer(ln)[1]], repeticao=True)

    def _comecar(self, linhas: list[LinhaTela], repeticao: bool) -> None:
        if self.rodando or self.outra_rodando or not linhas:
            return
        erros = self.ficha.validar_parametros(self.parametros())
        if erros:
            dialogos.avisar(self, "Falta escolher", "\n".join(erros))
            return
        self.atualizar_pendencias()
        if self.pendencias:   # o controlador também bloqueia; aqui a tela só evita o clique inútil
            return
        n = S.plural(len(linhas), "linha", "linhas")
        titulo = f"Repetir {n}?" if repeticao else f"{self.ficha.verbo} de {n}?"
        texto = self.texto_da_confirmacao(linhas)
        fora = len(self.escolhidas()) - len(linhas) if repeticao else 0
        if fora:
            texto += "\nFica de fora, porque não pode ser repetida: " + S.plural(fora, "marcada", "marcadas") + "."
        verbo = "Repetir" if repeticao else "Iniciar"
        if self.perguntar(self, titulo, texto, ((CANCELAR, "Cancelar"), ("sim", verbo)),
                          primario="sim").botao != "sim":
            return
        # a fila continua da última cópia, para o resultado das filas anteriores não se perder
        fonte = Path(self.saida) if self.saida and Path(self.saida).is_file() else Path(self.caminho.text())
        numeros_ = {ln.origem.linha for ln in linhas}
        esperadas = {ln.origem.linha: ln.origem.assinatura(self.ficha.perfil.coluna_resultado) for ln in linhas}
        self._entrar_na_fila(linhas)
        t = Trabalhador(self.ficha, fonte, self.cfg, self.parametros(), self.aba.currentText() or None, numeros_, self,
                        repetir=numeros_ if repeticao else None, esperadas=esperadas)
        t.evento.connect(self._ao_evento)
        t.falhou.connect(self._ao_falhar)
        t.finished.connect(self._ao_terminar)
        self.trabalhador = t
        self.filtrar("todas")
        self.iniciou.emit(self)
        t.start()

    def _entrar_na_fila(self, linhas: list[LinhaTela]) -> None:
        self.contagem.clear()
        self.feitas, self.total = 0, len(linhas)
        self.agora = self.etapa_atual = self.pedido = self.falha = ""
        self.pausado, self.fim, self.fim_em = False, None, None
        for ln in linhas:
            ln.entrar_na_fila()

    def alternar_pausa(self, *_) -> None:
        """Pede a pausa (ou a retomada). A pausa só vale entre dois registros: o controlador atende lá."""
        if self.trabalhador and self.pedido != "parada":
            c = self.trabalhador.controle
            c.continuar() if c.pausado else c.pausar()
            self.pedido = "pausa" if c.pausado else ""
            if not c.pausado:
                self.pausado = False
            self.evento.emit(self, Evento("pausa_pedida" if c.pausado else "retomada_pedida"))
            self._mudou()

    def pausar(self) -> None:
        if self.trabalhador and not self.trabalhador.controle.pausado:
            self.alternar_pausa()

    def continuar(self) -> None:
        if self.trabalhador and self.trabalhador.controle.pausado:
            self.alternar_pausa()

    def parar(self, *_) -> None:
        """Pede a parada: a linha em andamento termina e a fila acaba antes da próxima."""
        if self.trabalhador and self.pedido != "parada":
            self.trabalhador.controle.parar()
            self.pedido = "parada"
            self.evento.emit(self, Evento("parada_pedida"))
            self._mudou()

    def _ao_falhar(self, msg: str) -> None:
        self.falha = S.mensagem_legivel(msg)
        if self.feitas:
            self.fim, self.fim_em = (S.INTERROMPIDA, "erro"), datetime.now()
        self._mensagem = ("A fila não terminou" if self.feitas else "A fila não começou", self.falha, "erro")

    def _ao_terminar(self) -> None:
        self.trabalhador = None
        for ln in self.linhas:
            if self.grupo(ln) in ("fila", "andamento"):   # parada ou falha antes da vez dela: não rodou
                ln.sair_da_fila()
            ln.marcada = ln.escolhida = ln.ativa = False
            ln.antes = None
        self.pedido, self.pausado, self.agora, self.etapa_atual = "", False, "", ""
        self.atualizar_pendencias()
        self.terminou.emit(self)

    def resumo_fim(self) -> str:
        """"N concluídas · M erros" (+ verificar e já feitas), o mesmo texto do widget."""
        c = self.contagem_da_fila()
        return S.resumo(c["concluidas"], c["erros"], c["conferir"], c["ja"], self.ficha.ja_feito)

    def _ao_evento(self, e: Evento) -> None:
        d = e.dados
        i = self.por_numero.get(d.get("linha", -1))
        if e.tipo == "inicio":
            self.total, self.saida = d["total"], d["saida"]
        elif e.tipo == "linha_inicio":
            self.agora, self.etapa_atual = d["auto"], ""
            if i is not None:
                self.linhas[i].status = S.EM_ANDAMENTO.get(self.ficha.chave, "Processando…")
                self.linhas[i].ativa = True
                self.tabela.scrollToItem(self._item(i, COL_FILA))
        elif e.tipo == "etapa":
            self.agora, self.etapa_atual = d["auto"], S.nome_etapa(d["etapa"])
        elif e.tipo == "linha_fim":
            if i is not None:
                ln = self.linhas[i]
                ln.ativa, ln.status = False, d["status"]
                ln.resultado, ln.detalhe = d["resultado"] or "", d.get("detalhe") or ""
            self.feitas += 1
            self.contagem[d["status"]] = self.contagem.get(d["status"], 0) + 1
            self.agora = self.etapa_atual = ""
        elif e.tipo == "pausado":
            self.pausado = True
        elif e.tipo == "retomado":
            self.pausado, self.pedido = False, ""
        elif e.tipo == "fim":
            self._ao_fim(d["resumo"])
        self._mudou()
        self.evento.emit(self, e)

    def _ao_fim(self, r) -> None:
        lote = r.lote
        motivo = lote.motivo if lote else "FILA_CONCLUIDA"
        self.fim, self.fim_em = S.fim_da_fila(motivo, bool(lote and lote.interrompido)), datetime.now()
        self.saida = r.planilha
        titulo = S.texto_legivel(motivo)
        if self.fim[0] == S.INTERROMPIDA:
            titulo = f"Fila interrompida: {titulo[:1].lower()}{titulo[1:]}"
        texto = f"{self.resumo_fim()} em {r.duracao_s:.0f} s."
        if lote and lote.detalhe:
            texto = f"{S.mensagem_legivel(lote.detalhe)} {texto}"
        self._mensagem = (titulo, texto, self.fim[1])

    # ---------------------------------------------------------------- Resolvido, Desfazer e Liberar a fila
    def resolver(self, *_) -> None:
        """Tira das Pendências o que a pessoa resolveu por fora. Não muda a planilha nem as tentativas."""
        linhas = [ln for ln in self.escolhidas() if not self.bloqueia(ln)]
        if self.rodando or not linhas:
            return
        r = self.perguntar(self, f"Marcar {S.plural(len(linhas), 'linha', 'linhas')} como Resolvido?",
                           "Sai das Pendências só neste computador. A planilha e o histórico não mudam, e dá para "
                           "desfazer no filtro Resolvidas.", ((CANCELAR, "Cancelar"), ("sim", "Resolvido")),
                           padrao="sim", primario="sim", observacao="Observação (opcional)")
        if r.botao == "sim":
            historico.resolver(self.cfg, self.ficha.chave, [ln.auto for ln in linhas], r.observacao)
            self._depois_de_marcar(linhas)

    def desfazer(self, *_) -> None:
        linhas = self.escolhidas()
        if linhas and not self.rodando:
            historico.desfazer(self.cfg, self.ficha.chave, [ln.auto for ln in linhas])
            self._depois_de_marcar(linhas)

    def _depois_de_marcar(self, linhas: list[LinhaTela]) -> None:
        for ln in linhas:
            ln.escolhida = False
        self.atualizar_pendencias()

    def liberar_fila(self) -> None:
        """Registra a conferência, no portal, do Auto que bloqueia a fila. A tentativa fica no histórico."""
        if self.rodando or not self.pendencias:
            return
        automacao, auto, estado, resultado = self.pendencias[0]
        r = self.perguntar(self, f"Liberar a fila depois de conferir {auto}?",
                           f"{automacao.capitalize()} · {S.texto_legivel(estado)}\n"
                           f"{S.mensagem_legivel(resultado or '')}\n\n"
                           "Confira no portal se o trabalho foi feito e escreva o que viu.",
                           ((CANCELAR, "Cancelar"), ("sim", "Conferi, liberar")), primario="sim",
                           observacao="O que foi conferido no portal", obrigatoria=True)
        if r.botao == "sim" and r.observacao:
            historico.liberar(self.cfg, f"{automacao}|{auto}", r.observacao)
            self.atualizar_pendencias()
