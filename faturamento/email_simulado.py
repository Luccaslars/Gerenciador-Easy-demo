"""Envio de e-mail simulado.

Na operação real o boleto vai por e-mail ao cliente. Aqui a mensagem é montada
do mesmo jeito (assunto, corpo, anexo PDF) e salva como arquivo .eml em
`saida/emails/` — dá para abrir no Outlook/Thunderbird e ver exatamente o que
seria enviado. Trocar por SMTP real é só substituir a função `enviar`.
"""
from __future__ import annotations

from email.message import EmailMessage
from pathlib import Path

from .modelos import Contexto

REMETENTE = "faturamento@frotademo.example"


def montar(ctx: Contexto) -> EmailMessage:
    auto, cls = ctx.auto, ctx.classificacao
    msg = EmailMessage()
    msg["From"] = REMETENTE
    msg["To"] = cls.contrato.email
    msg["Subject"] = f"Fatura {ctx.fatura} — Auto de infração {auto.ait} (placa {auto.placa})"
    msg.set_content(
        f"Olá, {cls.contrato.cliente}.\n\n"
        f"Segue o boleto referente ao auto de infração {auto.ait}, registrado em "
        f"{auto.data:%d/%m/%Y} para o veículo {auto.placa} ({auto.infracao}).\n\n"
        f"Valor: R$ {auto.valor:.2f}\nVencimento: {ctx.vencimento}\n"
        f"Referência: contrato {cls.contrato.numero} · fatura {ctx.fatura}\n\n"
        "Mensagem gerada automaticamente — ambiente de demonstração.\n"
    )
    msg.add_attachment(ctx.boleto_pdf.read_bytes(), maintype="application", subtype="pdf",
                       filename=ctx.boleto_pdf.name)
    return msg


def enviar(ctx: Contexto, pasta: Path) -> Path:
    msg = montar(ctx)
    destino = pasta / f"{ctx.auto.ait}_{ctx.fatura}.eml"
    destino.write_bytes(bytes(msg))
    return destino
