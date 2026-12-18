"""Linha de comando. Sem subcomando, abre a interface.

    python -m gerenciador                               # interface (PySide6) com o portal fictício
    python -m gerenciador demo                          # as três automações, uma depois da outra
    python -m gerenciador demo --automacao faturamento --visivel --lento 300
    python -m gerenciador demo --automacao faturamento --incerto   # um envio sem confirmação: a fila para
    python -m gerenciador conferir AUTO-0013 "e-mail conferido no sistema: não saiu"
    python -m gerenciador executar planilha.xlsx --automacao despesa --param fornecedor="F001 - Despachante Demo"
    python -m gerenciador gerar-exemplos dados/
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
import urllib.request
from pathlib import Path

from .nucleo.config import Config


def subir_portal(porta: int, instabilidade: float, seed: int | None, chance_popup: float | None = None) -> str:
    """Sobe o portal fictício numa thread e devolve o endereço."""
    import logging

    import flask.cli

    from portal_demo.app import criar_app

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    flask.cli.show_server_banner = lambda *a, **k: None
    app = criar_app(instabilidade=instabilidade, seed=seed, chance_popup=chance_popup)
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
    print(f"\n{linha}\n RESUMO · {r.automacao.upper()}\n{linha}")
    for status, n in sorted(r.contagem.items(), key=lambda kv: -kv[1]):
        print(f"  {status:<20} {n:>3}")
    if r.lote and r.lote.interrompido:
        print(f"\n  ⚠ FILA INTERROMPIDA ({r.lote.motivo}). Linhas não executadas continuam como Pendente.")
    def minutos(x: float) -> str:
        return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")

    print(f"\n  Duração: {r.duracao_s:.0f}s  ·  Tempo economizado estimado: {minutos(r.minutos_economizados)} min "
          f"({minutos(r.minutos_manuais_por_item)} min à mão − {minutos(r.minutos_automacao_por_item)} min da "
          "automação, por linha)")
    print(f"  Planilha de resultado: {r.planilha}\n  Log estruturado:       {r.log}\n{linha}")


def _params(valores: list[str]) -> dict[str, str]:
    saida = {}
    for v in valores or []:
        chave, _, valor = v.partition("=")
        saida[chave.strip()] = valor.strip()
    return saida


def main(argv: list[str] | None = None) -> None:
    from .automacoes import catalogo, obter

    nomes = [f.chave.lower() for f in catalogo()]
    ap = argparse.ArgumentParser(prog="gerenciador", description="Gerenciador Easy (demonstração pública)")
    sub = ap.add_subparsers(dest="comando")

    def opcoes(p: argparse.ArgumentParser) -> None:
        p.add_argument("--visivel", action="store_true", help="mostra o navegador durante a execução")
        p.add_argument("--lento", type=int, default=0, metavar="MS", help="pausa entre ações (útil para gravar)")
        p.add_argument("--limite", type=int, help="processa só as N primeiras linhas aptas")
        p.add_argument("--saida", default="saida", help="pasta de saída (padrão: saida)")

    p_int = sub.add_parser("interface", help="abre a interface (padrão)")
    p_int.add_argument("--saida", default="saida")
    p_int.add_argument("--porta", type=int, default=5050)

    p_demo = sub.add_parser("demo", help="sobe o portal fictício e executa as planilhas de exemplo")
    opcoes(p_demo)
    p_demo.add_argument("--automacao", choices=nomes + ["todas"], default="todas")
    p_demo.add_argument("--porta", type=int, default=5050)
    p_demo.add_argument("--instabilidade", type=float, default=0.05, help="chance de uma página falhar ao carregar")
    p_demo.add_argument("--seed", type=int, default=None, help="semente para reproduzir a mesma sequência de falhas")
    p_demo.add_argument("--incerto", action="store_true", help="Faturamento: inclui um Auto cujo e-mail não confirma")

    p_exec = sub.add_parser("executar", help="executa uma planilha contra um portal já em execução")
    p_exec.add_argument("planilha", type=Path)
    p_exec.add_argument("--automacao", choices=nomes, required=True)
    p_exec.add_argument("--param", action="append", default=[], metavar="CHAVE=VALOR")
    p_exec.add_argument("--aba")
    p_exec.add_argument("--url", default=None)
    opcoes(p_exec)

    p_conf = sub.add_parser("conferir", help="registra que uma pendência foi conferida no sistema")
    p_conf.add_argument("auto")
    p_conf.add_argument("observacao")
    p_conf.add_argument("--saida", default="saida")

    p_hist = sub.add_parser("historico", help="mostra as últimas tentativas registradas")
    p_hist.add_argument("--saida", default="saida")

    p_ex = sub.add_parser("gerar-exemplos", help="gera as planilhas (e os PDFs) de exemplo")
    p_ex.add_argument("pasta", type=Path, nargs="?", default=Path("dados"))

    args = ap.parse_args(argv)

    if args.comando in (None, "interface"):
        from .interface.app import abrir
        sys.exit(abrir(Path(getattr(args, "saida", "saida")), getattr(args, "porta", 5050)))

    if args.comando == "gerar-exemplos":
        for ficha in catalogo():
            planilha, params = ficha.gerar_exemplo(args.pasta, False)
            extra = f"  ({', '.join(f'{k}={v}' for k, v in params.items())})" if params else ""
            print(f"{ficha.nome:<12} {planilha}{extra}")
        return

    if args.comando in ("conferir", "historico"):
        from .nucleo.diario import Diario
        d = Diario(Config(pasta_saida=Path(args.saida)).banco)
        try:
            if args.comando == "historico":
                for quando, chave, estado, situacao, resultado in d.historico(40):
                    print(f"{quando}  {chave:<26} {estado:<22} {situacao or '':<20} {resultado or ''}")
                return
            feitos = d.confirmar_recuperacao(args.auto, args.observacao)
        finally:
            d.fechar()
        print(f"{', '.join(feitos)}: conferência registrada; a fila está liberada. Se o Auto rodar de novo, a pesquisa "
              "mostra se o trabalho já foi feito." if feitos else f"{args.auto} não tem pendência de recuperação.")
        return

    from .controlador import FilaBloqueada, executar

    cfg = Config(headless=not args.visivel, lentidao_ms=args.lento, pasta_saida=Path(args.saida))
    if args.comando == "demo":
        cfg.url_portal = subir_portal(args.porta, args.instabilidade, args.seed)
        print(f"Portal fictício no ar em {cfg.url_portal} (páginas falhando ao carregar: {args.instabilidade:.0%})")
        fichas = catalogo() if args.automacao == "todas" else [obter(args.automacao)]
        trabalhos = []
        for ficha in fichas:
            planilha, params = ficha.gerar_exemplo(Path("dados"), args.incerto and ficha.chave == "FATURAMENTO")
            trabalhos.append((ficha, planilha, params, None))
    else:
        if args.url:
            cfg.url_portal = args.url
        trabalhos = [(obter(args.automacao), args.planilha, _params(args.param), args.aba)]

    try:
        for ficha, planilha, params, aba in trabalhos:
            print(f"\n▶ {ficha.nome}: {planilha}")
            imprimir_resumo(executar(ficha, planilha, cfg, parametros=params, aba=aba, limite=args.limite))
    except FilaBloqueada as exc:
        print(f"\n⚠ {exc}", file=sys.stderr)
        sys.exit(2)
