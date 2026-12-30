"""Ficha do Faturamento: planilha, Status e planilha de exemplo."""
from __future__ import annotations

import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from ...nucleo.planilha import Coluna, PerfilPlanilha
from ..base import Ficha
from .fluxo import FluxoFaturamento

RE_AUTO = re.compile(r"^[A-Z0-9-]{5,20}$")
RE_PLACA = re.compile(r"^[A-Z]{3}\d[A-Z0-9]\d{2}$")
RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validar(d: dict) -> tuple[str, str]:
    auto, placa = str(d.get("auto") or ""), str(d.get("placa") or "").upper()
    if d.get("auto") is None or d.get("placa") is None or not RE_AUTO.match(auto) or not RE_PLACA.match(placa):
        return "Dados insuficientes", "Auto ou Placa ausente ou inválido"
    codigo, email = str(d.get("codigo") or "").upper(), str(d.get("email") or "")
    if d.get("codigo") is None or d.get("email") is None or not codigo or not RE_EMAIL.match(email):
        return "Fazer manualmente", "Código ou E-mail ausente ou inválido"
    d["placa"], d["codigo"] = placa, codigo
    return "Pendente", ""


PERFIL = PerfilPlanilha(
    colunas=(
        Coluna("auto", ("Auto", "Auto Infração", "Auto de Infração", "Série/AIT"), identificador=True),
        Coluna("placa", ("Placa",), identificador=True),
        Coluna("codigo", ("Código", "Código Cliente", "Código do Cliente"), identificador=True),
        Coluna("email", ("E-mail", "Email", "E-mail Cliente", "E-mail do Cliente")),
    ),
    validar=validar,
)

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
    ("AUTO-0019", "RUB4N44", "C100", "financeiro@horizonte.example"),  # sem o documento da infração
    ("AUTO-0020", "RUB5P55", "C200", "contas@vidaplena.example"),      # já há um boleto deste Auto em Documentos
    ("AUTO-0021", "RUB6Q66", "C300", "adm@pedraalta.example"),         # avulso de outro cliente no sistema
    ("AUTO-0014", "", "C100", "financeiro@horizonte.example"),         # sem placa -> Dados insuficientes
    ("AUTO-0015", "RUA1A11", "", "financeiro@horizonte.example"),      # sem código -> Fazer manualmente
]
LINHA_INCERTA = ("AUTO-0013", "RUA3C33", "C300", "lucas.rocha@email.example")


def gerar_exemplo(pasta: Path, incerto: bool = False) -> tuple[Path, dict[str, str]]:
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / ("faturamento_incerto.xlsx" if incerto else "faturamento.xlsx")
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
    for col, largura in zip("ABCD", (12, 10, 9, 32), strict=True):
        ws.column_dimensions[col].width = largura
    wb.save(destino)
    return destino, {}


def _executor(pw, cfg, parametros):
    from .executor import ExecutorFaturamento
    return ExecutorFaturamento(pw, cfg, parametros)


FICHA = Ficha(
    chave="FATURAMENTO", nome="Faturamento", verbo="Iniciar faturamento", ja_feito="Já faturado",
    descricao="Fatura a multa (PADRÃO pelo contrato ou AVULSO), gera e finaliza o boleto, anexa e envia por e-mail.",
    perfil=PERFIL, colunas_tabela=(("placa", "Placa"), ("auto", "Série/AIT"), ("codigo", "Código")),
    fluxo=FluxoFaturamento, criar_executor=_executor, gerar_exemplo=gerar_exemplo,
    minutos_manuais=4.5, minutos_automacao=1,
)
