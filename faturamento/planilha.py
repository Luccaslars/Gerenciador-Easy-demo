"""Leitura e validação da planilha de entrada e gravação do resultado linha a linha.

- Colunas reconhecidas pelo nome, em qualquer posição (acentos, maiúsculas e
  pontuação são ignorados): Auto, Placa, Código e E-mail são obrigatórias.
- Cabeçalho repetido, coluna ausente ou Auto repetido bloqueiam a importação.
- Fórmulas nas colunas de identificação não são aceitas (a linha fica inválida).
- A planilha original nunca é alterada: o resultado vai para uma cópia, salva após cada linha.
"""
from __future__ import annotations

import re
import shutil
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill

from .fluxo import ConfirmacaoResultado, ItemFila

CAMPOS = {
    "auto": {"auto", "autoinfracao", "autodeinfracao"},
    "placa": {"placa"},
    "codigo": {"codigo", "codigocliente", "codigodocliente"},
    "email": {"email", "emailcliente", "emaildocliente"},
}
STATUS_DA_SITUACAO = {
    "PROCESSAR": "Concluída", "ERRO": "Erro", "JA_FATURADO": "Já faturado",
    "NAO_ENCONTRADO": "Verificar", "MAIS_DE_UM_RESULTADO": "Verificar", "MULTA_CANCELADA": "Verificar",
    "CONEXAO_PERDIDA": "Verificar", "VERIFICAR": "Verificar",
}
CORES = {"Concluída": "D6F5DC", "Já faturado": "DDEBFF", "Já processado": "DDEBFF", "Verificar": "FFF1C2",
         "Erro": "FFD8D3", "Dados insuficientes": "EEEEEE", "Fazer manualmente": "EEEEEE"}
RE_AUTO = re.compile(r"^[A-Z0-9-]{5,20}$")
RE_PLACA = re.compile(r"^[A-Z]{3}\d[A-Z0-9]\d{2}$")
RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class PlanilhaInvalida(ValueError):
    pass


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())


def _valor(celula) -> str | None:
    """Texto da célula, ou None se for fórmula (identificadores não aceitam fórmula)."""
    if celula.data_type == "f" or str(celula.value or "").startswith("="):
        return None
    return str(celula.value or "").strip()


@dataclass
class LinhaPlanilha:
    linha: int
    auto: str
    placa: str
    codigo: str
    email: str
    status: str  # Pendente | Dados insuficientes | Fazer manualmente

    def item(self) -> ItemFila:
        return ItemFila(self.linha, self.auto, self.placa, self.codigo)


class PlanilhaResultado:
    def __init__(self, entrada: Path, pasta_saida: Path):
        self.saida = pasta_saida / f"resultado_{entrada.stem}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        shutil.copy(entrada, self.saida)
        self.wb = load_workbook(self.saida)
        self.ws = self.wb.active
        self.colunas = self._mapear_cabecalho()
        ultima = self.ws.max_column
        self.col_status, self.col_resultado, self.col_detalhe = ultima + 1, ultima + 2, ultima + 3
        for col, nome in ((self.col_status, "Status"), (self.col_resultado, "Resultado"), (self.col_detalhe, "Detalhe")):
            self.ws.cell(row=1, column=col, value=nome).font = Font(bold=True)
        self.linhas = self._ler_linhas()
        for ln in self.linhas:
            self._escrever(ln.linha, ln.status, "" if ln.status == "Pendente" else self._motivo(ln), "")
        self.ws.auto_filter.ref = self.ws.dimensions
        self.wb.save(self.saida)

    def _mapear_cabecalho(self) -> dict[str, int]:
        encontrados: dict[str, int] = {}
        for cel in self.ws[1]:
            nome = _normalizar(cel.value)
            for campo, apelidos in CAMPOS.items():
                if nome in apelidos:
                    if campo in encontrados:
                        raise PlanilhaInvalida(f"Cabeçalho repetido para '{campo}'.")
                    encontrados[campo] = cel.column
        faltando = [c for c in CAMPOS if c not in encontrados]
        if faltando:
            raise PlanilhaInvalida(f"Colunas obrigatórias ausentes: {', '.join(faltando)}.")
        return encontrados

    def _ler_linhas(self) -> list[LinhaPlanilha]:
        linhas, vistos = [], set()
        for r in range(2, self.ws.max_row + 1):
            v = {c: _valor(self.ws.cell(row=r, column=col)) for c, col in self.colunas.items()}
            if not any(v.values()):
                continue
            auto, placa = (v["auto"] or "").upper(), (v["placa"] or "").upper()
            codigo, email = (v["codigo"] or "").upper(), (v["email"] or "")
            if auto and auto in vistos:
                raise PlanilhaInvalida(f"Auto repetido na planilha: {auto} (linha {r}).")
            vistos.add(auto)
            if v["auto"] is None or v["placa"] is None or not RE_AUTO.match(auto) or not RE_PLACA.match(placa):
                status = "Dados insuficientes"
            elif v["codigo"] is None or v["email"] is None or not codigo or not RE_EMAIL.match(email):
                status = "Fazer manualmente"
            else:
                status = "Pendente"
            linhas.append(LinhaPlanilha(r, auto, placa, codigo, email, status))
        return linhas

    @staticmethod
    def _motivo(ln: LinhaPlanilha) -> str:
        return {"Dados insuficientes": "Auto ou Placa ausente ou inválido",
                "Fazer manualmente": "Código ou E-mail ausente ou inválido"}.get(ln.status, "")

    def aptas(self) -> list[LinhaPlanilha]:
        return [ln for ln in self.linhas if ln.status == "Pendente"]

    def _escrever(self, linha: int, status: str, resultado: str, detalhe: str) -> None:
        cor = PatternFill("solid", fgColor=CORES[status]) if status in CORES else None
        for col, valor in ((self.col_status, status), (self.col_resultado, resultado), (self.col_detalhe, detalhe)):
            cel = self.ws.cell(row=linha, column=col, value=valor)
            if cor:
                cel.fill = cor

    def marcar(self, linha: int, status: str, resultado: str) -> None:
        self._escrever(linha, status, resultado, "")
        self.wb.save(self.saida)

    # --- interface Destino usada pelo fluxo -------------------------------------
    def conferir(self, item: ItemFila) -> bool:
        cel = self.ws.cell(row=item.linha, column=self.colunas["auto"]).value
        return str(cel or "").strip().upper() == item.auto

    def registrar(self, item: ItemFila, resultado: str, situacao: str, etapas: tuple[str, ...]) -> ConfirmacaoResultado:
        status = STATUS_DA_SITUACAO.get(situacao, "Erro")
        self._escrever(item.linha, status, resultado, " > ".join(etapas))
        self.wb.save(self.saida)
        confirmado = self.ws.cell(row=item.linha, column=self.col_status).value == status
        return ConfirmacaoResultado(item.linha, confirmado)
