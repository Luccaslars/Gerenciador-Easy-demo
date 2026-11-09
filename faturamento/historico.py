"""Histórico de execuções em SQLite.

Serve para duas coisas:
1. Idempotência — um AIT concluído não é reprocessado numa nova execução,
   mas um AIT que terminou em ERRO pode ser tentado de novo.
2. Relatório — quantos itens, quanto tempo, quanto tempo manual foi poupado.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from .modelos import Resultado, Status

ESQUEMA = """
CREATE TABLE IF NOT EXISTS execucoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inicio TEXT NOT NULL,
    fim TEXT,
    planilha TEXT NOT NULL,
    total INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS itens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    execucao_id INTEGER NOT NULL REFERENCES execucoes(id),
    linha INTEGER NOT NULL,
    ait TEXT NOT NULL,
    status TEXT NOT NULL,
    mensagem TEXT,
    tipo TEXT,
    fatura TEXT,
    etapa TEXT,
    duracao_s REAL,
    registrado_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_itens_ait ON itens(ait);
"""


class Historico:
    def __init__(self, caminho: Path):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(caminho)
        self.conn.executescript(ESQUEMA)

    def iniciar_execucao(self, planilha: str) -> int:
        cur = self.conn.execute("INSERT INTO execucoes (inicio, planilha) VALUES (?, ?)",
                                (datetime.now().isoformat(timespec="seconds"), planilha))
        self.conn.commit()
        return cur.lastrowid

    def finalizar_execucao(self, execucao_id: int, total: int) -> None:
        self.conn.execute("UPDATE execucoes SET fim = ?, total = ? WHERE id = ?",
                          (datetime.now().isoformat(timespec="seconds"), total, execucao_id))
        self.conn.commit()

    def registrar(self, execucao_id: int, r: Resultado) -> None:
        self.conn.execute(
            "INSERT INTO itens (execucao_id, linha, ait, status, mensagem, tipo, fatura, etapa, duracao_s, registrado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (execucao_id, r.linha, r.ait, r.status.value, r.mensagem, r.tipo, r.fatura, r.etapa,
             round(r.duracao_s, 2), datetime.now().isoformat(timespec="seconds")),
        )
        self.conn.commit()

    def ja_concluido(self, ait: str) -> str | None:
        """Retorna o número da fatura se o AIT já foi concluído numa execução anterior."""
        linha = self.conn.execute(
            "SELECT fatura FROM itens WHERE ait = ? AND status = ? ORDER BY id DESC LIMIT 1",
            (ait, Status.CONCLUIDO.value),
        ).fetchone()
        return linha[0] if linha else None

    def fechar(self) -> None:
        self.conn.close()
