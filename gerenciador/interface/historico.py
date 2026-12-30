"""O histórico visto pela interface. As consultas abrem o SQLite só para leitura (`mode=ro`).

Três ações escrevem, sempre a pedido da pessoa: `liberar` (registra a conferência e libera a fila), `resolver` e
`desfazer` (marcam a linha como resolvida por fora). Nenhuma apaga tentativa nem muda a planilha.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from ..automacoes.base import status_comuns
from ..nucleo.config import Config
from ..nucleo.diario import BLOQUEIA_FILA, Diario, sha256
from .situacao import categoria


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


def liberar(cfg: Config, auto: str, observacao: str) -> list[str]:
    """Registra que a pessoa conferiu o Auto no portal; a tentativa continua no histórico."""
    diario = Diario(cfg.banco)
    try:
        return diario.confirmar_recuperacao(auto, observacao)
    finally:
        diario.fechar()


def _marcar(cfg: Config, automacao: str, autos: list[str], observacao: str | None) -> None:
    diario = Diario(cfg.banco, automacao=automacao)
    try:
        for auto in autos:
            if observacao is None:
                diario.desfazer_resolvida(auto)
            else:
                diario.resolver(auto, observacao)
    finally:
        diario.fechar()


def resolver(cfg: Config, automacao: str, autos: list[str], observacao: str = "") -> None:
    _marcar(cfg, automacao, autos, observacao)


def desfazer(cfg: Config, automacao: str, autos: list[str]) -> None:
    _marcar(cfg, automacao, autos, None)


def resolvidas(cfg: Config, automacao: str) -> dict[str, tuple[str, str, str]]:
    """{Auto: (quando, quem, observação)} das linhas marcadas como Resolvido."""
    if not cfg.banco.exists():
        return {}
    try:
        with closing(_abrir(cfg.banco)) as conn:
            linhas = conn.execute("SELECT chave, resolvida_em, usuario, observacao FROM resolvidas"
                                  " WHERE substr(chave, 1, ?) = ?", (len(automacao) + 1, automacao + "|")).fetchall()
    except sqlite3.Error:   # histórico de uma versão anterior, sem a tabela
        return {}
    return {chave.split("|", 1)[1]: (quando_, quem, obs) for chave, quando_, quem, obs in linhas}


def copia_anterior(cfg: Config, automacao: str, planilha: Path) -> tuple[datetime, Path] | None:
    """A cópia mais recente feita a partir deste mesmo arquivo (pelo conteúdo, não pelo nome), se ainda existe."""
    if not cfg.banco.exists():
        return None
    try:
        with closing(_abrir(cfg.banco)) as conn:
            achadas = conn.execute("SELECT iniciada_em, saida FROM filas WHERE automacao = ? AND sha256 = ?"
                                   " ORDER BY rowid DESC", (automacao, sha256(planilha))).fetchall()
    except (sqlite3.Error, OSError):
        return None
    return next(((datetime.fromisoformat(em), Path(s)) for em, s in achadas if Path(s).is_file()), None)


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
    """As últimas filas: automação, linhas, início, fim, concluídas, erros, verificar e já feitas.

    A situação gravada no diário vira Status pela mesma tabela da ficha (`status`, por automação), então os
    números batem com os da tela: Erro conta como erro e o que pede conferência conta como Verificar."""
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
                cont = {"concluidas": 0, "erros": 0, "conferir": 0, "ja": 0}
                for situacao, qtd in conn.execute(sql_situacoes, (execucao, a)).fetchall():
                    st = mapa.get(situacao or "", "Erro")
                    grupo = categoria(st, "")
                    if grupo in cont:
                        cont[grupo] += qtd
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
