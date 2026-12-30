"""Leitura e validação da planilha de entrada e gravação do resultado linha a linha.

Cada automação descreve a sua planilha num `PerfilPlanilha` (colunas, linha do cabeçalho,
validação de cada linha). As regras abaixo valem para todas:

- Colunas reconhecidas pelo nome, em qualquer posição (acentos, maiúsculas e pontuação
  são ignorados). Coluna obrigatória ausente, cabeçalho repetido ou Auto repetido
  bloqueiam a importação.
- Fórmulas nas colunas de identificação não são aceitas (a linha fica de fora).
- A planilha original nunca é alterada: o resultado vai para uma cópia, salva e relida
  depois de cada linha.
"""
from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .fluxo import ConfirmacaoResultado, ItemFila
from .texto import normalizar, so_letras_e_numeros

PENDENTE, NAO_SELECIONADO = "Pendente", "Não selecionado"
ETAPAS = "Etapas: "   # na coluna Detalhe: a explicação e, depois dela, o caminho percorrido
CORES = {"Concluída": "D6F5DC", "Erro": "FFD8D3", "Verificar": "FFF1C2",
         "Confirmar Lançamento": "FFF1C2", "Dados insuficientes": "EEEEEE",
         "Fazer manualmente": "EEEEEE", NAO_SELECIONADO: "F5F5F5"}
COR_JA_FEITO = "DDEBFF"


class PlanilhaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class Coluna:
    chave: str
    nomes: tuple[str, ...]                 # nomes aceitos no cabeçalho
    obrigatoria: bool = True
    identificador: bool = False            # fórmula recusada; valor lido como texto


@dataclass(frozen=True)
class PerfilPlanilha:
    colunas: tuple[Coluna, ...]
    #: devolve ("Pendente" | "Dados insuficientes" | "Fazer manualmente", motivo)
    validar: Callable[[dict[str, Any]], tuple[str, str]]
    linhas_cabecalho: tuple[int, ...] = (1,)   # tentadas nesta ordem
    coluna_resultado: str | None = None         # chave de uma coluna existente que recebe o Resultado
    nome_resultado: str = "Resultado"

    @property
    def chave_auto(self) -> str:
        return next(c.chave for c in self.colunas if c.chave == "auto")


@dataclass
class LinhaPlanilha:
    linha: int
    auto: str
    dados: dict[str, Any]
    status: str          # Pendente | Dados insuficientes | Fazer manualmente
    motivo: str = ""
    anterior: str = ""   # Status de uma rodada anterior (planilha de resultado reaproveitada)
    resultado_anterior: str = ""
    detalhe_anterior: str = ""   # só a explicação, sem as etapas

    @property
    def apta(self) -> bool:
        return self.status == PENDENTE and not self.anterior

    def assinatura(self, ignorar: str | None = None) -> tuple:
        """O que a tela mostrou desta linha: se mudar no arquivo depois de aberto, a fila não começa."""
        return tuple(sorted((k, str(v)) for k, v in self.dados.items() if k != ignorar and v is not None))

    def item(self) -> ItemFila:
        return ItemFila(self.linha, self.auto, dict(self.dados))


@dataclass
class LeituraPlanilha:
    linhas: list[LinhaPlanilha]
    colunas: dict[str, int]
    linha_cabecalho: int
    abas: list[str] = field(default_factory=list)
    aba: str = ""


def _valor(celula, identificador: bool) -> Any:
    """Valor da célula; None se for fórmula. Identificadores viram texto sem espaços nas pontas."""
    if celula.data_type == "f" or str(celula.value or "").startswith("="):
        return None
    if identificador:
        valor = celula.value
        if isinstance(valor, float) and valor.is_integer():
            valor = int(valor)
        return str(valor if valor is not None else "").strip()
    return celula.value


def _mapear(ws, perfil: PerfilPlanilha) -> tuple[int, dict[str, int]]:
    erros = []
    for linha in perfil.linhas_cabecalho:
        encontrados: dict[str, int] = {}
        for cel in ws[linha]:
            nome = normalizar(cel.value)
            for col in perfil.colunas:
                if nome and nome in {normalizar(n) for n in col.nomes}:
                    if col.chave in encontrados:
                        raise PlanilhaInvalida(f"Cabeçalho repetido para '{col.nomes[0]}' (linha {linha}).")
                    encontrados[col.chave] = cel.column
        faltando = [c.nomes[0] for c in perfil.colunas if c.obrigatoria and c.chave not in encontrados]
        if not faltando:
            return linha, encontrados
        erros.append(f"linha {linha}: faltam {', '.join(faltando)}")
    raise PlanilhaInvalida("Colunas obrigatórias ausentes (" + "; ".join(erros) + ").")


def _ler(ws, perfil: PerfilPlanilha, anteriores: dict[str, int | None] | None = None,
         ) -> tuple[int, dict[str, int], list[LinhaPlanilha]]:
    cabecalho, colunas = _mapear(ws, perfil)
    linhas: list[LinhaPlanilha] = []
    vistos: dict[str, int] = {}
    ant = anteriores or {}
    tipos = {c.chave: c for c in perfil.colunas}
    for r in range(cabecalho + 1, ws.max_row + 1):
        dados = {chave: _valor(ws.cell(row=r, column=col), tipos[chave].identificador)
                 for chave, col in colunas.items()}
        if not any(v not in (None, "") for v in dados.values()):
            continue
        auto = str(dados.get("auto") or "").upper()
        chave = so_letras_e_numeros(auto)   # "AB-123" e "AB123" são o mesmo Auto
        if chave and chave in vistos:
            raise PlanilhaInvalida(f"Auto repetido na planilha: {auto} (linhas {vistos[chave]} e {r}).")
        vistos[chave] = r
        dados["auto"] = auto if dados.get("auto") is not None else None
        status, motivo = perfil.validar(dados)
        anterior = resultado = detalhe = ""
        if ant.get("status"):
            anterior = str(ws.cell(row=r, column=ant["status"]).value or "").strip()
            if anterior in (PENDENTE, NAO_SELECIONADO, "Dados insuficientes", "Fazer manualmente"):
                anterior = ""   # não rodou: continua podendo entrar numa fila
            if anterior and ant.get("resultado"):
                resultado = str(ws.cell(row=r, column=ant["resultado"]).value or "")
            if anterior and ant.get("detalhe"):
                detalhe = str(ws.cell(row=r, column=ant["detalhe"]).value or "")
        linhas.append(LinhaPlanilha(r, auto, dados, status, motivo, anterior, resultado, sem_etapas(detalhe)))
    return cabecalho, colunas, linhas


def sem_etapas(detalhe: str) -> str:
    """A explicação da coluna Detalhe, sem o caminho das etapas."""
    return detalhe.split(ETAPAS, 1)[0].strip(" |")


def _anteriores(ws, cabecalho: int, colunas: dict[str, int], perfil: PerfilPlanilha) -> dict[str, int | None]:
    return {"status": _coluna_por_nome(ws, cabecalho, "Status"),
            "detalhe": _coluna_por_nome(ws, cabecalho, "Detalhe"),
            "resultado": colunas.get(perfil.coluna_resultado) if perfil.coluna_resultado
            else _coluna_por_nome(ws, cabecalho, perfil.nome_resultado)}


def _coluna_por_nome(ws, linha: int, nome: str) -> int | None:
    alvo = normalizar(nome)
    return next((c.column for c in ws[linha] if normalizar(c.value) == alvo), None)


def ler_planilha(caminho: Path, perfil: PerfilPlanilha, aba: str | None = None) -> LeituraPlanilha:
    """Leitura sem efeito (para a tela mostrar as linhas antes de rodar)."""
    wb = load_workbook(caminho)
    ws = wb[aba] if aba else wb.worksheets[0]
    cabecalho, colunas = _mapear(ws, perfil)
    cabecalho, colunas, linhas = _ler(ws, perfil, _anteriores(ws, cabecalho, colunas, perfil))
    abas = [w.title for w in wb.worksheets if w.title != ABA_RESUMO]
    return LeituraPlanilha(linhas, colunas, cabecalho, abas, ws.title)


ABA_RESUMO = "Resumo Gerenciador"


def nome_de_origem(entrada: Path) -> str:
    """Nome da planilha original, mesmo quando a fila continua de uma cópia ("resultado_x_<data>" -> "x")."""
    return re.sub(r"^resultado_(.+)_\d{8}_\d{6}_\d{6}$", r"\1", entrada.stem)


class PlanilhaResultado:
    """Cópia de resultado de uma execução. Implementa o `Destino` do fluxo."""

    def __init__(self, entrada: Path, pasta_saida: Path, perfil: PerfilPlanilha,
                 status_da_situacao: dict[str, str], *, aba: str | None = None,
                 selecionadas: set[int] | None = None, repetir: set[int] | None = None):
        """`repetir`: linhas que já têm resultado e a pessoa mandou rodar de novo; as outras ficam como estão."""
        pasta_saida.mkdir(parents=True, exist_ok=True)
        self.perfil, self.status_da_situacao = perfil, status_da_situacao
        self.saida = pasta_saida / f"resultado_{nome_de_origem(entrada)}_{datetime.now():%Y%m%d_%H%M%S_%f}.xlsx"
        shutil.copy(entrada, self.saida)
        self.wb = load_workbook(self.saida)
        if ABA_RESUMO in self.wb.sheetnames:
            del self.wb[ABA_RESUMO]
        self.ws = self.wb[aba] if aba else self.wb.worksheets[0]
        self.cabecalho, _ = _mapear(self.ws, perfil)
        self.col_status = self._coluna("Status")
        self.cabecalho, colunas = _mapear(self.ws, perfil)
        self.cabecalho, self.colunas, self.linhas = _ler(self.ws, perfil,
                                                         _anteriores(self.ws, self.cabecalho, colunas, perfil))
        for ln in self.linhas:
            if ln.linha in (repetir or ()):
                ln.anterior = ""
        self.col_resultado = (self.colunas[perfil.coluna_resultado] if perfil.coluna_resultado
                              else self._coluna(perfil.nome_resultado))
        self.col_detalhe = self._coluna("Detalhe")
        for ln in self.linhas:
            if ln.anterior or ln.linha in (repetir or ()):
                continue  # resultado de uma rodada anterior: preservado (na repetição, até a linha rodar de novo)
            if ln.status != PENDENTE:
                self._escrever(ln.linha, ln.status, ln.motivo, "")
            elif selecionadas is not None and ln.linha not in selecionadas:
                self._escrever(ln.linha, NAO_SELECIONADO, "", "")
            else:
                self._escrever(ln.linha, PENDENTE, "", "")
        self.selecionadas = selecionadas
        self.ws.auto_filter.ref = f"A{self.cabecalho}:{get_column_letter(self.ws.max_column)}{self.ws.max_row}"
        self.wb.save(self.saida)

    def _coluna(self, nome: str) -> int:
        existente = _coluna_por_nome(self.ws, self.cabecalho, nome)
        if existente:
            return existente
        col = self.ws.max_column + 1
        self.ws.cell(row=self.cabecalho, column=col, value=nome).font = Font(bold=True)
        return col

    def aptas(self) -> list[LinhaPlanilha]:
        return [ln for ln in self.linhas if ln.apta and (self.selecionadas is None or ln.linha in self.selecionadas)]

    def _escrever(self, linha: int, status: str, resultado: str, detalhe: str) -> None:
        cor = CORES.get(status) or (COR_JA_FEITO if status.startswith("Já") else None)
        preenchimento = PatternFill("solid", fgColor=cor) if cor else None
        for col, valor in ((self.col_status, status), (self.col_resultado, resultado), (self.col_detalhe, detalhe)):
            cel = self.ws.cell(row=linha, column=col, value=valor)
            if preenchimento:
                cel.fill = preenchimento

    def marcar(self, linha: int, status: str, resultado: str) -> None:
        self._escrever(linha, status, resultado, "")
        self.wb.save(self.saida)

    # --- interface Destino usada pelo fluxo -------------------------------------
    def conferir(self, item: ItemFila) -> bool:
        cel = self.ws.cell(row=item.linha, column=self.colunas["auto"]).value
        return str(cel or "").strip().upper() == item.auto

    def registrar(self, item: ItemFila, resultado: str, situacao: str, etapas: tuple[str, ...],
                  detalhe: str = "", complemento: str = "") -> ConfirmacaoResultado:
        status = self.status_da_situacao.get(situacao, "Erro")
        if complemento:
            status = f"{status} {complemento}"
        self._escrever(item.linha, status, resultado,
                       " | ".join(x for x in (detalhe, ETAPAS + " > ".join(etapas)) if x))
        self.wb.save(self.saida)
        # Relê do disco: só conta como gravado o que está no arquivo
        relido = load_workbook(self.saida, read_only=True)
        try:
            ws = relido[self.ws.title]
            confirmado = ws.cell(row=item.linha, column=self.col_status).value == status
        finally:
            relido.close()
        return ConfirmacaoResultado(item.linha, confirmado)

    def contagem(self) -> dict[str, int]:
        contagem: dict[str, int] = {}
        for ln in self.linhas:
            valor = self.ws.cell(row=ln.linha, column=self.col_status).value
            # "Já lançada Fornecedor 20/12/2026 R$130,16" conta como "Já lançada"
            valor = next((s for s in self.status_da_situacao.values() if str(valor or "").startswith(s + " ")), valor)
            if valor:
                contagem[valor] = contagem.get(valor, 0) + 1
        return contagem

    def gravar_resumo(self, titulo: str, motivo: str) -> None:
        ws = self.wb.create_sheet(ABA_RESUMO)
        ws.append([titulo])
        ws["A1"].font = Font(bold=True, size=13)
        ws.append([f"Gerado em {datetime.now():%d/%m/%Y %H:%M}", f"Fim: {motivo}"])
        ws.append([])
        ws.append(["Status", "Linhas"])
        for cel in ws[4]:
            cel.font = Font(bold=True)
        for status, n in sorted(self.contagem().items(), key=lambda kv: -kv[1]):
            ws.append([status, n])
        ws.column_dimensions["A"].width = 28
        self.wb.save(self.saida)
