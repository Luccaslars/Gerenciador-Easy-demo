"""Linha de comando.

    python -m faturamento demo                      # sobe o portal fictício e roda a planilha de exemplo
    python -m faturamento demo --visivel --lento 300
    python -m faturamento demo --incerto            # inclui um Auto cujo e-mail não confirma: a fila para
    python -m faturamento conferir AUTO-0013 "e-mail conferido no sistema: não saiu"
    python -m faturamento executar planilha.xlsx --url http://127.0.0.1:5050
    python -m faturamento gerar-planilha dados/exemplo.xlsx
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
import urllib.request
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from .config import Config

# (Auto, Placa, Código, E-mail) — todos fictícios
LINHAS_EXEMPLO = [
    ("AUTO-0001", "RUA1A11", "C100", "financeiro@horizonte.example"),
    ("AUTO-0002", "RUA2B22", "C200", "contas@vidaplena.example"),
    ("AUTO-0003", "RUA3C33", "C300", "marina.souza@email.example"),
    ("AUTO-0004", "RUA4D44", "C100", "carlos.pereira@email.example"),
    ("AUTO-0005", "RUA5E55", "C999", "ju.lima@email.example"),
    ("AUTO-0006", "RUA1A11", "C100", "financeiro@horizonte.example"),
    ("AUTO-0007", "RUA6F66", "C200", "lote@email.example"),
    ("AUTO-0008", "RUA7G77", "C200", "contas@vidaplena.example"),
    ("AUTO-0009", "RUA8H88", "C300", "adm@pedraalta.example"),
    ("AUTO-0010", "RUA9J99", "C100", "financeiro@horizonte.example"),
    ("AUTO-0011", "RUA9J99", "C100", "bruno.dias@email.example"),
    ("AUTO-0012", "RUA2B22", "C200", "contas@vidaplena.example"),
    ("AUTO-0016", "RUB1K11", "C100", "financeiro@horizonte.example"),  # cadastro antigo cancelado na grade
    ("AUTO-0017", "RUB2L22", "C200", "tiago.reis@email.example"),      # só cancelado -> Multa Cancelada
    ("AUTO-0018", "RUB3M33", "C200", "contas@vidaplena.example"),      # sessão expira -> Conexão Perdida
    ("AUTO-0014", "", "C100", "financeiro@horizonte.example"),      # sem placa -> Dados insuficientes
    ("AUTO-0015", "RUA1A11", "", "financeiro@horizonte.example"),   # sem código -> Fazer manualmente
]
LINHA_INCERTA = ("AUTO-0013", "RUA3C33", "C300", "lucas.rocha@email.example")


def gerar_planilha(destino: Path, incerto: bool = False) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Fila"
    ws.append(["Auto", "Placa", "Código", "E-mail"])
    for cel in ws[1]:
        cel.font = Font(bold=True)
    linhas = list(LINHAS_EXEMPLO)
    if incerto:
        linhas.insert(4, LINHA_INCERTA)  # no meio da fila, para mostrar a interrupção
    for linha in linhas:
        ws.append(list(linha))
    for col, largura in zip("ABCD", (12, 10, 9, 32)):
        ws.column_dimensions[col].width = largura
    wb.save(destino)
    return destino


def subir_portal(porta: int, instabilidade: float, seed: int | None) -> str:
    import logging

    from portal_demo.app import criar_app

    import flask.cli

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    flask.cli.show_server_banner = lambda *a, **k: None
    app = criar_app(instabilidade=instabilidade, seed=seed)
    threading.Thread(target=lambda: app.run(host="127.0.0.1", port=porta, use_reloader=False), daemon=True).start()
    url = f"http://127.0.0.1:{porta}"
    for _ in range(50):
        try:
            urllib.request.urlopen(url + "/saude", timeout=1)
            return url
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("O portal de demonstração não subiu.")


def imprimir_resumo(r) -> None:
    linha = "─" * 64
    print(f"\n{linha}\n RESUMO DA EXECUÇÃO\n{linha}")
    for status, n in sorted(r.contagem.items(), key=lambda kv: -kv[1]):
        print(f"  {status:<20} {n:>3}")
    if r.lote and r.lote.interrompido:
        print(f"\n  ⚠ FILA INTERROMPIDA ({r.lote.motivo}). Linhas não executadas continuam como Pendente.")
    print(f"\n  Duração: {r.duracao_s:.0f}s  ·  Tempo manual estimado poupado: "
          f"{r.concluidas * r.minutos_manuais_por_item:.0f} min ({r.minutos_manuais_por_item:g} min/linha)")
    print(f"  Planilha de resultado: {r.planilha}\n  Log estruturado:       {r.log}\n{linha}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="faturamento", description="Automação de faturamento de multas (demo)")
    sub = ap.add_subparsers(dest="comando", required=True)

    def opcoes(p: argparse.ArgumentParser) -> None:
        p.add_argument("--visivel", action="store_true", help="mostra o navegador durante a execução")
        p.add_argument("--lento", type=int, default=0, metavar="MS", help="pausa entre ações (útil para gravar)")
        p.add_argument("--limite", type=int, help="processa só as N primeiras linhas aptas")
        p.add_argument("--saida", default="saida", help="pasta de saída (padrão: saida)")

    p_demo = sub.add_parser("demo", help="sobe o portal fictício e executa a planilha de exemplo")
    opcoes(p_demo)
    p_demo.add_argument("--porta", type=int, default=5050)
    p_demo.add_argument("--instabilidade", type=float, default=0.05, help="chance de uma página falhar ao carregar")
    p_demo.add_argument("--seed", type=int, default=None, help="semente para reproduzir a mesma sequência de falhas")
    p_demo.add_argument("--incerto", action="store_true", help="inclui um Auto cujo envio de e-mail não confirma")

    p_exec = sub.add_parser("executar", help="executa uma planilha contra um portal já em execução")
    p_exec.add_argument("planilha", type=Path)
    p_exec.add_argument("--url", default=None)
    opcoes(p_exec)

    p_conf = sub.add_parser("conferir", help="registra que uma pendência foi conferida no sistema")
    p_conf.add_argument("auto")
    p_conf.add_argument("observacao")
    p_conf.add_argument("--saida", default="saida")

    p_plan = sub.add_parser("gerar-planilha", help="gera a planilha de exemplo")
    p_plan.add_argument("destino", type=Path, nargs="?", default=Path("dados/exemplo.xlsx"))
    p_plan.add_argument("--incerto", action="store_true")

    args = ap.parse_args(argv)

    if args.comando == "gerar-planilha":
        print(f"Planilha criada: {gerar_planilha(args.destino, args.incerto)}")
        return

    if args.comando == "conferir":
        from .diario import Diario
        d = Diario(Config(pasta_saida=Path(args.saida)).banco)
        ok = d.confirmar_recuperacao(args.auto.upper(), args.observacao)
        d.fechar()
        print(f"{args.auto}: conferência registrada; a fila está liberada. Se o Auto rodar de novo, a pesquisa "
              "mostra se ele já foi faturado." if ok else f"{args.auto} não tem pendência de recuperação.")
        return

    from .controlador import FilaBloqueada, executar

    cfg = Config(headless=not args.visivel, lentidao_ms=args.lento, pasta_saida=Path(args.saida))
    if args.comando == "demo":
        cfg.url_portal = subir_portal(args.porta, args.instabilidade, args.seed)
        print(f"Portal fictício no ar em {cfg.url_portal} (páginas falhando ao carregar: {args.instabilidade:.0%})")
        planilha = gerar_planilha(Path("dados") / ("exemplo_incerto.xlsx" if args.incerto else "exemplo.xlsx"),
                                  args.incerto)
    else:
        if args.url:
            cfg.url_portal = args.url
        planilha = args.planilha

    try:
        imprimir_resumo(executar(planilha, cfg, limite=args.limite))
    except FilaBloqueada as exc:
        print(f"\n⚠ {exc}", file=sys.stderr)
        sys.exit(2)
