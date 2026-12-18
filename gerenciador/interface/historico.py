"""Leitura do histórico para a interface, sempre só leitura (SQLite aberto com `mode=ro`).

A interface nunca altera o histórico: as pendências bloqueiam a próxima fila até a conferência pela linha de
comando (`python -m gerenciador conferir`), e a Visão Geral e a página Configurações só mostram o que está lá.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from ..nucleo.config import Config
from ..nucleo.diario import BLOQUEIA_FILA


def _abrir(banco: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{banco.resolve().as_uri()}?mode=ro", uri=True)


def pendencias(cfg: Config) -> list[tuple[str, str, str, str]]:
    """(automação, auto, estado, resultado) de cada registro que bloqueia a próxima fila. Sem histórico, nenhuma."""
    if not cfg.banco.exists():
        return []
    marcas = ",".join("?" * len(BLOQUEIA_FILA))
    with closing(_abrir(cfg.banco)) as conn:
        return conn.execute(f"SELECT automacao, auto, estado, resultado FROM registros WHERE estado IN ({marcas})"
                            " ORDER BY atualizado_em", BLOQUEIA_FILA).fetchall()


def estado(cfg: Config) -> tuple[str, str]:
    """(texto, tom) do selo do histórico: Sem registros, Íntegro, Conferência pendente ou Ilegível."""
    if not cfg.banco.exists():
        return "Sem registros", "neutro"
    try:
        with closing(_abrir(cfg.banco)) as conn:
            total = conn.execute("SELECT COUNT(*) FROM registros").fetchone()[0]
        pend = pendencias(cfg)
    except sqlite3.Error:
        return "Ilegível", "erro"
    if not total:
        return "Sem registros", "neutro"
    return ("Conferência pendente", "atencao") if pend else ("Íntegro", "sucesso")


def execucoes(cfg: Config, limite: int = 5) -> list[dict]:
    """As últimas filas: automação, linhas, início, fim, concluídas, erros (Erro) e a conferir (Verificar)."""
    if not cfg.banco.exists():
        return []
    sql = ("SELECT execucao, substr(chave, 1, instr(chave, '|') - 1) AS automacao, MIN(registrado_em),"
           " MAX(registrado_em), COUNT(DISTINCT chave),"
           " SUM(estado != 'EM_ANDAMENTO' AND situacao = 'PROCESSAR'),"
           " SUM(estado != 'EM_ANDAMENTO' AND situacao NOT IN ('PROCESSAR', 'JA_FEITO', 'VERIFICAR')),"
           " SUM(estado != 'EM_ANDAMENTO' AND situacao = 'VERIFICAR'), MAX(id)"
           " FROM eventos WHERE estado != 'RECUPERACAO_CONFIRMADA' GROUP BY execucao, automacao"
           " ORDER BY MAX(id) DESC LIMIT ?")
    try:
        with closing(_abrir(cfg.banco)) as conn:
            linhas = conn.execute(sql, (limite,)).fetchall()
    except sqlite3.Error:
        return []
    return [{"automacao": a, "inicio": datetime.fromisoformat(i), "fim": datetime.fromisoformat(f), "linhas": n,
             "concluidas": c or 0, "erros": e or 0, "conferir": v or 0} for _, a, i, f, n, c, e, v, _ in linhas]


def quando(inicio: datetime, fim: datetime, hoje: datetime | None = None) -> str:
    """"Hoje, 20:44 a 21:04", "Ontem, ..." ou "13/12, ..."."""
    dia_de_hoje = (hoje or datetime.now()).date()
    dias = (dia_de_hoje - inicio.date()).days
    dia = "Hoje" if dias == 0 else "Ontem" if dias == 1 else f"{inicio:%d/%m}"
    return f"{dia}, {inicio:%H:%M} a {fim:%H:%M}"
