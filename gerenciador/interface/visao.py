"""Visão Geral: um cartão por automação, "Precisa de atenção" e "Execuções recentes". Só lê; não altera nada."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLayout, QProgressBar, QPushButton, QVBoxLayout, QWidget

from ..nucleo.config import Config
from . import historico, icones, paleta
from . import situacao as S
from .componentes import Selo, cartao, dois_textos, icone_cartao, item_lista, rotulo
from .pagina import PaginaAutomacao

LIMITE_ATENCAO = 6


def _limpar(lay: QLayout) -> None:
    while lay.count():
        item = lay.takeAt(0)
        if item is None:
            break
        w, sub_layout = item.widget(), item.layout()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif sub_layout is not None:
            _limpar(sub_layout)


class CartaoAutomacao(QWidget):
    """Situação, números da sessão, progresso, etapa atual, bloqueio, arquivo e "Abrir" de uma automação."""

    def __init__(self, pagina: PaginaAutomacao, abrir) -> None:
        super().__init__()
        self.pagina = pagina
        c = cartao()
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        fora.addWidget(c)
        lay = QVBoxLayout(c)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)
        topo = QHBoxLayout()
        topo.setSpacing(12)
        topo.addWidget(icone_cartao(icones.ICONE_DA_AUTOMACAO.get(pagina.ficha.chave, "documento"), 36))
        nome = rotulo(pagina.ficha.nome)
        nome.setStyleSheet("font-size:18px;font-weight:800;")
        topo.addWidget(nome, 1)
        self.selo = Selo()
        topo.addWidget(self.selo, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(topo)
        self.numeros = QHBoxLayout()
        self.numeros.setSpacing(26)
        lay.addLayout(self.numeros)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        lay.addWidget(self.barra)
        self.linha_extra = rotulo("", "suave", True)
        lay.addWidget(self.linha_extra)
        lay.addStretch(1)
        base = QHBoxLayout()
        self.arquivo = rotulo("", "suave", True)
        self.b_abrir = QPushButton("Abrir")
        self.b_abrir.clicked.connect(abrir)
        base.addWidget(self.arquivo, 1)
        base.addWidget(self.b_abrir)
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background:{paleta.SEPARADOR};border:none;")
        lay.addWidget(sep)
        lay.addLayout(base)

    def _numero(self, valor: int, rotulo_texto: str, tom: str | None) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        n = rotulo(str(valor), "numero")
        n.setStyleSheet(f"color:{paleta.tom(tom).forte if tom else paleta.TEXTO};")
        v.addWidget(n)
        v.addWidget(rotulo(rotulo_texto, "rotulo-numero"))
        self.numeros.addWidget(w)

    def atualizar(self) -> None:
        p = self.pagina
        self.selo.definir(*p.situacao())
        _limpar(self.numeros)
        if p.rodando or p.fim:
            self._numero(p.contagem.get("Concluída", 0), "concluídas", "sucesso")
            self._numero(p.erros_da_fila(), "erros", "erro")
            self._numero(p.conferir_da_fila(), "a conferir", "atencao")
            self._numero(max(p.total - p.feitas, 0), "restantes", "informacao")
            self.barra.setMaximum(max(p.total, 1))
            self.barra.setValue(p.feitas)
            self.barra.setVisible(True)
        else:
            if p.tabela.rowCount():
                self._numero(len(p._aptas()), "aptas", None)
                self._numero(len(p.selecionadas()), "selecionadas", None)
            self.barra.setVisible(False)
        self.numeros.addStretch(1)
        extra = ""
        if p.pendencias_desta():
            extra = "Bloqueio: " + ", ".join(f"{auto} ({S.texto_legivel(e).lower()})"
                                             for _, auto, e, _ in p.pendencias_desta()[:2])
        elif p.rodando:
            agora = f"Agora: {p.agora}" if p.agora else "Preparando a fila…"
            extra = " · ".join(x for x in (agora, p.etapa_atual) if x)
        else:
            extra = " · ".join(f"{q.rotulo}: {v}" for q in p.ficha.parametros if q.tipo == "lista"
                               for v in [p.parametros().get(q.chave, "")] if v)
        self.linha_extra.setText(extra)
        self.linha_extra.setVisible(bool(extra))
        nome = p.caminho.text().rsplit("/", 1)[-1].rsplit("\\", 1)[-1] if p.tabela.rowCount() else ""
        if not nome:
            self.arquivo.setText("Nenhuma planilha escolhida.")
        elif p.rodando:
            self.arquivo.setText(f"{nome} · {p.feitas} de {p.total} · em andamento")
        elif p.fim and p.fim_em:
            self.arquivo.setText(f"{nome} · {p.feitas} de {p.total} · encerrada às {p.fim_em:%H:%M}")
        else:
            self.arquivo.setText(f"{nome} · lida às {p.lida_em:%H:%M}" if p.lida_em else nome)


class VisaoGeral(QWidget):
    def __init__(self, cfg: Config, paginas: list[PaginaAutomacao], ir_para_pagina) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.cfg, self.paginas, self._ir = cfg, paginas, ir_para_pagina
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(30, 24, 30, 20)
        raiz.setSpacing(16)
        raiz.addWidget(rotulo("Visão Geral", "titulo"))
        sub = rotulo("Situação das automações nesta sessão e o que precisa de atenção.", "suave")
        raiz.addWidget(sub)
        grade = QGridLayout()
        grade.setSpacing(16)
        self.cartoes = [CartaoAutomacao(p, lambda _=False, p=p: self._ir(p)) for p in paginas]
        for k, c in enumerate(self.cartoes):
            grade.addWidget(c, k // 3, k % 3)
        raiz.addLayout(grade)

        baixo = QHBoxLayout()
        baixo.setSpacing(16)
        c_at, self.lista_atencao = self._cartao_lista("Precisa de atenção")
        c_ex, self.lista_execucoes = self._cartao_lista("Execuções recentes")
        baixo.addWidget(c_at, 4)
        baixo.addWidget(c_ex, 3)
        raiz.addLayout(baixo)
        raiz.addStretch(1)
        self.atualizar()

    @staticmethod
    def _cartao_lista(titulo: str):
        c = cartao()
        lay = QVBoxLayout(c)
        lay.setContentsMargins(18, 14, 18, 12)
        lay.setSpacing(0)
        t = rotulo(titulo, "secao")
        t.setContentsMargins(0, 0, 0, 8)
        lay.addWidget(t)
        lista = QVBoxLayout()
        lista.setSpacing(0)
        lay.addLayout(lista)
        lay.addStretch(1)
        return c, lista

    def _nome(self, chave: str) -> str:
        return next((p.ficha.nome for p in self.paginas if p.ficha.chave == chave), chave.capitalize())

    def ocorrencias(self) -> list[tuple[str, str, str, str, PaginaAutomacao | None]]:
        """(selo, tom, "Automação · AUTO", detalhe, página) — bloqueios do histórico primeiro, depois a sessão."""
        saida = []
        pend = self.paginas[0].pendencias if self.paginas else historico.pendencias(self.cfg)
        for automacao, auto, estado, resultado in pend:
            pagina = next((p for p in self.paginas if p.ficha.chave == automacao), None)
            detalhe = " · ".join(x for x in (S.texto_legivel(estado), S.mensagem_legivel(resultado or "")) if x)
            saida.append(("Bloqueio", "erro", f"{self._nome(automacao)} · {auto}", detalhe, pagina))
        for p in self.paginas:
            for selo, tom, auto, resultado in p.atencao():
                saida.append((selo, tom, f"{p.ficha.nome} · {auto}", resultado, p))
        return saida

    def atualizar(self) -> None:
        for c in self.cartoes:
            c.atualizar()
        _limpar(self.lista_atencao)
        ocorrencias = self.ocorrencias()
        if not ocorrencias:
            self.lista_atencao.addWidget(rotulo("Nada precisa de atenção agora.", "suave"))
        for k, (selo, tom, titulo, detalhe, pagina) in enumerate(ocorrencias[:LIMITE_ATENCAO]):
            esquerda = QWidget()
            h = QHBoxLayout(esquerda)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(12)
            h.addWidget(Selo(selo, tom), 0, Qt.AlignmentFlag.AlignVCenter)
            h.addWidget(dois_textos(titulo, detalhe), 1)
            ver = None
            if pagina is not None:
                ver = QPushButton("Ver")
                auto = titulo.split(" · ", 1)[1]
                ver.clicked.connect(lambda _=False, p=pagina, a=auto: self._ir(p, a))
            self.lista_atencao.addWidget(item_lista(esquerda, ver, primeiro=k == 0))
        if len(ocorrencias) > LIMITE_ATENCAO:
            self.lista_atencao.addWidget(rotulo(f"e mais {len(ocorrencias) - LIMITE_ATENCAO}…", "suave"))

        _limpar(self.lista_execucoes)
        execs = historico.execucoes(self.cfg, 5, {p.ficha.chave: p.ficha.status() for p in self.paginas})
        if not execs:
            self.lista_execucoes.addWidget(rotulo("Nenhuma fila registrada ainda.", "suave"))
        for k, e in enumerate(execs):
            numeros = S.plural(e["concluidas"], "concluída", "concluídas")
            if e["erros"]:
                numeros += ", " + S.plural(e["erros"], "erro", "erros")
            if e.get("conferir"):
                numeros += f", {e['conferir']} {S.ROTULO_A_CONFERIR.lower()}"
            texto = dois_textos(f"{self._nome(e['automacao'])} · {S.plural(e['linhas'], 'linha', 'linhas')}",
                                f"{historico.quando(e['inicio'], e['fim'])} · {numeros}")
            link = QPushButton("Resultados")
            link.setObjectName("link")
            link.setIcon(icones.icone("abrir", paleta.AZUL_ESCURO, 16))
            link.setToolTip("Abrir a pasta das cópias de resultado")
            link.clicked.connect(self._abrir_resultados)
            self.lista_execucoes.addWidget(item_lista(texto, link, primeiro=k == 0))

    def _abrir_resultados(self) -> None:
        from .util import abrir_pasta
        abrir_pasta(self.cfg.pasta_resultados)
