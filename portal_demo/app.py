"""Portal fictício "FrotaDemo" — simula o sistema web onde as multas são faturadas.

Reproduz, de forma simplificada, os obstáculos que a automação real enfrenta:
login, popups que aparecem do nada, autos abertos em nova guia, formulários
diferentes para fatura PADRÃO e AVULSA, geração/anexo de boleto e
instabilidade (respostas lentas ou erro 503).

Execute com:  python -m portal_demo
"""
from __future__ import annotations

import os
import random
import time
from datetime import date, timedelta
from functools import wraps

from flask import Flask, abort, redirect, render_template, request, session, url_for

from .dados import estado_inicial

USUARIO = os.getenv("PORTAL_USUARIO", "demo")
SENHA = os.getenv("PORTAL_SENHA", "demo123")


def criar_app(instabilidade: float | None = None, chance_popup: float | None = None, seed: int | None = None) -> Flask:
    app = Flask(__name__)
    app.secret_key = "chave-somente-para-demo"
    app.config["DB"] = estado_inicial()
    app.config["INSTABILIDADE"] = float(os.getenv("PORTAL_INSTABILIDADE", "0.08")) if instabilidade is None else instabilidade
    app.config["CHANCE_POPUP"] = float(os.getenv("PORTAL_CHANCE_POPUP", "0.35")) if chance_popup is None else chance_popup
    rnd = random.Random(seed)

    def db() -> dict:
        return app.config["DB"]

    def exige_login(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not session.get("usuario"):
                return redirect(url_for("login", proximo=request.full_path))
            return view(*args, **kwargs)
        return wrapper

    @app.before_request
    def simular_instabilidade():
        if request.endpoint in ("login", "static", "reset", "saude"):
            return None
        sorteio = rnd.random()
        if sorteio < app.config["INSTABILIDADE"]:
            return render_template("erro.html"), 503
        if sorteio < app.config["INSTABILIDADE"] * 2:
            time.sleep(1.5)  # lentidão eventual
        return None

    def popup() -> bool:
        return rnd.random() < app.config["CHANCE_POPUP"]

    def buscar_auto(ait: str) -> dict | None:
        return next((a for a in db()["autos"] if a["ait"] == ait), None)

    def buscar_fatura(fid: str) -> dict | None:
        return next((f for f in db()["faturas"] if f["id"] == fid), None)

    # ---------------------------------------------------------------- rotas
    @app.get("/saude")
    def saude():
        return {"ok": True}

    @app.post("/reset")
    def reset():
        app.config["DB"] = estado_inicial()
        return {"ok": True}

    @app.route("/login", methods=["GET", "POST"])
    def login():
        erro = None
        if request.method == "POST":
            if request.form.get("usuario") == USUARIO and request.form.get("senha") == SENHA:
                session["usuario"] = USUARIO
                proximo = request.args.get("proximo") or url_for("painel")
                return redirect(proximo)
            erro = "Usuário ou senha inválidos."
        return render_template("login.html", erro=erro)

    @app.get("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    @exige_login
    def painel():
        autos = db()["autos"]
        resumo = {s: sum(1 for a in autos if a["status"] == s) for s in ("PENDENTE", "FATURADO", "ERRO")}
        return render_template("painel.html", resumo=resumo, popup=popup())

    @app.get("/autos")
    @exige_login
    def pesquisar_autos():
        termo = (request.args.get("ait") or "").strip().upper()
        resultados = [a for a in db()["autos"] if termo and termo in a["ait"]]
        return render_template("autos.html", termo=termo, resultados=resultados)

    @app.get("/autos/<ait>")
    @exige_login
    def detalhe_auto(ait: str):
        auto = buscar_auto(ait)
        if not auto:
            abort(404)
        contratos = [c for c in db()["contratos"] if c["placa"] == auto["placa"]]
        return render_template("auto.html", auto=auto, contratos=contratos, popup=popup())

    @app.route("/faturas/nova", methods=["GET", "POST"])
    @exige_login
    def nova_fatura():
        auto = buscar_auto(request.values.get("ait", ""))
        if not auto:
            abort(404)
        if auto["status"] == "FATURADO":
            return render_template("fatura_form.html", auto=auto, contratos=[], ja_faturado=True, erros=[],
                                   vencimento_sugerido="")
        contratos = [c for c in db()["contratos"] if c["placa"] == auto["placa"] and c["modalidade"] == "CORPORATIVO"]
        erros: list[str] = []
        if request.method == "POST":
            f = request.form
            tipo = f.get("tipo")
            try:
                valor = round(float(f.get("valor", "0").replace(",", ".")), 2)
            except ValueError:
                valor = -1
            if tipo not in ("PADRAO", "AVULSO"):
                erros.append("Selecione o tipo de faturamento.")
            if valor != auto["valor"]:
                erros.append("Valor diferente do valor do auto.")
            if not f.get("vencimento"):
                erros.append("Informe o vencimento.")
            if tipo == "PADRAO" and not f.get("contrato"):
                erros.append("Selecione o contrato.")
            if tipo == "AVULSO" and not all(f.get(k) for k in ("nome", "documento", "email")):
                erros.append("Preencha nome, documento e e-mail do responsável.")
            if not erros:
                fid = f"FT-{len(db()['faturas']) + 1:04d}"
                fatura = {
                    "id": fid, "ait": auto["ait"], "tipo": tipo, "valor": valor,
                    "vencimento": f.get("vencimento"), "descricao": f.get("descricao", ""),
                    "contrato": f.get("contrato") if tipo == "PADRAO" else None,
                    "nome": f.get("nome"), "documento": f.get("documento"), "email": f.get("email"),
                    "boleto_gerado": False, "boleto_anexado": False, "linha_digitavel": None,
                }
                if tipo == "PADRAO":
                    ct = next(c for c in db()["contratos"] if c["numero"] == fatura["contrato"])
                    fatura.update(nome=ct["cliente"], documento=ct["documento"], email=ct["email"])
                db()["faturas"].append(fatura)
                return redirect(url_for("detalhe_fatura", fid=fid))
        vencimento_sugerido = (date.today() + timedelta(days=10)).isoformat()
        return render_template("fatura_form.html", auto=auto, contratos=contratos, ja_faturado=False,
                               erros=erros, vencimento_sugerido=vencimento_sugerido)

    @app.get("/faturas/<fid>")
    @exige_login
    def detalhe_fatura(fid: str):
        fatura = buscar_fatura(fid) or abort(404)
        return render_template("fatura.html", fatura=fatura, mensagem=request.args.get("msg"))

    @app.post("/faturas/<fid>/gerar-boleto")
    @exige_login
    def gerar_boleto(fid: str):
        fatura = buscar_fatura(fid) or abort(404)
        if not fatura["boleto_gerado"]:
            n = rnd.randint(10**9, 10**10 - 1)
            fatura["linha_digitavel"] = f"00190.00009 0{n % 10000:04d}.{n // 10000 % 100000:05d} 99999.999999 1 {int(fatura['valor'] * 100):010d}"
            fatura["boleto_gerado"] = True
        return redirect(url_for("ver_boleto", fid=fid))

    @app.get("/faturas/<fid>/boleto")
    @exige_login
    def ver_boleto(fid: str):
        fatura = buscar_fatura(fid) or abort(404)
        if not fatura["boleto_gerado"]:
            abort(409)
        return render_template("boleto.html", fatura=fatura)

    @app.post("/faturas/<fid>/anexo")
    @exige_login
    def anexar_boleto(fid: str):
        fatura = buscar_fatura(fid) or abort(404)
        arquivo = request.files.get("arquivo")
        if not arquivo or not arquivo.filename.lower().endswith(".pdf"):
            return redirect(url_for("detalhe_fatura", fid=fid, msg="Envie um arquivo PDF."))
        conteudo = arquivo.read()
        if not conteudo.startswith(b"%PDF"):
            return redirect(url_for("detalhe_fatura", fid=fid, msg="Arquivo não é um PDF válido."))
        fatura["boleto_anexado"] = True
        auto = buscar_auto(fatura["ait"])
        auto["status"] = "FATURADO"
        return redirect(url_for("detalhe_fatura", fid=fid, msg="Boleto anexado com sucesso."))

    return app


def main() -> None:
    porta = int(os.getenv("PORTAL_PORTA", "5050"))
    print(f"Portal FrotaDemo em http://127.0.0.1:{porta}  (usuário: {USUARIO} / senha: {SENHA})")
    criar_app().run(host="127.0.0.1", port=porta, debug=False)


if __name__ == "__main__":
    main()
