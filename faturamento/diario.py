"""Diário de execução em SQLite: auditoria de cada tentativa e bloqueio de pendências.

O diário serve para auditoria e recuperação, não para proibir para sempre que um Auto
rode de novo. Quem impede faturar duas vezes é a PESQUISA: ela devolve "Já Faturado"
quando o sistema já tem a fatura. Assim uma planilha corrigida pode ser rodada de novo
sem apagar histórico, e a tentativa anterior fica guardada na tabela `eventos`.

Estados de um Auto:

    EM_ANDAMENTO ............ gravado ANTES de começar a linha. Se o processo cair no meio,
                              o Auto fica marcado e ninguém o repete sem conferir.
    RESULTADO_PENDENTE ...... a linha rodou mas o resultado não foi gravado na planilha.
    RECUPERACAO_PENDENTE .... estado incerto: a fila parou e exige conferência humana.
    CONCLUIDO / JA_FATURADO / ERRO_REGISTRADO / RECUPERACAO_CONFIRMADA
                              tentativa terminada e gravada: pode rodar de novo, e a nova
                              tentativa sempre recomeça pela pesquisa.

Enquanto houver EM_ANDAMENTO, RESULTADO_PENDENTE ou RECUPERACAO_PENDENTE, nenhuma
nova fila começa e aquele Auto não roda.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from .fluxo import ResultadoLinha

BLOQUEIA_FILA = {"EM_ANDAMENTO", "RESULTADO_PENDENTE", "RECUPERACAO_PENDENTE"}
BLOQUEIA_AUTO = BLOQUEIA_FILA

ESQUEMA = """
CREATE TABLE IF NOT EXISTS autos (
    auto TEXT PRIMARY KEY, estado TEXT NOT NULL, resultado TEXT, atualizado_em TEXT NOT NULL,
    tentativas INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT, execucao TEXT NOT NULL, auto TEXT NOT NULL, estado TEXT NOT NULL,
    situacao TEXT, resultado TEXT, etapas TEXT, registrado_em TEXT NOT NULL
);
"""


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Diario:
    def __init__(self, caminho: Path, execucao: str = ""):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(caminho)
        self.conn.executescript(ESQUEMA)
        self.execucao = execucao or datetime.now().strftime("%Y%m%d_%H%M%S")

    def estado(self, auto: str) -> str | None:
        linha = self.conn.execute("SELECT estado FROM autos WHERE auto = ?", (auto,)).fetchone()
        return linha[0] if linha else None

    def pode_repetir(self, auto: str) -> bool:
        return self.estado(auto) not in BLOQUEIA_AUTO

    def pendencias(self) -> list[tuple[str, str, str]]:
        marcas = ",".join("?" * len(BLOQUEIA_FILA))
        return self.conn.execute(f"SELECT auto, estado, resultado FROM autos WHERE estado IN ({marcas})",
                                 tuple(BLOQUEIA_FILA)).fetchall()

    def _gravar(self, auto: str, estado: str, resultado: str = "", situacao: str = "", etapas: str = "") -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO autos (auto, estado, resultado, atualizado_em, tentativas) VALUES (?, ?, ?, ?, 0)"
                " ON CONFLICT(auto) DO UPDATE SET estado = excluded.estado, resultado = excluded.resultado,"
                " atualizado_em = excluded.atualizado_em,"
                " tentativas = autos.tentativas + (excluded.estado = 'EM_ANDAMENTO')",
                (auto, estado, resultado, _agora()))
            self.conn.execute(
                "INSERT INTO eventos (execucao, auto, estado, situacao, resultado, etapas, registrado_em)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)", (self.execucao, auto, estado, situacao, resultado, etapas, _agora()))

    def iniciar(self, auto: str) -> None:
        self._gravar(auto, "EM_ANDAMENTO")

    def concluir(self, r: ResultadoLinha) -> str:
        if not r.resultado_registrado:
            estado = "RESULTADO_PENDENTE"
        elif r.interromper_lote:
            estado = "RECUPERACAO_PENDENTE"
        elif r.situacao == "PROCESSAR":
            estado = "CONCLUIDO"
        elif r.situacao == "JA_FATURADO":
            estado = "JA_FATURADO"
        elif r.situacao == "VERIFICAR":
            estado = "CONCLUIDO"  # terminou com o que se sabe; a pessoa confere antes de rodar de novo
        else:
            estado = "ERRO_REGISTRADO"
        self._gravar(r.auto, estado, r.resultado_planilha, r.situacao, " > ".join(r.etapas))
        return estado

    def confirmar_recuperacao(self, auto: str, observacao: str) -> bool:
        if self.estado(auto) not in BLOQUEIA_FILA:
            return False
        self._gravar(auto, "RECUPERACAO_CONFIRMADA", f"Conferido: {observacao}")
        return True

    def fechar(self) -> None:
        self.conn.close()
