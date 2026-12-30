"""Ficha do Cadastro de Multas: planilha (cabeçalho na linha 2), pasta das notificações e exemplo."""
from __future__ import annotations

import re
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from ...nucleo.planilha import Coluna, PerfilPlanilha
from ..base import Ficha, Parametro
from .fluxo import FluxoCadastro

RE_DIGITOS = re.compile(r"^\d+$")
RE_HORA = re.compile(r"^(\d{1,2}):(\d{2})(?::\d{2})?$")


def _data(v) -> str:
    if isinstance(v, datetime):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, date):
        return v.strftime("%d/%m/%Y")
    try:
        return datetime.strptime(str(v or "").strip(), "%d/%m/%Y").strftime("%d/%m/%Y")
    except ValueError:
        return ""


def _hora(v) -> str:
    if isinstance(v, datetime):
        v = v.time()
    if isinstance(v, time):
        return v.strftime("%H:%M")
    m = RE_HORA.match(str(v or "").strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return ""
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def _valor(v) -> str:
    if v is None or isinstance(v, bool):
        return ""
    texto = str(v).strip()
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        return ""
    if valor <= 0 or valor != valor.quantize(Decimal("0.01")):   # nunca arredonda
        return ""
    return f"{valor:.2f}".replace(".", ",")


def validar(d: dict) -> tuple[str, str]:
    if not d.get("auto"):
        return "Dados insuficientes", "Série/AIT ausente"
    d["placa"] = str(d.get("placa") or "").upper()
    d["originaria"] = str(d.get("originaria") or "").upper()
    if not RE_DIGITOS.match(str(d.get("enquadramento") or "")):
        return "Dados insuficientes", "Código do Enquadramento ausente ou inválido"
    if not RE_DIGITOS.match(str(d.get("orgao") or "")):
        return "Dados insuficientes", "Código do Órgão Autuador ausente ou inválido"
    if d["originaria"]:
        # NIC: placa, data e hora vêm da multa originária; o valor vem da planilha
        d["valor_txt"] = _valor(d.get("valor"))
        if not d["valor_txt"]:
            return "Dados insuficientes", "NIC sem Valor da Infração válido (maior que zero, até 2 casas)"
        if d["originaria"] == d["auto"]:
            return "Dados insuficientes", "AIT Originário igual ao AIT da NIC"
        return "Pendente", ""
    if not d["placa"]:
        return "Dados insuficientes", "Placa ausente"
    d["data_txt"], d["hora_txt"] = _data(d.get("data")), _hora(d.get("hora"))
    if not d["data_txt"]:
        return "Dados insuficientes", "Data da Infração inválida"
    if not d["hora_txt"]:
        return "Dados insuficientes", "Hora da Infração inválida"
    return "Pendente", ""


PERFIL = PerfilPlanilha(
    colunas=(
        Coluna("placa", ("Placa",), identificador=True),
        Coluna("auto", ("Série/AIT", "AIT", "Auto"), identificador=True),
        Coluna("enquadramento", ("Código do Enquadramento", "Enquadramento"), identificador=True),
        Coluna("orgao", ("Código do Órgão Autuador", "Órgão Autuador"), identificador=True),
        Coluna("data", ("Data da Infração",)),
        Coluna("hora", ("Hora da Infração", "Horário da Infração", "Horario da Infracao", "Hora", "Horário")),
        Coluna("originaria", ("Série/AIT Originário", "AIT Originário", "AIT Originária", "Série/AIT Originária"),
               obrigatoria=False, identificador=True),
        Coluna("valor", ("Valor da Infração",), obrigatoria=False),
    ),
    validar=validar, linhas_cabecalho=(2, 1),
)

CABECALHO = ["Placa", "Série/AIT", "Código do Enquadramento", "Código do Órgão Autuador", "Data da Infração",
             "Hora da Infração", "Série/AIT Originário", "Valor da Infração"]
LINHAS_EXEMPLO = [
    # placa, AIT, enquadramento, órgão, data, hora, originária, valor — todos fictícios
    ("RUA1A11", "AUTO-0201", "74550", "100", date(2026, 11, 5), time(14, 20), None, None),   # novo, com PDF
    ("RUA2B22", "AUTO-0202", "60501", "200", date(2026, 11, 6), time(9, 5), None, None),     # sem PDF
    ("RUA3C33", "AUTO-0203", "60502", "100", date(2026, 11, 7), time(18, 45), None, None),   # dois PDFs
    ("RUA1A11", "AUTO-0204", "74550", "100", date(2026, 11, 1), time(10, 0), None, None),    # já cadastrada
    ("RUA2B22", "AUTO-0205", "74550", "999", date(2026, 11, 8), time(7, 30), None, None),    # órgão inexistente
    ("ZZZ9Z99", "AUTO-0206", "74550", "100", date(2026, 11, 9), time(11, 10), None, None),   # placa fora da frota
    ("RUA1A11", "AUTO-0207", "7455", "100", date(2026, 11, 9), time(16, 0), None, None),     # sem desdobramento
    ("RUA2B22", "AUTO-0208", "60501", "200", date(2026, 11, 2), time(13, 0), None, None),    # só cancelada
    ("RUA3C33", "AUTO-0209", "50020", "100", None, None, "AUTO-0210", "293,47"),             # NIC da 0210
    ("RUA1A11", "AUTO-0211", "50020", "100", None, None, "AUTO-0299", "195,23"),             # originária ausente
    ("RUA4D44", "AUTO-0213", "50020", "200", None, None, "AUTO-0212", "130,16"),             # originária já com NIC
    ("RUA2B22", "AUTO-0214", "74550", "100", date(2026, 11, 10), time(8, 15), None, None),   # no sistema, outra placa
    ("RUA1A11", "AUTO-0215", "50020", "100", None, None, "AUTO-0216", "195,23"),             # NIC de outro veículo
    ("RUA3C33", "AUTO-0217", "51930", "100", date(2026, 11, 11), time(17, 30), None, None),  # enquadramento sem valor
    ("RUA1A11", "AUTO-0218", "74550", "100", date(2026, 11, 12), time(12, 0), None, None),   # PDF cita dois AITs
]
# Notificações fictícias; AUTO-02010 existe só para provar que AUTO-0201 não casa com ele
PDFS_EXEMPLO = ["AUTO-0201.pdf", "AUTO-02010.pdf", "AUTO-0203.pdf", "AUTO-0203 (2).pdf", "NIC AUTO-0209.pdf",
                "AUTO-0218 e AUTO-0207.pdf"]


def _pdf_ficticio(texto: str) -> bytes:
    conteudo = f"BT /F1 14 Tf 72 720 Td ({texto}) Tj ET".encode()
    objetos = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
               b"/Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n" % len(conteudo) + conteudo + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    saida, posicoes = bytearray(b"%PDF-1.4\n"), []
    for i, obj in enumerate(objetos, start=1):
        posicoes.append(len(saida))
        saida += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(saida)
    saida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    saida += b"".join(b"%010d 00000 n \n" % p for p in posicoes)
    saida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, xref)
    return bytes(saida)


def gerar_exemplo(pasta: Path, incerto: bool = False) -> tuple[Path, dict[str, str]]:
    pasta.mkdir(parents=True, exist_ok=True)
    aits = pasta / "aits"
    aits.mkdir(exist_ok=True)
    for antigo in aits.glob("*.pdf"):
        antigo.unlink()
    for nome in PDFS_EXEMPLO:
        (aits / nome).write_bytes(_pdf_ficticio(f"Notificacao ficticia FrotaDemo - {Path(nome).stem}"))
    destino = pasta / "cadastro.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Cadastro"
    ws.append(["Notificações recebidas — novembro/2026 (dados fictícios)"])
    ws.append(CABECALHO)
    for cel in ws[2]:
        cel.font = Font(bold=True)
    for linha in LINHAS_EXEMPLO:
        ws.append(list(linha))
        ws.cell(row=ws.max_row, column=5).number_format = "DD/MM/YYYY"
        ws.cell(row=ws.max_row, column=6).number_format = "HH:MM"
    for col, largura in zip("ABCDEFGH", (10, 12, 22, 24, 16, 16, 20, 16), strict=True):
        ws.column_dimensions[col].width = largura
    wb.save(destino)
    return destino, {"pasta_aits": str(aits)}


def _executor(pw, cfg, parametros):
    from .executor import ExecutorCadastro
    return ExecutorCadastro(pw, cfg, parametros)


FICHA = Ficha(
    chave="CADASTRO", nome="Cadastro", verbo="Iniciar cadastro", ja_feito="Já cadastrada",
    descricao="Cadastra a multa (ou a NIC a partir da originária), anexa a notificação em PDF e confere na grade.",
    perfil=PERFIL, colunas_tabela=(("placa", "Placa"), ("auto", "Série/AIT"), ("enquadramento", "Enquadramento")),
    fluxo=FluxoCadastro, criar_executor=_executor, gerar_exemplo=gerar_exemplo,
    minutos_manuais=2.5, minutos_automacao=25 / 60,
    parametros=(Parametro("pasta_aits", "Pasta das notificações", "pasta",
                          ajuda="Pasta com os PDFs das notificações; o AIT tem de estar no nome do arquivo"),),
)
