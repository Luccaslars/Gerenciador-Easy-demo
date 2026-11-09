"""Linha de comando.

    python -m faturamento demo                 # sobe o portal fictício e roda tudo (1 comando)
    python -m faturamento demo --visivel       # idem, com o navegador aparecendo na tela
    python -m faturamento executar planilha.xlsx --url http://127.0.0.1:5050
    python -m faturamento gerar-planilha dados/exemplo.xlsx
"""
from __future__ import annotations

import argparse
import threading
import time
import urllib.request
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from .config import Config
from .modelos import Status
from .pipeline import Resumo, executar

AITS_EXEMPLO = [f"AIT-900{n:02d}" for n in range(1, 13)] + ["AIT-99999"]  # o último não existe no portal


def gerar_planilha(destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Fila"
    ws.append(["AIT", "Observação"])
    ws["A1"].font = ws["B1"].font = Font(bold=True)
    for ait in AITS_EXEMPLO:
        ws.append([ait, ""])
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 30
    wb.save(destino)
    return destino


def subir_portal(porta: int, instabilidade: float, seed: int | None) -> str:
    import logging

    from portal_demo.app import criar_app

    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # esconde o log de cada requisição do servidor
    app = criar_app(instabilidade=instabilidade, seed=seed)
    t = threading.Thread(target=lambda: app.run(host="127.0.0.1", port=porta, debug=False, use_reloader=False),
                         daemon=True)
    t.start()
    url = f"http://127.0.0.1:{porta}"
    for _ in range(50):
        try:
            urllib.request.urlopen(url + "/saude", timeout=1)
            return url
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("O portal de demonstração não subiu.")


def imprimir_resumo(r: Resumo) -> None:
    linha = "─" * 60
    print(f"\n{linha}\n RESUMO DA EXECUÇÃO\n{linha}")
    for s in Status:
        print(f"  {s.value:<12} {r.contar(s):>3}")
    print(f"  {'TOTAL':<12} {len(r.resultados):>3}")
    print(f"\n  Duração: {r.duracao_s:.0f}s  ·  Tempo manual estimado poupado: {r.minutos_economizados:.0f} min"
          f"  ({r.minutos_manuais_por_item:g} min/item)")
    print(f"  Planilha de resultado: {r.planilha}\n  Log estruturado:       {r.log}\n{linha}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="faturamento", description="Automação de faturamento de multas (demo)")
    sub = ap.add_subparsers(dest="comando", required=True)

    def opcoes_execucao(p: argparse.ArgumentParser) -> None:
        p.add_argument("--visivel", action="store_true", help="mostra o navegador durante a execução")
        p.add_argument("--lento", type=int, default=0, metavar="MS", help="pausa entre ações (útil para gravar)")
        p.add_argument("--limite", type=int, help="processa só os N primeiros itens")
        p.add_argument("--saida", default="saida", help="pasta de saída (padrão: saida)")

    p_demo = sub.add_parser("demo", help="sobe o portal fictício e executa a planilha de exemplo")
    opcoes_execucao(p_demo)
    p_demo.add_argument("--porta", type=int, default=5050)
    p_demo.add_argument("--instabilidade", type=float, default=0.08, help="chance de erro 503/lentidão por requisição")
    p_demo.add_argument("--seed", type=int, default=None, help="semente para reproduzir a mesma sequência de falhas")

    p_exec = sub.add_parser("executar", help="executa uma planilha contra um portal já em execução")
    p_exec.add_argument("planilha", type=Path)
    p_exec.add_argument("--url", default=None, help="URL do portal (padrão: PORTAL_URL ou http://127.0.0.1:5050)")
    opcoes_execucao(p_exec)

    p_plan = sub.add_parser("gerar-planilha", help="gera uma planilha de exemplo")
    p_plan.add_argument("destino", type=Path, nargs="?", default=Path("dados/exemplo.xlsx"))

    args = ap.parse_args(argv)

    if args.comando == "gerar-planilha":
        print(f"Planilha criada: {gerar_planilha(args.destino)}")
        return

    cfg = Config(headless=not args.visivel, lentidao_ms=args.lento, pasta_saida=Path(args.saida))
    if args.comando == "demo":
        cfg.url_portal = subir_portal(args.porta, args.instabilidade, args.seed)
        print(f"Portal fictício no ar em {cfg.url_portal} (instabilidade simulada: {args.instabilidade:.0%})")
        planilha = Path("dados/exemplo.xlsx")
        if not planilha.exists():
            gerar_planilha(planilha)
    else:
        if args.url:
            cfg.url_portal = args.url
        planilha = args.planilha

    imprimir_resumo(executar(planilha, cfg, limite=args.limite))
