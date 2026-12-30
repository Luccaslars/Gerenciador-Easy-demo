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

# Cadastro de Multas: órgãos autuadores, enquadramentos e a frota (placa -> empresa)
ORGAOS = ["100 - DETRAN DEMO", "100100 - PREFEITURA DE VILA DEMO", "200 - DER DEMO", "300300 - RODOVIA DEMO"]
ENQUADRAMENTOS = {
    "74550": "Transitar em velocidade até 20% acima da máxima",
    "60501": "Estacionar em local proibido",
    "60502": "Estacionar em vaga de idoso sem credencial",
    "50020": "NIC - Não identificação do condutor (pessoa jurídica)",
    "51930": "Conduzir com equipamento obrigatório em desacordo",
}
#: enquadramento cujo valor o sistema ainda não tem: a automação não inclui a multa
ENQUADRAMENTOS_SEM_VALOR = ("51930",)
FROTA = {
    "RUA1A11": "FrotaDemo Locadora", "RUA2B22": "FrotaDemo Locadora", "RUA3C33": "FrotaDemo Locadora",
    "RUA4D44": "FrotaDemo Assinaturas", "RUC1A11": "FrotaDemo Locadora", "RUC2B22": "FrotaDemo Locadora",
    "RUC3C33": "FrotaDemo Assinaturas", "RUC4D44": "FrotaDemo Locadora", "RUC5E55": "FrotaDemo Locadora",
}

# Despesa: empresa financeira e fornecedores (o fornecedor é escolhido na tela do app)
EMPRESAS_DESPESA = ["FrotaDemo Locadora", "FrotaDemo Assinaturas"]
FORNECEDORES = ["F001 - Despachante Demo", "F002 - Assessoria Exemplo"]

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
    {"cliente": "C300", "auto": "AUTO-0003", "placa": "RUA3C33", "filial": "VALE", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Marina Souza", "faturado": False, "valor": 130.16,
     "email": "marina.souza@email.example"},
    {"cliente": "C100", "auto": "AUTO-0004", "placa": "RUA4D44", "filial": "ASSINATURA", "contrato": "CT-2001",
     "lct": True, "receita": "Multa de trânsito", "motorista": "Carlos Pereira", "faturado": False, "valor": 88.38,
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
    # AUTO-0019 não tem o documento da infração; AUTO-0020 já tem um boleto; AUTO-0021 é de outro cliente
    {"auto": "AUTO-0019", "placa": "RUB4N44", "filial": "CENTRO", "contrato": "CT-1019", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Nina Castro", "faturado": False, "valor": 130.16,
     "email": "financeiro@horizonte.example", "documentos": []},
    {"auto": "AUTO-0020", "placa": "RUB5P55", "filial": "CENTRO", "contrato": "CT-1020", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Otto Dias", "faturado": False, "valor": 195.23,
     "email": "contas@vidaplena.example", "documentos": ["AUTO-0020.pdf", "boleto_AUTO-0020_FT-0900.pdf"]},
    {"auto": "AUTO-0021", "placa": "RUB6Q66", "filial": "VALE", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Vera Campos", "faturado": False, "valor": 88.38,
     "email": "adm@pedraalta.example", "cliente": "C200"},
    # ---------------------------------------------------------------- Despesa (AUTO-01xx)
    {"auto": "AUTO-0101", "placa": "RUC1A11", "filial": "CENTRO", "contrato": "CT-1101", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Rafael Moura", "faturado": False, "valor": 195.23,
     "email": "", "orgao": "100 - DETRAN DEMO"},
    {"auto": "AUTO-0102", "placa": "RUC2B22", "filial": "CENTRO", "contrato": "CT-1102", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Lívia Prado", "faturado": False, "valor": 130.16,
     "email": "", "orgao": "100 - DETRAN DEMO", "despesa": 7001},           # já lançada
    {"auto": "AUTO-0104", "placa": "RUC3C33", "filial": "VALE", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Igor Santos", "faturado": False, "valor": 88.38,
     "email": "", "orgao": ""},                                             # sem órgão: o sistema avisa
    {"auto": "AUTO-0105", "placa": "RUC4D44", "filial": "CENTRO", "contrato": "CT-1105", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Beatriz Luz", "faturado": False, "valor": 293.47,
     "email": "", "orgao": "200 - DER DEMO", "exige_nota_fiscal": True},    # pede nota fiscal
    {"auto": "AUTO-0106", "placa": "RUC5E55", "filial": "LITORAL", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Caio Freitas", "faturado": False, "valor": 130.16,
     "email": "", "orgao": "300300 - RODOVIA DEMO", "despesa_atrasada": True},  # número demora a aparecer
    {"auto": "AUTO-0107", "placa": "RUC1A11", "filial": "CENTRO", "contrato": "CT-1107", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Rafael Moura", "faturado": False, "valor": 195.23,
     "email": "", "orgao": "100 - DETRAN DEMO", "cancelada": True},
    {"auto": "AUTO-0107", "placa": "RUC1A11", "filial": "CENTRO", "contrato": "CT-1107", "lct": True,
     "receita": "Multa de trânsito", "motorista": "Rafael Moura", "faturado": False, "valor": 195.23,
     "email": "", "orgao": "100 - DETRAN DEMO"},
    {"auto": "AUTO-0109", "placa": "RUC4D44", "filial": "CENTRO", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Duda Reis", "faturado": False, "valor": 88.38,
     "email": "", "orgao": "100 - DETRAN DEMO", "aviso_inesperado": True},   # popup que ninguém previu
    {"auto": "AUTO-0110", "placa": "RUC5E55", "filial": "CENTRO", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Enzo Luz", "faturado": False, "valor": 195.23,
     "email": "", "orgao": "100 - DETRAN DEMO", "despesa_sem_numero": True},  # lança e nunca mostra o número
    # ---------------------------------------------------------------- Cadastro (AUTO-02xx)
    {"auto": "AUTO-0214", "placa": "RUA4D44", "filial": "CENTRO", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "", "faturado": False, "valor": 195.23, "email": ""},
    {"auto": "AUTO-0216", "placa": "RUA2B22", "filial": "CENTRO", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "", "faturado": False, "valor": 195.23, "email": ""},
    {"auto": "AUTO-0204", "placa": "RUA1A11", "filial": "CENTRO", "contrato": "CT-1204", "lct": False,
     "receita": "Multa de trânsito", "motorista": "", "faturado": False, "valor": 195.23,
     "email": "", "orgao": "100 - DETRAN DEMO", "enquadramento": "74550"},  # já cadastrada
    {"auto": "AUTO-0208", "placa": "RUA2B22", "filial": "CENTRO", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "", "faturado": False, "valor": 130.16,
     "email": "", "orgao": "200 - DER DEMO", "enquadramento": "60501", "cancelada": True},
    {"auto": "AUTO-0210", "placa": "RUA3C33", "filial": "VALE", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "", "faturado": False, "valor": 195.23,
     "email": "", "orgao": "100 - DETRAN DEMO", "enquadramento": "74550",
     "data": "03/11/2026", "hora": "08:40"},                                # originária da NIC AUTO-0209
    {"auto": "AUTO-0212", "placa": "RUA4D44", "filial": "ASSINATURA", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "", "faturado": False, "valor": 130.16,
     "email": "", "orgao": "200 - DER DEMO", "enquadramento": "60501", "nic_gerada": True},
    # Cenário de estado incerto: o envio do e-mail não devolve confirmação
    {"cliente": "C300", "auto": "AUTO-0013", "placa": "RUA3C33", "filial": "VALE", "contrato": "", "lct": False,
     "receita": "Multa de trânsito", "motorista": "Lucas Rocha", "faturado": False, "valor": 195.23,
     "email": "lucas.rocha@email.example", "email_sem_confirmacao": True},
]


# Despesas lançadas antes da automação (a multa AUTO-0102 já aponta para a 7001)
DESPESAS_ANTIGAS = [{"auto": "AUTO-0102", "numero": 7001, "fornecedor": "F002 - Assessoria Exemplo",
                     "vencimento": "05/12/2026", "liquido": "130,16"}]


def estado_inicial() -> dict:
    """Cópia nova do 'banco' em memória (o portal reinicia limpo a cada execução)."""
    multas = copy.deepcopy(MULTAS)
    for i, m in enumerate(multas, start=1):
        m["id"] = i
        m.setdefault("email_sem_confirmacao", False)
        m.setdefault("cancelada", False)
        m.setdefault("expira_sessao", False)
        for chave, padrao in (("orgao", "100 - DETRAN DEMO"), ("enquadramento", "74550"), ("data", "01/11/2026"),
                              ("hora", "10:00"), ("despesa", None), ("despesa_atrasada", False),
                              ("exige_nota_fiscal", False), ("nota_fiscal", ""), ("nic", False), ("origem", None),
                              ("nic_gerada", False), ("aviso_inesperado", False),
                              ("despesa_sem_numero", False), ("notificacao", None), ("despesa_visivel_em", 0.0)):
            m.setdefault(chave, padrao)
        m.setdefault("documentos", [f"{m['auto']}.pdf"])
        m.setdefault("cliente", next((c for c, d in CLIENTES.items() if d["email"] == m["email"]), ""))
        m["anexo"] = None
        m["email_enviado"] = False
    return {"multas": multas, "faturas": [], "emails": [], "despesas": [],
            "despesas_antigas": copy.deepcopy(DESPESAS_ANTIGAS), "proxima_despesa": 8001}
