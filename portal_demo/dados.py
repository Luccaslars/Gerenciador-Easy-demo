"""Dados fictícios do portal de demonstração.

Nenhum dado aqui é real: placas, clientes, CNPJs, CPFs e valores foram
inventados apenas para exercitar os cenários da automação.
"""
from __future__ import annotations

import copy
from datetime import date

CONTRATOS = [
    # Contratos corporativos (geram fatura PADRÃO quando cobrem a data da infração)
    {"numero": "CT-1001", "placa": "RUA1A11", "cliente": "Transportes Horizonte Ltda", "documento": "11.111.111/0001-11",
     "email": "financeiro@horizonte.example", "inicio": "2026-01-01", "fim": "2026-12-31", "modalidade": "CORPORATIVO"},
    {"numero": "CT-1002", "placa": "RUA2B22", "cliente": "Clínica Vida Plena S/A", "documento": "22.222.222/0001-22",
     "email": "contas@vidaplena.example", "inicio": "2026-03-01", "fim": "2026-09-30", "modalidade": "CORPORATIVO"},
    {"numero": "CT-1003", "placa": "RUA2B22", "cliente": "Construtora Pedra Alta", "documento": "33.333.333/0001-33",
     "email": "adm@pedraalta.example", "inicio": "2026-10-01", "fim": "2027-03-31", "modalidade": "CORPORATIVO"},
    {"numero": "CT-1004", "placa": "RUA3C33", "cliente": "Agro Campos Verdes", "documento": "44.444.444/0001-44",
     "email": "financeiro@camposverdes.example", "inicio": "2026-02-15", "fim": "2026-08-15", "modalidade": "CORPORATIVO"},
    # Locações avulsas (pessoa física, diárias) -> fatura AVULSA
    {"numero": "LA-5001", "placa": "RUA4D44", "cliente": "Marina Souza", "documento": "111.222.333-44",
     "email": "marina.souza@email.example", "inicio": "2026-06-10", "fim": "2026-06-20", "modalidade": "AVULSO"},
    {"numero": "LA-5002", "placa": "RUA4D44", "cliente": "Carlos Pereira", "documento": "555.666.777-88",
     "email": "carlos.pereira@email.example", "inicio": "2026-07-01", "fim": "2026-07-05", "modalidade": "AVULSO"},
    {"numero": "LA-5003", "placa": "RUA5E55", "cliente": "Juliana Lima", "documento": "999.888.777-66",
     "email": "ju.lima@email.example", "inicio": "2026-05-01", "fim": "2026-05-31", "modalidade": "AVULSO"},
]

# status: PENDENTE | FATURADO | ERRO (tentativa anterior falhou e pode ser repetida)
AUTOS = [
    {"ait": "AIT-90001", "placa": "RUA1A11", "data": "2026-04-12", "valor": 195.23, "orgao": "DER-DEMO", "infracao": "Excesso de velocidade até 20%", "status": "PENDENTE"},
    {"ait": "AIT-90002", "placa": "RUA2B22", "data": "2026-05-03", "valor": 293.47, "orgao": "DETRAN-DEMO", "infracao": "Avançar sinal vermelho", "status": "PENDENTE"},
    {"ait": "AIT-90003", "placa": "RUA2B22", "data": "2026-10-18", "valor": 130.16, "orgao": "PREF-DEMO", "infracao": "Estacionar em local proibido", "status": "PENDENTE"},
    {"ait": "AIT-90004", "placa": "RUA4D44", "data": "2026-06-14", "valor": 88.38, "orgao": "PREF-DEMO", "infracao": "Estacionamento rotativo irregular", "status": "PENDENTE"},
    {"ait": "AIT-90005", "placa": "RUA4D44", "data": "2026-07-03", "valor": 195.23, "orgao": "DER-DEMO", "infracao": "Excesso de velocidade até 20%", "status": "PENDENTE"},
    {"ait": "AIT-90006", "placa": "RUA3C33", "data": "2026-09-01", "valor": 293.47, "orgao": "DETRAN-DEMO", "infracao": "Uso de celular ao volante", "status": "PENDENTE"},  # sem contrato vigente -> pendência
    {"ait": "AIT-90007", "placa": "RUA5E55", "data": "2026-05-20", "valor": 130.16, "orgao": "PREF-DEMO", "infracao": "Parar sobre faixa de pedestres", "status": "PENDENTE"},
    {"ait": "AIT-90008", "placa": "RUA1A11", "data": "2026-08-22", "valor": 880.41, "orgao": "PRF-DEMO", "infracao": "Ultrapassagem proibida", "status": "FATURADO"},  # já faturado
    {"ait": "AIT-90009", "placa": "RUA3C33", "data": "2026-03-10", "valor": 195.23, "orgao": "DER-DEMO", "infracao": "Excesso de velocidade até 20%", "status": "ERRO"},  # erro anterior -> pode repetir
    {"ait": "AIT-90010", "placa": "RUA9Z99", "data": "2026-06-01", "valor": 130.16, "orgao": "PREF-DEMO", "infracao": "Estacionar em local proibido", "status": "PENDENTE"},  # placa fora da frota -> pendência
    {"ait": "AIT-90011", "placa": "RUA1A11", "data": "2026-11-02", "valor": 293.47, "orgao": "DETRAN-DEMO", "infracao": "Avançar sinal vermelho", "status": "PENDENTE"},
    {"ait": "AIT-90012", "placa": "RUA2B22", "data": "2026-09-30", "valor": 88.38, "orgao": "PREF-DEMO", "infracao": "Estacionamento rotativo irregular", "status": "PENDENTE"},
]


def estado_inicial() -> dict:
    """Cópia nova do 'banco' em memória (o portal reinicia limpo a cada execução)."""
    return {
        "contratos": copy.deepcopy(CONTRATOS),
        "autos": copy.deepcopy(AUTOS),
        "faturas": [],
    }


def hoje() -> date:
    return date.today()
