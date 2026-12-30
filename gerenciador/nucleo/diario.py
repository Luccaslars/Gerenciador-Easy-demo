"""Histórico de execução em SQLite: auditoria de cada tentativa e bloqueio de pendências.

O histórico serve para auditoria e recuperação, não para proibir para sempre que um Auto
rode de novo. Quem impede fazer a mesma coisa duas vezes é a PESQUISA de cada automação
("Já faturado", "Já cadastrada", "Já lançada"). Assim uma planilha corrigida pode ser rodada
de novo sem apagar histórico, e a tentativa anterior fica guardada na tabela `eventos`.

A chave é `AUTOMACAO|AUTO`: o Faturamento e a Despesa do mesmo Auto não se misturam. Já a
pendência de qualquer automação bloqueia todas: não dá para começar outra fila com um
registro em estado desconhecido.

Estados:

    EM_ANDAMENTO ............ gravado ANTES de começar a linha. Se o processo cair no meio,
                              nenhuma fila nova começa sem conferência.
    RESULTADO_PENDENTE ...... a linha rodou mas o resultado não foi gravado na planilha.
    RECUPERACAO_PENDENTE .... estado incerto: a fila parou e exige conferência humana.
    CONCLUIDO / ERRO_REGISTRADO / RECUPERACAO_CONFIRMADA
                              tentativa terminada e gravada: pode rodar de novo, e a nova
                              tentativa sempre recomeça pela pesquisa.
"""
from __future__ import annotations

import getpass
import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path

from .fluxo import ResultadoLinha

BLOQUEIA_FILA = ("EM_ANDAMENTO", "RESULTADO_PENDENTE", "RECUPERACAO_PENDENTE")
TERMINADAS_COM_SUCESSO = ("PROCESSAR", "JA_FEITO", "VERIFICAR", "CONFIRMAR_LANCAMENTO")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS registros (
    chave TEXT PRIMARY KEY, automacao TEXT NOT NULL, auto TEXT NOT NULL, estado TEXT NOT NULL,
    resultado TEXT, atualizado_em TEXT NOT NULL, tentativas INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT, execucao TEXT NOT NULL, chave TEXT NOT NULL, estado TEXT NOT NULL,
    situacao TEXT, resultado TEXT, etapas TEXT, registrado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS filas (
    execucao TEXT NOT NULL, automacao TEXT NOT NULL, planilha TEXT NOT NULL, sha256 TEXT NOT NULL,
    saida TEXT NOT NULL, iniciada_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS resolvidas (
    chave TEXT PRIMARY KEY, resolvida_em TEXT NOT NULL, usuario TEXT NOT NULL, observacao TEXT NOT NULL
);
"""


def sha256(arquivo: Path) -> str:
    return hashlib.sha256(Path(arquivo).read_bytes()).hexdigest()


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def chave(automacao: str, auto: str) -> str:
    return f"{automacao.upper()}|{auto.upper()}"


class Diario:
    def __init__(self, caminho: Path, automacao: str = "", execucao: str = ""):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(caminho, check_same_thread=False)
        self.conn.executescript(ESQUEMA)
        self.automacao = automacao
        self.execucao = execucao or datetime.now().strftime("%Y%m%d_%H%M%S")

    def _chave(self, auto: str) -> str:
        return auto if "|" in auto else chave(self.automacao, auto)

    def estado(self, auto: str) -> str | None:
        linha = self.conn.execute("SELECT estado FROM registros WHERE chave = ?", (self._chave(auto),)).fetchone()
        return linha[0] if linha else None

    def pode_repetir(self, auto: str) -> bool:
        return self.estado(auto) not in BLOQUEIA_FILA

    def pendencias(self) -> list[tuple[str, str, str, str]]:
        """Pendências de qualquer automação: (automação, auto, estado, resultado)."""
        marcas = ",".join("?" * len(BLOQUEIA_FILA))
        return self.conn.execute(f"SELECT automacao, auto, estado, resultado FROM registros WHERE estado IN ({marcas})"
                                 " ORDER BY atualizado_em", BLOQUEIA_FILA).fetchall()

    def _gravar(self, auto: str, estado: str, resultado: str = "", situacao: str = "", etapas: str = "") -> None:
        k = self._chave(auto)
        automacao, auto_puro = k.split("|", 1)
        with self.conn:
            self.conn.execute(
                "INSERT INTO registros (chave, automacao, auto, estado, resultado, atualizado_em, tentativas)"
                " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(chave) DO UPDATE SET estado = excluded.estado,"
                " resultado = excluded.resultado, atualizado_em = excluded.atualizado_em,"
                " tentativas = registros.tentativas + (excluded.estado = 'EM_ANDAMENTO')",
                (k, automacao, auto_puro, estado, resultado, _agora(), int(estado == "EM_ANDAMENTO")))
            self.conn.execute(
                "INSERT INTO eventos (execucao, chave, estado, situacao, resultado, etapas, registrado_em)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)", (self.execucao, k, estado, situacao, resultado, etapas, _agora()))

    def iniciar(self, auto: str) -> None:
        if not self.pode_repetir(auto):
            raise RuntimeError(f"{auto} tem uma tentativa sem confirmação: conferir antes de repetir.")
        with self.conn:   # rodou de novo: se continuar com problema, volta às Pendências
            self.conn.execute("DELETE FROM resolvidas WHERE chave = ?", (self._chave(auto),))
        self._gravar(auto, "EM_ANDAMENTO")

    # ------------------------------------------------------------------ filas e linhas resolvidas
    def registrar_fila(self, planilha: Path, saida: Path) -> None:
        """Guarda de qual arquivo saiu cada cópia: é o que permite avisar "esta planilha já foi usada"."""
        with self.conn:
            self.conn.execute("INSERT INTO filas VALUES (?, ?, ?, ?, ?, ?)",
                              (self.execucao, self.automacao, str(planilha), sha256(planilha),
                               str(Path(saida).resolve()), _agora()))

    def resolver(self, auto: str, observacao: str = "") -> None:
        """A pessoa resolveu a linha por fora: sai das Pendências. Não muda a planilha nem o estado do registro."""
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO resolvidas VALUES (?, ?, ?, ?)",
                              (self._chave(auto), _agora(), getpass.getuser(), observacao.strip()))

    def desfazer_resolvida(self, auto: str) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM resolvidas WHERE chave = ?", (self._chave(auto),))

    def concluir(self, r: ResultadoLinha) -> str:
        if not r.resultado_registrado:
            estado = "RESULTADO_PENDENTE"
        elif r.interromper_lote and r.motivo_interrupcao not in ("PARADA_SOLICITADA",):
            estado = "RECUPERACAO_PENDENTE"
        elif r.situacao in TERMINADAS_COM_SUCESSO:
            estado = "CONCLUIDO"
        else:
            estado = "ERRO_REGISTRADO"
        self._gravar(r.auto, estado, r.resultado_planilha, r.situacao, " > ".join(r.etapas))
        return estado

    def confirmar_recuperacao(self, auto: str, observacao: str) -> list[str]:
        """Registra a conferência humana de um Auto pendente (em qualquer automação, ou na indicada)."""
        if "|" in auto:
            alvos = [auto.upper()]
        else:
            marcas = ",".join("?" * len(BLOQUEIA_FILA))
            alvos = [k for (k,) in self.conn.execute(
                f"SELECT chave FROM registros WHERE auto = ? AND estado IN ({marcas})", (auto.upper(), *BLOQUEIA_FILA))]
        feitos = []
        for k in alvos:
            if self.estado(k) in BLOQUEIA_FILA:
                self._gravar(k, "RECUPERACAO_CONFIRMADA", f"Conferido: {observacao}")
                feitos.append(k)
        return feitos

    def historico(self, limite: int = 200) -> list[tuple]:
        return self.conn.execute("SELECT registrado_em, chave, estado, situacao, resultado FROM eventos"
                                 " ORDER BY id DESC LIMIT ?", (limite,)).fetchall()

    def fechar(self) -> None:
        self.conn.close()
