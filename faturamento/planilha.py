"""Leitura da planilha de entrada e gravação do resultado linha a linha.

A planilha original nunca é alterada: o resultado vai para uma cópia em `saida/`,
salva após cada item — se a execução cair no meio, nada do que já foi feito se perde.
"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill

from .modelos import ItemPlanilha, Resultado, Status

COLUNAS_RESULTADO = ["Status", "Mensagem", "Tipo", "Fatura", "Processado em"]
CORES = {
    Status.CONCLUIDO: "D6F5DC",
    Status.JA_FATURADO: "DDEBFF",
    Status.PENDENCIA: "FFF1C2",
    Status.ERRO: "FFD8D3",
}


class PlanilhaResultado:
    def __init__(self, entrada: Path, pasta_saida: Path):
        self.saida = pasta_saida / f"resultado_{entrada.stem}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        shutil.copy(entrada, self.saida)
        self.wb = load_workbook(self.saida)
        self.ws = self.wb.active
        cabecalho = [str(c.value or "").strip() for c in self.ws[1]]
        try:
            self.col_ait = cabecalho.index("AIT") + 1
        except ValueError as exc:
            raise ValueError("A planilha precisa ter uma coluna 'AIT' na primeira linha.") from exc
        self.col_inicio = len(cabecalho) + 1
        for i, nome in enumerate(COLUNAS_RESULTADO):
            cel = self.ws.cell(row=1, column=self.col_inicio + i, value=nome)
            cel.font = Font(bold=True)
        self.wb.save(self.saida)

    def itens(self) -> list[ItemPlanilha]:
        itens = []
        for linha in range(2, self.ws.max_row + 1):
            valor = self.ws.cell(row=linha, column=self.col_ait).value
            if valor and str(valor).strip():
                itens.append(ItemPlanilha(linha=linha, ait=str(valor).strip().upper()))
        return itens

    def gravar(self, r: Resultado) -> None:
        valores = [r.status.value, r.mensagem, r.tipo, r.fatura, datetime.now().strftime("%d/%m/%Y %H:%M:%S")]
        preenchimento = PatternFill("solid", fgColor=CORES[r.status])
        for i, v in enumerate(valores):
            cel = self.ws.cell(row=r.linha, column=self.col_inicio + i, value=v)
            cel.fill = preenchimento
        self.wb.save(self.saida)
