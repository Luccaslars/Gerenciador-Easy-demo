"""Ficha da Despesa: planilha (cabeçalho na linha 2, coluna Despesa recebe o número), fornecedor e exemplo."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from ...nucleo.planilha import Coluna, PerfilPlanilha
from ..base import Ficha, Parametro
from .fluxo import FluxoDespesa

FORNECEDORES = ("F001 - Despachante Demo", "F002 - Assessoria Exemplo")


def _data(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return datetime.strptime(str(v or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def _valor(v) -> Decimal | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        texto = str(v).strip()
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        valor = Decimal(texto)
    except InvalidOperation:
        return None
    # Nunca arredonda: mais de 2 casas é recusado
    return valor if valor > 0 and valor == valor.quantize(Decimal("0.01")) else None


def validar(d: dict) -> tuple[str, str]:
    if not d.get("auto"):
        return "Dados insuficientes", "Série/AIT ausente"
    valor, venc = _valor(d.get("valor")), _data(d.get("vencimento"))
    if valor is None:
        return "Dados insuficientes", "VALOR PAGO inválido (maior que zero, até 2 casas)"
    if venc is None:
        return "Dados insuficientes", "Data de Vencimento inválida"
    d["valor_txt"] = f"{valor:.2f}".replace(".", ",")
    d["vencimento_txt"] = venc.strftime("%d/%m/%Y")
    return "Pendente", ""


PERFIL = PerfilPlanilha(
    colunas=(
        Coluna("auto", ("Série/AIT", "AIT", "Auto"), identificador=True),
        Coluna("valor", ("VALOR PAGO", "Valor")),
        Coluna("vencimento", ("Data de Vencimento", "Vencimento")),
        Coluna("despesa", ("Despesa",)),
        Coluna("placa", ("Placa",), obrigatoria=False, identificador=True),
    ),
    validar=validar, linhas_cabecalho=(2,), coluna_resultado="despesa",
)

LINHAS_EXEMPLO = [
    # (AIT, placa, valor pago, vencimento)
    ("AUTO-0101", "RUC1A11", 195.23, date(2026, 12, 20)),   # lança e confirma o número
    ("AUTO-0102", "RUC2B22", 130.16, date(2026, 12, 20)),   # já tinha despesa
    ("AUTO-0103", "RUC9Z99", 88.38, date(2026, 12, 20)),    # não está no sistema
    ("AUTO-0104", "RUC3C33", 88.38, date(2026, 12, 21)),    # sistema avisa: falta órgão autuador
    ("AUTO-0105", "RUC4D44", 293.47, date(2026, 12, 22)),   # exigência fiscal: preenche a nota e confirma
    ("AUTO-0106", "RUC5E55", 130.16, date(2026, 12, 22)),   # número demora: reconfere pela pesquisa
    ("AUTO-0107", "RUC1A11", 195.23, date(2026, 12, 23)),   # cadastro antigo cancelado na grade
    ("AUTO-0109", "RUC4D44", 88.38, date(2026, 12, 23)),    # aviso que a automação não conhece: nunca recebe OK
    ("AUTO-0110", "RUC5E55", 195.23, date(2026, 12, 23)),   # enviada, mas o número não aparece
    ("AUTO-0108", "RUC2B22", 10.555, date(2026, 12, 23)),   # 3 casas: não roda (nunca arredonda)
]


def gerar_exemplo(pasta: Path, incerto: bool = False) -> tuple[Path, dict[str, str]]:
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / "despesa.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Despesas"
    ws.append(["Relação de multas pagas pelo despachante — dezembro/2026"])
    ws.append(["Série/AIT", "Placa", "VALOR PAGO", "Data de Vencimento", "Despesa"])
    for cel in ws[2]:
        cel.font = Font(bold=True)
    for ait, placa, valor, venc in LINHAS_EXEMPLO:
        ws.append([ait, placa, valor, venc, None])
        ws.cell(row=ws.max_row, column=4).number_format = "DD/MM/YYYY"
    for col, largura in zip("ABCDE", (14, 10, 12, 18, 12), strict=True):
        ws.column_dimensions[col].width = largura
    wb.save(destino)
    return destino, {"fornecedor": FORNECEDORES[0]}


def _executor(pw, cfg, parametros):
    from .executor import ExecutorDespesa
    return ExecutorDespesa(pw, cfg, parametros)


FICHA = Ficha(
    chave="DESPESA", nome="Despesa", verbo="Iniciar lançamento", ja_feito="Já lançada",
    descricao="Lança a despesa da multa paga e anota na planilha o número gerado pelo sistema.",
    perfil=PERFIL, colunas_tabela=(("placa", "Placa"), ("auto", "Série/AIT"), ("vencimento", "Vencimento")),
    fluxo=FluxoDespesa, criar_executor=_executor, gerar_exemplo=gerar_exemplo,
    status_da_situacao={"CONFIRMAR_LANCAMENTO": "Confirmar Lançamento"},
    minutos_manuais=2, minutos_automacao=25 / 60,
    parametros=(Parametro("fornecedor", "Fornecedor", "lista", FORNECEDORES,
                          "Fornecedor do lançamento (na produção vem de um arquivo local por computador)"),),
)
