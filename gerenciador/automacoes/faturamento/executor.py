"""Executor das etapas do Faturamento no portal (Playwright). Todo seletor e clique fica aqui.

Cada etapa devolve um dicionário no formato que o fluxo espera (`situacao`,
`resultado_planilha`, `resultado`, `erro`...). O fluxo nunca toca no navegador; se a tela do
sistema mudar, só este arquivo muda. Abas, repetição, grade e popups vêm da base comum
(`nucleo/navegador.py`).
"""
from __future__ import annotations

from pathlib import Path

from playwright.sync_api import Browser, Playwright
from playwright.sync_api import TimeoutError as PWTimeout

from ...nucleo.config import Config
from ...nucleo.navegador import NavegadorPortal
from .regras import classificar_faturamento

ITEM_AVULSO = {"TAXA": "Taxa Administrativa (+)", "DESCONTO": "Desconto Especial (-)"}


class ExecutorFaturamento(NavegadorPortal):
    def __init__(self, pw: Playwright, cfg: Config, parametros: dict | None = None):
        super().__init__(pw, cfg)
        self._pdf_browser: Browser | None = None
        self.etapas.update({
            "PESQUISA": self.pesquisa, "CLASSIFICACAO": self.classificacao, "CONTRATO": self.contrato,
            "DOCUMENTOS": self.documentos,
            "FATURAMENTO": self.faturamento, "GERAR_BOLETO": self.gerar_boleto, "SALVAR_PDF": self.salvar_pdf,
            "FINALIZAR_BOLETO": self.finalizar_boleto, "ANEXO": self.anexo, "EMAIL": self.email,
        })

    def pesquisa(self, auto: str) -> dict:
        g = self.pesquisar_grade(auto)
        if g.situacao != "OK":
            return {"situacao": g.situacao, "erro": g.erro, "quantidade": g.ativas}
        c = g.unica
        if c["RECEITA"].upper().startswith("TÍTULO"):
            return {"situacao": "BOLETO_TITULO"}
        if "FATURA" in c["MOTORISTA"].upper():
            return {"situacao": "JA_FATURADO_LOTE"}
        if c["FATURADO"] == "Sim":
            return {"situacao": "JA_FATURADO"}
        lct = c.linha.locator("td").nth(g.colunas["LCTO"])
        check, x = lct.locator(".fa-check").count() > 0, lct.locator(".fa-times").count() > 0
        return {
            "situacao": "PROCESSAR", "filial": c["FILIAL"],
            "situacao_contrato": "COM_CONTRATO" if c["CONTRATO"] else "SEM_CONTRATO",
            "situacao_lct": "COM_LCT" if check and not x else "SEM_LCT" if x and not check else "LCT_DESCONHECIDO",
            "contrato": c["CONTRATO"],
        }

    def classificacao(self, filial: str, situacao_contrato: str, situacao_lct: str) -> dict:
        return classificar_faturamento(filial, situacao_contrato, situacao_lct)

    def documentos(self, auto: str, placa: str) -> dict:
        """Confere os Documentos da multa antes de faturar (só leitura)."""
        t = self.aba_temp(f"/multas/{self.ids[auto]}")
        if t.locator("#documentos").count() != 1:
            return {"situacao": "ERRO", "resultado_planilha": "Documentos não puderam ser lidos"}
        nomes = [n.strip() for n in t.locator("#documentos .documento").all_inner_texts()]
        boletos = [n for n in nomes if n.lower().startswith("boleto") and auto in n]
        if boletos:
            return {"situacao": "VERIFICAR", "resultado_planilha": "Boleto anterior anexado",
                    "detalhe": f"Nada foi faturado. Já está em Documentos: {boletos[0]}"}
        infracao = [n for n in nomes if auto in n or (placa and placa in n)]
        if len(infracao) != 1:
            return {"situacao": "VERIFICAR", "detalhe": "Nada foi faturado",
                    "resultado_planilha": "Mais de um Documento da Infração" if infracao
                    else "Falta Documento da Infração"}
        return {"situacao": "PROCESSAR"}

    def contrato(self, auto: str, acao_lct: str) -> dict:
        if acao_lct == "OK":
            return {"situacao": "PROCESSAR", "resultado": "SEM_ALTERACAO"}
        t = self.aba_temp(f"/multas/{self.ids[auto]}")
        if not t.locator("#abrir-contrato").count():
            return {"situacao": "ERRO", "resultado_planilha": "Auto sem contrato", "erro": "AUTO_SEM_CONTRATO"}
        url_contrato = t.locator("#abrir-contrato").get_attribute("href")
        if not url_contrato:
            return {"situacao": "ERRO", "resultado_planilha": "Auto sem contrato", "erro": "AUTO_SEM_CONTRATO"}
        self.abrir(t, url_contrato)
        status = t.locator("#lct-status").inner_text().strip()
        if acao_lct == "LANCAR":
            if status == "LANCADO":
                return {"situacao": "PROCESSAR", "resultado": "JA_COM_LCT"}
            t.click("#lancar-lcto")
            esperado, ok = "LANCADO", "LCT_LANCADO"
        else:
            if status == "NAO_LANCADO":
                return {"situacao": "PROCESSAR", "resultado": "JA_SEM_LCT"}
            t.click("#cancelar-lcto")
            esperado, ok = "NAO_LANCADO", "LCT_CANCELADO"
        self.carregou(t)
        if not t.locator("#lct-status").count():
            self.abrir(t, url_contrato)  # a tela não carregou: reabrir para CONFERIR (só leitura)
        confirmado = t.locator("#lct-status").count() and t.locator("#lct-status").inner_text().strip() == esperado
        if not confirmado:
            # Clicou, mas a tela não confirmou o Lcto esperado: o contrato pode ter sido salvo.
            # O fluxo grava Verificar "Contrato não confirmado" e nunca repete o clique.
            return {"situacao": "ERRO", "resultado": "RETORNO_NAO_CONFIRMADO", "interromper_lote": True,
                    "resultado_planilha": f"Lcto esperado: {esperado}"}
        return {"situacao": "PROCESSAR", "resultado": ok}

    def faturamento(self, auto: str, codigo_cliente: str, tipo_faturamento: str, filial_emissao: str,
                    filial_financeira: str, banco_fatura: str, tratamento_avulso: str) -> dict:
        t = self.aba_temp(f"/faturamento?multa={self.ids[auto]}")
        t.select_option("#tipo", tipo_faturamento)
        if tipo_faturamento == "PADRAO":
            t.fill("#codigo", codigo_cliente)
            t.select_option("#filial-emissao", filial_emissao)
        else:
            t.select_option("#item", ITEM_AVULSO[tratamento_avulso])
            cliente = t.locator("#cliente-avulso").inner_text().strip().upper()
            if cliente != codigo_cliente.upper():   # só fatura para o cliente da planilha
                return {"situacao": "VERIFICAR", "resultado_planilha": "Cliente do Avulso Não Confirmado",
                        "detalhe": f"Nada foi faturado. Planilha: {codigo_cliente}; sistema: {cliente or 'não lido'}"}
        t.select_option("#filial-financeira", filial_financeira)
        t.select_option("#banco", banco_fatura)
        t.click("#gerar-fatura")
        self.carregou(t)
        if t.locator("#nenhum-registro").count():
            # Nada foi faturado; o fluxo manda a linha para Faturamento Manual.
            return {"situacao": "ERRO", "resultado_planilha": "Registro Inexistente", "erro": "CLIENTE_NAO_ENCONTRADO"}
        erros = t.locator(".mensagem-erro").all_inner_texts()
        if erros:  # o sistema recusou antes de gravar: estado conhecido
            return {"situacao": "ERRO", "resultado_planilha": "Falha ao Processar Faturamento | " + " | ".join(erros)}
        if "/faturas/FT-" in t.url:
            # A fatura foi criada. O número vem da URL, mesmo se a tela não terminar de carregar.
            return {"situacao": "PROCESSAR", "fatura": t.url.rsplit("/", 1)[-1].split("?")[0]}
        return {"situacao": "ERRO", "resultado": "FATURAMENTO_INDETERMINADO",
                "resultado_planilha": "Faturamento Pendente de Confirmação | Verificar antes de repetir"}

    def gerar_boleto(self, auto: str, fatura: str) -> dict:
        t = self.aba_temp(f"/faturas/{fatura}")
        t.click("#gerar-boleto")
        self.carregou(t)
        if not t.locator("#linha-digitavel").count():
            self.abrir(t, f"/faturas/{fatura}/previa")  # reabrir a prévia é só leitura
        if not t.locator("#linha-digitavel").count():
            return {"situacao": "ERRO", "resultado": "BOLETO_INDETERMINADO",
                    "resultado_planilha": "Boleto Pendente de Confirmação"}
        return {"situacao": "PROCESSAR"}

    def salvar_pdf(self, auto: str, fatura: str) -> dict:
        t = self.aba_aberta
        destino = self.cfg.pasta_boletos / f"boleto_{auto}_{fatura}.pdf"
        destino.parent.mkdir(parents=True, exist_ok=True)
        existia = destino.exists()
        if self._pdf_browser is None:  # page.pdf() exige headless; funciona mesmo com a demo visível
            self._pdf_browser = self.pw.chromium.launch(headless=True)
        pagina = self._pdf_browser.new_page()
        try:
            pagina.set_content(t.content(), wait_until="domcontentloaded")
            pagina.pdf(path=str(destino), format="A4")
        finally:
            pagina.close()
        conteudo = destino.read_bytes() if destino.exists() else b""
        valido = conteudo.startswith(b"%PDF") and len(conteudo) > 1000
        return {"situacao": "PROCESSAR" if valido else "ERRO", "auto": auto, "caminho_pdf": str(destino),
                "pdf_validado": valido, "arquivo_novo_confirmado": not existia}

    def finalizar_boleto(self, auto: str, fatura: str) -> dict:
        t = self.aba_aberta
        t.click("#finalizar-boleto")
        self.carregou(t)
        if not t.locator("#boleto-finalizado").count():
            self.abrir(t, f"/faturas/{fatura}")
        if t.locator("#boleto-finalizado").inner_text().strip() != "sim":
            return {"situacao": "ERRO", "resultado": "FINALIZACAO_INDETERMINADA",
                    "resultado_planilha": "Boleto Pendente de Finalização"}
        return {"situacao": "PROCESSAR"}

    def anexo(self, auto: str, caminho_boleto: str) -> dict:
        t = self.aba_temp(f"/multas/{self.ids[auto]}/email")
        nome = Path(caminho_boleto).name
        if t.locator("#anexo-atual").inner_text().strip() == nome:
            return {"situacao": "PROCESSAR", "resultado": "JA_ANEXADO", "boleto_encontrado": True}
        t.set_input_files("#arquivo-boleto", caminho_boleto)
        t.click("#incluir-anexo")
        self.carregou(t)
        if not t.locator("#anexo-atual").count():
            self.abrir(t, f"/multas/{self.ids[auto]}/email")
        if t.locator("#anexo-atual").inner_text().strip() != nome:
            msg = t.locator("#mensagem").inner_text() if t.locator("#mensagem").count() else ""
            return {"situacao": "ERRO", "resultado_planilha": f"Falha ao Anexar Boleto | {msg}".rstrip(" |")}
        return {"situacao": "PROCESSAR", "resultado": "ANEXO_OK", "boleto_encontrado": True}

    def email(self, auto: str) -> dict:
        t = self.aba_aberta
        para = t.locator("#EmailPara").input_value()
        if "@" not in para:
            return {"situacao": "ERRO", "resultado_planilha": "Falha no Email | Antes do envio | destinatário inválido"}
        t.click("#enviar-email")
        try:
            t.locator("#email-enviado").wait_for(timeout=self.cfg.timeout_envio_ms)
        except PWTimeout:
            # O clique em Enviar aconteceu e não veio confirmação. Repetir pode mandar
            # o mesmo boleto duas vezes ao cliente: a fila para para conferência.
            return {"situacao": "ERRO", "resultado": "ENVIO_EMAIL_INDETERMINADO",
                    "resultado_planilha": "Email Pendente de Confirmação | Verificar no sistema antes de repetir"}
        self.fechar_temp()
        return {"situacao": "PROCESSAR", "resultado": "EMAIL_OK", "email_enviado": True,
                "resultado_planilha": "Boleto Gerado e Enviado"}

    def fechar(self) -> None:
        if self._pdf_browser:
            self._pdf_browser.close()
        super().fechar()
