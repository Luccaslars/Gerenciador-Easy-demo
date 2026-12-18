"""Leitura do histórico para a interface, sempre só leitura (SQLite aberto com `mode=ro`).

A interface nunca altera o histórico: as pendências bloqueiam a próxima fila até a conferência pela linha de
comando (`python -m gerenciador conferir`), e a Visão Geral e a página Configurações só mostram o que está lá.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from ..automacoes.base import status_comuns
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


def execucoes(cfg: Config, limite: int = 5, status: dict[str, dict[str, str]] | None = None) -> list[dict]:
    """As últimas filas: automação, linhas, início, fim, concluídas, erros e a conferir.

    A situação gravada no diário vira Status pela mesma tabela da ficha (`status`, por automação), então os
    números batem com os da tela: Erro conta como erro e tudo o que vira "Verificar…" conta como a conferir."""
    if not cfg.banco.exists():
        return []
    sql = ("SELECT execucao, substr(chave, 1, instr(chave, '|') - 1) AS automacao, MIN(registrado_em),"
           " MAX(registrado_em), COUNT(DISTINCT chave), MAX(id)"
           " FROM eventos WHERE estado != 'RECUPERACAO_CONFIRMADA' GROUP BY execucao, automacao"
           " ORDER BY MAX(id) DESC LIMIT ?")
    sql_situacoes = ("SELECT situacao, COUNT(*) FROM eventos WHERE execucao = ? AND chave LIKE ? || '|%'"
                     " AND estado NOT IN ('EM_ANDAMENTO', 'RECUPERACAO_CONFIRMADA') GROUP BY situacao")
    try:
        with closing(_abrir(cfg.banco)) as conn:
            saida = []
            for execucao, a, i, f, n, _ in conn.execute(sql, (limite,)).fetchall():
                mapa = (status or {}).get(a) or status_comuns("")
                cont = {"concluidas": 0, "erros": 0, "conferir": 0}
                for situacao, qtd in conn.execute(sql_situacoes, (execucao, a)).fetchall():
                    st = mapa.get(situacao or "", "Erro")
                    if st == "Concluída":
                        cont["concluidas"] += qtd
                    elif st == "Erro":
                        cont["erros"] += qtd
                    elif st.casefold().startswith("verificar"):
                        cont["conferir"] += qtd
                saida.append({"automacao": a, "inicio": datetime.fromisoformat(i), "fim": datetime.fromisoformat(f),
                              "linhas": n, **cont})
    except sqlite3.Error:
        return []
    return saida


def quando(inicio: datetime, fim: datetime, hoje: datetime | None = None) -> str:
    """"Hoje, 20:44 a 21:04", "Ontem, ..." ou "13/12, ..."."""
    dia_de_hoje = (hoje or datetime.now()).date()
    dias = (dia_de_hoje - inicio.date()).days
    dia = "Hoje" if dias == 0 else "Ontem" if dias == 1 else f"{inicio:%d/%m}"
    return f"{dia}, {inicio:%H:%M} a {fim:%H:%M}"
