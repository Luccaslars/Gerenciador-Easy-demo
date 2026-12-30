"""Portal fictício "FrotaDemo" — imita o sistema web onde as multas são faturadas.

Reproduz, de forma simplificada, as telas e os obstáculos que as automações reais
enfrentam:

- grade de multas com contrato, Lcto, despesa e status (cadastros cancelados repetem o
  Auto na grade), Detalhes abrindo em outra guia;
- Faturamento: Lcto no contrato, faturamento PADRÃO (por código de cliente) e AVULSO
  (taxa ou desconto), prévia e finalização do boleto, e-mail com anexo;
- Cadastro de Multas: inclusão com órgão autuador em lista, placa que preenche a empresa
  sozinha (ou avisa que não existe), anexo da notificação, "Confirma Inclusão?" e NIC
  gerada a partir da multa originária;
- Despesa: formulário na multa, avisos de órgão ausente e de nota fiscal obrigatória,
  "Confirma Alteração?" e número da despesa que às vezes demora a aparecer;
- comunicados em tela, páginas que falham ao carregar e sessão que expira no meio do lote.

Execute com:  python -m portal_demo
"""
from __future__ import annotations

import os
import random
import time
from datetime import date, timedelta
from functools import wraps

from flask import Flask, abort, redirect, render_template, request, session, url_for

from .dados import (
    BANCOS,
    CLIENTES,
    EMPRESAS_DESPESA,
    ENQUADRAMENTOS,
    ENQUADRAMENTOS_SEM_VALOR,
    FILIAIS_EMISSAO,
    FILIAIS_FINANCEIRAS,
    FORNECEDORES,
    FROTA,
    ITENS_AVULSO,
    ORGAOS,
    estado_inicial,
)

USUARIO = os.getenv("PORTAL_USUARIO", "demo")
SENHA = os.getenv("PORTAL_SENHA", "demo123")


def criar_app(instabilidade: float | None = None, chance_popup: float | None = None, seed: int | None = None) -> Flask:
    app = Flask(__name__)
    app.secret_key = "chave-somente-para-demo"
    app.config["DB"] = estado_inicial()
    if instabilidade is None:
        instabilidade = float(os.getenv("PORTAL_INSTABILIDADE", "0.08"))
    if chance_popup is None:
        chance_popup = float(os.getenv("PORTAL_CHANCE_POPUP", "0.35"))
    app.config["INSTABILIDADE"] = instabilidade
    app.config["CHANCE_POPUP"] = chance_popup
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
        # Só páginas (GET) falham ao carregar: abrir uma tela de novo é seguro.
        # Ações (POST) nunca falham "pela metade" aqui — no sistema real esse é o
        # caso perigoso, e a automação trata qualquer dúvida sobre uma ação como
        # estado incerto (ver faturamento/fluxo.py).
        if request.method != "GET" or request.endpoint in ("login", "static", "saude"):
            return None
        sorteio = rnd.random()
        if sorteio < app.config["INSTABILIDADE"]:
            return render_template("erro.html"), 503
        if sorteio < app.config["INSTABILIDADE"] * 2:
            time.sleep(1.2)
        return None

    def popup() -> bool:
        return rnd.random() < app.config["CHANCE_POPUP"]

    def multa(mid: int) -> dict:
        m = next((m for m in db()["multas"] if m["id"] == mid), None)
        if not m:
            abort(404)
        return m

    def fatura(fid: str) -> dict:
        f = next((f for f in db()["faturas"] if f["id"] == fid), None)
        if not f:
            abort(404)
        return f

    # ---------------------------------------------------------------- sessão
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
                return redirect(request.args.get("proximo") or url_for("painel"))
            erro = "Usuário ou senha inválidos."
        return render_template("login.html", erro=erro)

    @app.get("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    @exige_login
    def painel():
        return render_template("painel.html", popup=popup())

    # ---------------------------------------------------------------- multas
    @app.get("/multas")
    @exige_login
    def grade_multas():
        termo = (request.args.get("auto") or "").strip().upper()
        linhas = [m for m in db()["multas"] if termo and m["auto"] == termo]
        if any(m["expira_sessao"] for m in linhas):
            for m in linhas:
                m["expira_sessao"] = False  # só na primeira vez
            session.clear()
            return redirect(url_for("login", proximo=request.full_path, expirou=1))
        return render_template("multas.html", termo=termo, linhas=linhas, popup=popup(), agora=time.time())

    @app.get("/multas/<int:mid>")
    @exige_login
    def detalhes(mid: int):
        return render_template("detalhes.html", m=multa(mid), popup=popup())

    # ---------------------------------------------------------------- cadastro de multas
    @app.get("/api/placa/<placa>")
    @exige_login
    def api_placa(placa: str):
        empresa = FROTA.get(placa.strip().upper())
        return ({"empresa": empresa}, 200) if empresa else ({}, 404)

    @app.get("/api/enquadramento/<codigo>")
    @exige_login
    def api_enquadramento(codigo: str):
        desc = ENQUADRAMENTOS.get(codigo.strip())
        valor = "0,00" if codigo.strip() in ENQUADRAMENTOS_SEM_VALOR else "130,16"
        return ({"descricao": desc, "valor": valor}, 200) if desc else ({}, 404)

    def ativas(auto: str) -> list[dict]:
        return [m for m in db()["multas"] if m["auto"] == auto and not m["cancelada"]]

    def nova_multa(dados: dict, origem: dict | None) -> dict:
        m = {"id": max(x["id"] for x in db()["multas"]) + 1, "auto": dados["auto"], "placa": dados["placa"],
             "filial": origem["filial"] if origem else "CENTRO", "contrato": "", "lct": False,
             "receita": "Multa de trânsito", "motorista": "", "faturado": False,
             "valor": float(dados.get("valor") or 130.16), "email": "", "orgao": dados["orgao"],
             "enquadramento": dados["enquadramento"], "data": dados["data"], "hora": dados["hora"],
             "cancelada": False, "expira_sessao": False, "email_sem_confirmacao": False, "anexo": None,
             "email_enviado": False, "despesa": None, "despesa_atrasada": False, "exige_nota_fiscal": False,
             "nota_fiscal": "", "nic": origem is not None, "origem": origem["id"] if origem else None,
             "nic_gerada": False, "notificacao": dados.get("notificacao"), "despesa_visivel_em": 0.0,
             "aviso_inesperado": False, "despesa_sem_numero": False, "documentos": [], "cliente": ""}
        db()["multas"].append(m)
        return m

    def ler_notificacao() -> str | None:
        arquivo = request.files.get("notificacao")
        nome = arquivo.filename if arquivo else ""
        if arquivo and nome and nome.lower().endswith(".pdf") and arquivo.read().startswith(b"%PDF"):
            return arquivo.filename
        return None

    @app.route("/multas/nova", methods=["GET", "POST"])
    @exige_login
    def incluir_multa():
        erros: list[str] = []
        if request.method == "POST":
            campos = ("data", "hora", "orgao", "auto", "enquadramento", "placa")
            f = {k: (request.form.get(k) or "").strip() for k in campos}
            f["auto"], f["placa"] = f["auto"].upper(), f["placa"].upper()
            if not all(f.values()):
                erros.append("Preencha todos os campos obrigatórios.")
            elif f["orgao"] not in ORGAOS:
                erros.append("Órgão autuador inválido.")
            elif f["enquadramento"] not in ENQUADRAMENTOS or f["enquadramento"] == "50020":
                erros.append("Enquadramento inválido.")
            elif f["placa"] not in FROTA:
                erros.append("Placa não pertence à frota.")
            elif ativas(f["auto"]):
                erros.append("Auto já cadastrado.")
            if not erros:
                nova_multa({**f, "notificacao": ler_notificacao()}, None)
                return redirect(url_for("grade_multas", auto=f["auto"]))
        return render_template("nova_multa.html", nic=False, origem=None, orgaos=ORGAOS, erros=erros, popup=popup())

    @app.route("/multas/<int:mid>/nic", methods=["GET", "POST"])
    @exige_login
    def gerar_nic(mid: int):
        origem = multa(mid)
        erros: list[str] = []
        if origem["nic_gerada"] or origem["nic"] or origem["cancelada"]:
            abort(409)
        if request.method == "POST":
            f = {k: (request.form.get(k) or "").strip() for k in ("orgao", "auto", "enquadramento", "valor")}
            f["auto"] = f["auto"].upper()
            if request.form.get("multa_origem") != str(mid):
                erros.append("Multa de origem divergente.")
            elif not all(f.values()) or f["enquadramento"] != "50020":
                erros.append("Preencha Auto, Órgão, Enquadramento 50020 e Valor.")
            elif f["auto"] == origem["auto"] or ativas(f["auto"]):
                erros.append("Auto da NIC inválido ou já cadastrado.")
            if not erros:
                nova_multa({**f, "placa": origem["placa"], "data": origem["data"], "hora": origem["hora"],
                            "valor": f["valor"].replace(",", "."), "notificacao": ler_notificacao()}, origem)
                origem["nic_gerada"] = True
                return redirect(url_for("grade_multas", auto=f["auto"]))
        return render_template("nova_multa.html", nic=True, origem=origem, orgaos=ORGAOS, erros=erros, popup=popup())

    # ---------------------------------------------------------------- despesa
    @app.route("/multas/<int:mid>/despesa", methods=["GET", "POST"])
    @exige_login
    def despesa(mid: int):
        m = multa(mid)
        erros: list[str] = []
        if request.method == "POST":
            f = request.form
            if m["despesa"]:
                erros.append("Despesa já lançada.")
            elif f.get("tem_despesa") != "S" or not all(
                    f.get(k) for k in ("empresa", "fornecedor", "vencimento", "liquido")):
                erros.append("Preencha a despesa.")
            elif not m["orgao"]:
                erros.append("Órgão autuador ausente.")
            elif m["exige_nota_fiscal"] and not f.get("nota_fiscal"):
                erros.append("Nota fiscal obrigatória.")
            if not erros:
                numero = db()["proxima_despesa"]
                db()["proxima_despesa"] += 1
                m["despesa"], m["nota_fiscal"] = numero, f.get("nota_fiscal", "")
                m["despesa_visivel_em"] = (float("inf") if m["despesa_sem_numero"]
                                           else time.time() + (1.0 if m["despesa_atrasada"] else 0))
                db()["despesas"].append({"auto": m["auto"], "numero": numero, "fornecedor": f["fornecedor"],
                                         "vencimento": f["vencimento"], "liquido": f["liquido"]})
                return redirect(url_for("grade_multas", auto=m["auto"]))
        return render_template("despesa.html", m=m, erros=erros, empresas=EMPRESAS_DESPESA, fornecedores=FORNECEDORES,
                               popup=popup())

    @app.get("/despesas/<int:numero>")
    @exige_login
    def ver_despesa(numero: int):
        d = next((d for d in db()["despesas"] + db()["despesas_antigas"] if d["numero"] == numero), None)
        if not d:
            abort(404)
        return render_template("ver_despesa.html", d=d)

    # ---------------------------------------------------------------- contrato / Lcto
    @app.get("/contratos/<numero>")
    @exige_login
    def contrato(numero: str):
        m = multa(int(request.args.get("multa", 0)))
        if m["contrato"] != numero:
            abort(404)
        return render_template("contrato.html", m=m, msg=request.args.get("msg"))

    @app.post("/contratos/<numero>/lcto")
    @exige_login
    def alterar_lcto(numero: str):
        m = multa(int(request.form.get("multa", 0)))
        if m["contrato"] != numero:
            abort(404)
        acao = request.form.get("acao")
        if acao == "lancar":
            m["lct"], msg = True, "Lançamento incluído no contrato."
        elif acao == "cancelar":
            m["lct"], msg = False, "Lançamento cancelado."
        else:
            msg = "Ação inválida."
        return redirect(url_for("contrato", numero=numero, multa=m["id"], msg=msg))

    # ---------------------------------------------------------------- faturamento
    @app.route("/faturamento", methods=["GET", "POST"])
    @exige_login
    def faturamento():
        m = multa(int(request.values.get("multa", 0)))
        erros: list[str] = []
        if request.method == "POST":
            f = request.form
            tipo = f.get("tipo")
            if m["faturado"]:
                erros.append("Auto já faturado.")
            elif tipo == "PADRAO":
                if not m["contrato"]:
                    erros.append("Auto sem contrato: utilize o faturamento avulso.")
                elif not m["lct"]:
                    erros.append("Auto sem lançamento (Lcto) no contrato.")
                elif not all(f.get(k) for k in ("filial_emissao", "filial_financeira", "banco")):
                    erros.append("Preencha filial de emissão, filial financeira e banco.")
                elif f.get("codigo", "").strip().upper() not in CLIENTES:
                    return render_template("nenhum_registro.html", m=m)
            elif tipo == "AVULSO":
                if m["lct"]:
                    erros.append("Cancele o Lcto do contrato antes de faturar como avulso.")
                elif not all(f.get(k) for k in ("filial_financeira", "banco", "item")):
                    erros.append("Preencha filial financeira, banco e item.")
            else:
                erros.append("Selecione o tipo de faturamento.")
            if not erros:
                fid = f"FT-{len(db()['faturas']) + 1:04d}"
                cliente = CLIENTES.get(f.get("codigo", "").strip().upper()) if tipo == "PADRAO" else None
                db()["faturas"].append({
                    "id": fid, "multa": m["id"], "auto": m["auto"], "tipo": tipo, "valor": m["valor"],
                    "pagador": cliente["nome"] if cliente else m["motorista"],
                    "filial_emissao": f.get("filial_emissao", ""), "filial_financeira": f.get("filial_financeira"),
                    "banco": f.get("banco"), "item": f.get("item", ""),
                    "vencimento": (date.today() + timedelta(days=10)).isoformat(),
                    "boleto_gerado": False, "boleto_finalizado": False, "linha_digitavel": None,
                })
                m["faturado"] = True
                return redirect(url_for("ver_fatura", fid=fid))
        return render_template("faturamento.html", m=m, erros=erros, filiais_emissao=FILIAIS_EMISSAO,
                               filiais_financeiras=FILIAIS_FINANCEIRAS, bancos=BANCOS, itens=ITENS_AVULSO)

    @app.get("/faturas/<fid>")
    @exige_login
    def ver_fatura(fid: str):
        return render_template("fatura.html", f=fatura(fid), msg=request.args.get("msg"))

    @app.post("/faturas/<fid>/boleto")
    @exige_login
    def gerar_boleto(fid: str):
        f = fatura(fid)
        if not f["boleto_gerado"]:
            n = rnd.randint(10**9, 10**10 - 1)
            f["linha_digitavel"] = (f"00190.00009 0{n % 10000:04d}.{n // 10000 % 100000:05d} "
                                    f"99999.999999 1 {int(f['valor'] * 100):010d}")
            f["boleto_gerado"] = True
        return redirect(url_for("previa_boleto", fid=fid))

    @app.get("/faturas/<fid>/previa")
    @exige_login
    def previa_boleto(fid: str):
        f = fatura(fid)
        if not f["boleto_gerado"]:
            abort(409)
        return render_template("boleto.html", f=f)

    @app.post("/faturas/<fid>/finalizar")
    @exige_login
    def finalizar_boleto(fid: str):
        f = fatura(fid)
        if not f["boleto_gerado"]:
            abort(409)
        f["boleto_finalizado"] = True
        return redirect(url_for("ver_fatura", fid=fid, msg="Boleto finalizado."))

    # ---------------------------------------------------------------- e-mail
    def fatura_da_multa(m: dict) -> dict | None:
        return next((f for f in reversed(db()["faturas"]) if f["multa"] == m["id"]), None)

    @app.get("/multas/<int:mid>/email")
    @exige_login
    def tela_email(mid: int):
        m = multa(mid)
        return render_template("email.html", m=m, f=fatura_da_multa(m), msg=request.args.get("msg"))

    @app.post("/multas/<int:mid>/anexo")
    @exige_login
    def anexar(mid: int):
        m = multa(mid)
        f = fatura_da_multa(m)
        arquivo = request.files.get("arquivo")
        if not f or not f["boleto_finalizado"]:
            msg = "Não há boleto finalizado para este Auto."
        elif (not arquivo or not (arquivo.filename or "").lower().endswith(".pdf")
              or not arquivo.read().startswith(b"%PDF")):
            msg = "Envie o boleto em PDF."
        else:
            m["anexo"] = arquivo.filename
            m["documentos"].append(arquivo.filename)
            msg = "Anexo incluído."
        return redirect(url_for("tela_email", mid=mid, msg=msg))

    @app.post("/multas/<int:mid>/enviar")
    @exige_login
    def enviar(mid: int):
        m = multa(mid)
        if not m["anexo"]:
            return redirect(url_for("tela_email", mid=mid, msg="Inclua o boleto antes de enviar."))
        if m["email_sem_confirmacao"]:
            # O servidor recebeu o pedido mas a tela nunca confirma: o e-mail
            # pode ou não ter saído. É o tipo de situação que exige conferência humana.
            return render_template("enviando.html", m=m)
        m["email_enviado"] = True
        db()["emails"].append({"auto": m["auto"], "para": m["email"], "anexo": m["anexo"]})
        return render_template("email_enviado.html", m=m)

    return app


def main() -> None:
    porta = int(os.getenv("PORTAL_PORTA", "5050"))
    print(f"Portal FrotaDemo em http://127.0.0.1:{porta}  (usuário: {USUARIO} / senha: {SENHA})")
    criar_app().run(host="127.0.0.1", port=porta, debug=False)


if __name__ == "__main__":
    main()
