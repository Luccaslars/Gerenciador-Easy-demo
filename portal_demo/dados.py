"""Dados fictícios do portal de demonstração.

Nenhum dado aqui é real: autos, placas, filiais, clientes, bancos e valores foram
inventados apenas para exercitar os cenários da automação.
"""
from __future__ import annotations

import copy

CLIENTES = {
    "C100": {"nome": "Transportes Horizonte Ltda", "email": "financeiro@horizonte.example"},
    "C200": {"nome": "Clínica Vida Plena S/A", "email": "contas@vidaplena.example"},
    "C300": {"nome": "Construtora Pedra Alta", "email": "adm@pedraalta.example"},
}

FILIAIS_EMISSAO = ["Filial Centro", "Filial Vale", "Filial Litoral"]
FILIAIS_FINANCEIRAS = ["FrotaDemo Locadora", "FrotaDemo Assinaturas"]
BANCOS = ["Banco Demo / CC 0001", "Banco Exemplo / CC 0002"]
ITENS_AVULSO = ["Taxa Administrativa (+)", "Desconto Especial (-)"]

# Cada linha imita a grade de Multas: o sistema já mostra se o Auto tem contrato
# e se o lançamento (Lcto) da multa no contrato existe.
MULTAS = [
    # auto, placa, filial, contrato, lct, receita, motorista, faturado, email do cliente
    {"auto": "AUTO-0001", "placa": "RUA1A11", "filial": "CENTRO", "contrato": "CT-1001", "lct": True,
     "receita": "Multa de trânsito", "motorista": "João Silva", "faturado": False, "valor": 195.23,
     "email": "financeiro@horizonte.example"},
    {"auto": "AUTO-0002", "placa": "RUA2B22", "filial": "CENTRO", "contrato": "CT-1002", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Ana Costa", "faturado": False, "valor": 293.47,
     "email": "contas@vidaplena.example"},
    {"auto": "AUTO-0003", "placa": "RUA3C33", "filial": "VALE", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Marina Souza", "faturado": False, "valor": 130.16,
     "email": "marina.souza@email.example"},
    {"auto": "AUTO-0004", "placa": "RUA4D44", "filial": "ASSINATURA", "contrato": "CT-2001", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Carlos Pereira", "faturado": False, "valor": 88.38,
     "email": "carlos.pereira@email.example"},
    {"auto": "AUTO-0005", "placa": "RUA5E55", "filial": "CENTRO", "contrato": "CT-1005", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Juliana Lima", "faturado": False, "valor": 195.23,
     "email": "ju.lima@email.example"},
    {"auto": "AUTO-0006", "placa": "RUA1A11", "filial": "CENTRO", "contrato": "CT-1001", "lct": True,
     "receita": "Multa de trânsito", "motorista": "João Silva", "faturado": True, "valor": 880.41,
     "email": "financeiro@horizonte.example"},
    {"auto": "AUTO-0007", "placa": "RUA6F66", "filial": "VALE", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Fatura 7781 (lote)", "faturado": False, "valor": 130.16,
     "email": "lote@email.example"},
    {"auto": "AUTO-0008", "placa": "RUA7G77", "filial": "CENTRO", "contrato": "CT-1007", "lct": True,
     "receita": "Título AUTO-0008", "motorista": "Pedro Alves", "faturado": False, "valor": 293.47,
     "email": "contas@vidaplena.example"},
    # AUTO-0009 aparece duas vezes na grade (cadastro duplicado)
    {"auto": "AUTO-0009", "placa": "RUA8H88", "filial": "CENTRO", "contrato": "CT-1008", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Rita Melo", "faturado": False, "valor": 195.23,
     "email": "adm@pedraalta.example"},
    {"auto": "AUTO-0009", "placa": "RUA8H88", "filial": "CENTRO", "contrato": "CT-1008", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Rita Melo", "faturado": False, "valor": 195.23,
     "email": "adm@pedraalta.example"},
    {"auto": "AUTO-0011", "placa": "RUA9J99", "filial": "NOVA-FILIAL", "contrato": "CT-3001", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Bruno Dias", "faturado": False, "valor": 130.16,
     "email": "bruno.dias@email.example"},
    {"auto": "AUTO-0012", "placa": "RUA2B22", "filial": "LITORAL", "contrato": "CT-1012", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Ana Costa", "faturado": False, "valor": 88.38,
     "email": "contas@vidaplena.example"},
    # AUTO-0016 foi cadastrado duas vezes e o primeiro cadastro foi cancelado: vale a linha ativa
    {"auto": "AUTO-0016", "placa": "RUB1K11", "filial": "CENTRO", "contrato": "CT-1016", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Paula Nunes", "faturado": False, "valor": 130.16,
     "email": "financeiro@horizonte.example", "cancelada": True},
    {"auto": "AUTO-0016", "placa": "RUB1K11", "filial": "CENTRO", "contrato": "CT-1016", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Paula Nunes", "faturado": False, "valor": 130.16,
     "email": "financeiro@horizonte.example"},
    # AUTO-0017 só existe cancelado: nada a faturar
    {"auto": "AUTO-0017", "placa": "RUB2L22", "filial": "VALE", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Tiago Reis", "faturado": False, "valor": 88.38,
     "email": "tiago.reis@email.example", "cancelada": True},
    # Pesquisar AUTO-0018 derruba a sessão uma vez (como uma sessão que expira no meio do lote)
    {"auto": "AUTO-0018", "placa": "RUB3M33", "filial": "LITORAL", "contrato": "CT-1018", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Sofia Ramos", "faturado": False, "valor": 195.23,
     "email": "contas@vidaplena.example", "expira_sessao": True},
    # Cenário de estado incerto: o envio do e-mail não devolve confirmação
    {"auto": "AUTO-0013", "placa": "RUA3C33", "filial": "VALE", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Lucas Rocha", "faturado": False, "valor": 195.23,
     "email": "lucas.rocha@email.example", "email_sem_confirmacao": True},
]


def estado_inicial() -> dict:
    """Cópia nova do 'banco' em memória (o portal reinicia limpo a cada execução)."""
    multas = copy.deepcopy(MULTAS)
    for i, m in enumerate(multas, start=1):
        m["id"] = i
        m.setdefault("email_sem_confirmacao", False)
        m.setdefault("cancelada", False)
        m.setdefault("expira_sessao", False)
        m["anexo"] = None
        m["email_enviado"] = False
    return {"multas": multas, "faturas": [], "emails": []}
