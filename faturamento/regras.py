"""Classificação do faturamento — função pura, sem navegador.

A grade de multas já informa duas coisas sobre o Auto:
- se ele está vinculado a um contrato (COM_CONTRATO / SEM_CONTRATO);
- se a multa já foi lançada no contrato (Lcto: COM_LCT / SEM_LCT).

A regra combina isso com a configuração da filial do Auto:

    filial marcada como avulsa ............ AVULSO   (motivo FILIAL_AVULSA)
    sem contrato .......................... AVULSO   (motivo SEM_CONTRATO)
    com contrato .......................... PADRÃO
    registro inexistente (fallback) ....... AVULSO   (motivo REGISTRO_INEXISTENTE)

E define o que fazer com o Lcto antes de faturar:

    PADRÃO precisa do Lcto ...... COM_LCT -> OK      SEM_LCT -> LANCAR
    AVULSO não pode ter Lcto .... COM_LCT -> CANCELAR SEM_LCT -> OK

A filial também decide filial de emissão, filial financeira, banco e se o avulso
leva taxa administrativa ou desconto. Os valores abaixo são fictícios; na versão
real eles vêm de uma configuração por filial.
"""
from __future__ import annotations

_PADRAO = {"filial_emissao": "Filial Centro", "filial_financeira": "FrotaDemo Locadora",
           "banco_fatura": "Banco Demo / CC 0001", "filial_avulsa": False, "tratamento_avulso": "TAXA"}

FILIAIS: dict[str, dict] = {
    "CENTRO": _PADRAO,
    "VALE": {**_PADRAO, "filial_emissao": "Filial Vale"},
    "LITORAL": {**_PADRAO, "filial_emissao": "Filial Litoral", "banco_fatura": "Banco Exemplo / CC 0002"},
    "ASSINATURA": {**_PADRAO, "filial_emissao": "", "filial_financeira": "FrotaDemo Assinaturas",
                   "filial_avulsa": True, "tratamento_avulso": "DESCONTO"},
}

ACAO_LCT = {
    ("PADRAO", "COM_LCT"): "OK", ("PADRAO", "SEM_LCT"): "LANCAR",
    ("AVULSO", "COM_LCT"): "CANCELAR", ("AVULSO", "SEM_LCT"): "OK",
}


def _erro(resultado_planilha: str, erro: str) -> dict:
    return {"situacao": "ERRO", "resultado_planilha": resultado_planilha, "erro": erro}


def classificar_faturamento(filial: str, situacao_contrato: str, situacao_lct: str,
                            motivo_avulso_forcado: str = "") -> dict:
    filial = str(filial or "").strip().upper()
    situacao_contrato = str(situacao_contrato or "").strip().upper()
    situacao_lct = str(situacao_lct or "").strip().upper()
    motivo_avulso_forcado = str(motivo_avulso_forcado or "").strip().upper()

    if motivo_avulso_forcado not in ("", "REGISTRO_INEXISTENTE"):
        return _erro("Motivo de classificação inválido", "MOTIVO_CLASSIFICACAO_INVALIDO")

    config = FILIAIS.get(filial)
    if config is None:
        return _erro(f"Verificar Filial | {filial}", "FILIAL_NAO_MAPEADA")

    if motivo_avulso_forcado == "REGISTRO_INEXISTENTE":
        tipo, motivo = "AVULSO", "REGISTRO_INEXISTENTE"
    elif config["filial_avulsa"]:
        tipo, motivo = "AVULSO", "FILIAL_AVULSA"
    elif situacao_contrato == "SEM_CONTRATO":
        tipo, motivo = "AVULSO", "SEM_CONTRATO"
    elif situacao_contrato == "COM_CONTRATO":
        tipo, motivo = "PADRAO", ""
    else:
        return _erro("Verificar Contrato", "SITUACAO_CONTRATO_DESCONHECIDA")

    acao_lct = ACAO_LCT.get((tipo, situacao_lct))
    if acao_lct is None:
        return _erro("Verificar Lct Contrato", "SITUACAO_LCT_DESCONHECIDA")

    return {
        "situacao": "PROCESSAR", "resultado_planilha": "",
        "tipo_faturamento": tipo, "motivo_avulso": motivo, "acao_lct": acao_lct,
        "filial_emissao": config["filial_emissao"], "filial_financeira": config["filial_financeira"],
        "banco_fatura": config["banco_fatura"], "tratamento_avulso": config["tratamento_avulso"],
    }
