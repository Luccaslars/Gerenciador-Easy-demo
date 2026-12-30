"""Fluxo e planilha do Cadastro de Multas (inclusive a NIC) com executor e destino falsos."""
from datetime import date, time

import pytest
from conftest import OK, DestinoFalso, ExecutorFalso

from gerenciador.automacoes.cadastro.ficha import FICHA, validar
from gerenciador.automacoes.cadastro.fluxo import FluxoCadastro, procurar_notificacoes
from gerenciador.nucleo.fluxo import ItemFila
from gerenciador.nucleo.planilha import ler_planilha

COMUM = {"placa": "RUA1A11", "enquadramento": "74550", "orgao": "100", "data_txt": "05/11/2026",
         "hora_txt": "14:20", "originaria": ""}
NIC = {"placa": "RUA3C33", "enquadramento": "50020", "orgao": "100", "originaria": "AUTO-0210",
       "valor_txt": "293,47"}


class Executor(ExecutorFalso):
    def padrao(self, etapa, p):
        return {
            "INCLUIR": {**OK, "enviado": True},
            "PESQUISA_ORIGINARIA": {**OK, "id_origem": "27", "placa_origem": "RUA3C33"},
        }.get(etapa) or super().padrao(etapa, p)


def pdf(pasta, nome):
    caminho = pasta / nome
    caminho.write_bytes(b"%PDF-1.4 ficticio")
    return caminho


def rodar(ex, pasta, *itens):
    destino = DestinoFalso()
    lote = FluxoCadastro(ex, destino, parametros={"pasta_aits": str(pasta)}).executar_lote(tuple(itens))
    return lote, destino


def test_cadastro_com_pdf(tmp_path):
    arquivo = pdf(tmp_path, "AUTO-0201.pdf")
    pdf(tmp_path, "AUTO-02010.pdf")   # outro AIT que começa igual: não conta
    ex = Executor()
    lote, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0201", COMUM))
    assert dest.gravados == [("AUTO-0201", "PROCESSAR", "Cadastrada")]
    assert ex.chamadas == ["PREPARACAO", "PESQUISA_AIT", "ABRIR_INCLUSAO", "PREENCHER", "ANEXAR", "INCLUIR",
                           "CONFIRMAR_CADASTRO"]
    assert ex.params("ANEXAR") == {"caminho": str(arquivo)}
    assert ex.params("PREENCHER") == {"auto": "AUTO-0201", "enquadramento": "74550", "orgao": "100", "nic": False,
                                      "data": "05/11/2026", "hora": "14:20", "placa": "RUA1A11", "valor": ""}
    assert lote.linhas[0].info == {"tipo": "Notificação", "notificacao": "AUTO-0201.pdf"}


def test_sem_pdf_cadastra_e_avisa(tmp_path):
    ex = Executor()
    _, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0202", COMUM))
    assert dest.gravados == [("AUTO-0202", "PROCESSAR", "Cadastrada | Anexar Notificação")]
    assert "ANEXAR" not in ex.chamadas


def test_falha_ao_anexar_nao_impede_o_cadastro(tmp_path):
    pdf(tmp_path, "AUTO-0201.pdf")
    ex = Executor(ANEXAR={"situacao": "ERRO", "resultado_planilha": "Anexar Notificação"})
    _, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0201", COMUM))
    assert dest.gravados == [("AUTO-0201", "PROCESSAR", "Cadastrada | Anexar Notificação")]


def test_pdfs_duplicados_e_enquadramento_curto_param_antes_do_portal(tmp_path):
    pdf(tmp_path, "AUTO-0203.pdf")
    pdf(tmp_path, "auto-0203 (2).PDF")
    ex = Executor()
    lote, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0203", COMUM),
                       ItemFila(4, "AUTO-0207", {**COMUM, "enquadramento": "7455"}))
    assert dest.gravados[0][1] == "VERIFICAR" and dest.gravados[0][2].startswith("Notificação Duplicada")
    assert dest.gravados[1][1:] == ("ERRO", "Enquadramento sem desdobramento")
    assert "PESQUISA_AIT" not in ex.chamadas and not lote.interrompido


@pytest.mark.parametrize("pesquisa,esperado", [
    ({"situacao": "JA_CADASTRADA", "placa": "RUA1A11"}, ("JA_FEITO", "Já Cadastrada")),
    ({"situacao": "JA_CADASTRADA", "placa": "RUA1011"}, ("JA_FEITO", "Já Cadastrada")),   # a mesma placa, antiga
    ({"situacao": "JA_CADASTRADA", "placa": "RUA4D44"}, ("VERIFICAR", "AIT cadastrado com outra placa")),
    ({"situacao": "JA_CADASTRADA", "placa": ""}, ("VERIFICAR", "AIT cadastrado, placa não conferida")),
    ({"situacao": "MULTA_CANCELADA"}, ("MULTA_CANCELADA", "Multa Cancelada")),
    ({"situacao": "CONEXAO_PERDIDA"}, ("CONEXAO_PERDIDA", "Conexão Perdida | etapa PESQUISA_AIT")),
    ({"situacao": "ERRO", "erro": "COLUNAS_AUSENTES"}, ("ERRO", "Erro na Pesquisa")),
])
def test_pesquisa_encerra_sem_cadastrar(tmp_path, pesquisa, esperado):
    ex = Executor(PESQUISA_AIT=pesquisa)
    lote, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0204", COMUM))
    assert dest.gravados[0][1:] == esperado and "INCLUIR" not in ex.chamadas and not lote.interrompido


@pytest.mark.parametrize("erro", ["Falta Órgão Autuador", "Verificar Placa"])
def test_erros_de_preenchimento_sao_repetiveis(tmp_path, erro):
    ex = Executor(PREENCHER=lambda p: {"situacao": "ERRO", "resultado_planilha": erro}
                  if p["auto"] == "AUTO-0205" else OK)
    lote, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0205", COMUM), ItemFila(4, "AUTO-0201", COMUM))
    assert dest.gravados[0][1:] == ("ERRO", erro) and dest.gravados[1][1] == "PROCESSAR"
    assert ex.chamadas.count("INCLUIR") == 1 and not lote.interrompido


def test_nic_completa(tmp_path):
    pdf(tmp_path, "NIC AUTO-0209.pdf")
    ex = Executor()
    lote, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0209", NIC))
    assert dest.gravados == [("AUTO-0209", "PROCESSAR", "NIC Cadastrada")]
    assert ex.chamadas[1:] == ["PESQUISA_AIT", "PESQUISA_ORIGINARIA", "ABRIR_NIC", "PREENCHER", "ANEXAR", "INCLUIR",
                               "CONFIRMAR_CADASTRO"]
    assert ex.params("PESQUISA_ORIGINARIA") == {"originaria": "AUTO-0210"}
    assert ex.params("ABRIR_NIC") == {"id_origem": "27"}
    assert ex.params("PREENCHER")["nic"] is True and ex.params("PREENCHER")["valor"] == "293,47"
    assert ex.params("CONFIRMAR_CADASTRO") == {"auto": "AUTO-0209", "placa": "RUA3C33"}
    assert lote.linhas[0].info["tipo"] == "NIC"


@pytest.mark.parametrize("originaria,esperado", [
    ({"situacao": "VERIFICAR", "resultado_planilha": "Cadastrar Originária"}, ("VERIFICAR", "Cadastrar Originária")),
    ({"situacao": "VERIFICAR", "resultado_planilha": "Originária com NIC"}, ("VERIFICAR", "Originária com NIC")),
    ({"situacao": "MULTA_CANCELADA"}, ("MULTA_CANCELADA", "Originária Cancelada")),
    ({**OK, "id_origem": "27", "placa_origem": "OUT0A00"},
     ("VERIFICAR", "Conferir Originária")),
])
def test_nic_sem_originaria_valida_nao_abre_a_tela(tmp_path, originaria, esperado):
    ex = Executor(PESQUISA_ORIGINARIA=originaria)
    lote, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0211", NIC))
    assert dest.gravados[0][1:] == esperado and "ABRIR_NIC" not in ex.chamadas and not lote.interrompido


def test_popup_desconhecido_no_incluir_vira_verificar_com_o_texto_no_detalhe(tmp_path):
    ex = Executor(INCLUIR={"situacao": "VERIFICAR", "resultado_planilha": "Popup desconhecido", "detalhe": "Aviso: ?"})
    lote, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0201", COMUM), ItemFila(4, "AUTO-0202", COMUM))
    assert dest.gravados[0][1:] == ("VERIFICAR", "Popup desconhecido") and dest.detalhes[0] == "Aviso: ?"
    assert len(dest.gravados) == 2 and not lote.interrompido


def test_pdf_que_cita_dois_aits_da_planilha_nao_serve_para_nenhum(tmp_path):
    pdf(tmp_path, "AUTO-0201 e AUTO-0202.pdf")
    ex = Executor()
    _, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0201", COMUM), ItemFila(4, "AUTO-0202", COMUM))
    assert [g[1:] for g in dest.gravados] == [("VERIFICAR", "Notificação com mais de um AIT no nome")] * 2
    assert "INCLUIR" not in ex.chamadas


def test_recusa_depois_do_incluir_vira_verificar_e_a_fila_segue(tmp_path):
    recusa = {"situacao": "ERRO", "resultado_planilha": "Sistema recusou | Auto já cadastrado."}
    ex = Executor(CONFIRMAR_CADASTRO=lambda p: recusa if p["auto"] == "AUTO-0201" else OK)
    lote, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0201", COMUM), ItemFila(4, "AUTO-0202", COMUM))
    assert dest.gravados[0][1] == "VERIFICAR"
    assert dest.gravados[0][2].startswith("Sistema recusou | Auto já cadastrado. | inclusão confirmada")
    assert dest.gravados[1][1] == "PROCESSAR" and not lote.interrompido


@pytest.mark.parametrize("resposta,motivo", [
    ({"situacao": "ERRO", "resultado": "CADASTRO_INDETERMINADO", "resultado_planilha": "Cadastro não confirmado"},
     "ESTADO_INDETERMINADO"),
    (RuntimeError("caiu"), "EXECUCAO_INDETERMINADA"),
])
def test_grade_sem_a_linha_ou_excecao_no_incluir_param_a_fila(tmp_path, resposta, motivo):
    etapa = "INCLUIR" if isinstance(resposta, Exception) else "CONFIRMAR_CADASTRO"
    ex = Executor(**{etapa: resposta})
    lote, dest = rodar(ex, tmp_path, ItemFila(3, "AUTO-0201", COMUM), ItemFila(4, "AUTO-0202", COMUM))
    assert lote.interrompido and lote.motivo == motivo and len(dest.gravados) == 1
    assert dest.gravados[0][2].startswith("Estado incerto")


def test_incluir_sem_marca_de_envio_para_a_fila(tmp_path):
    lote, _ = rodar(Executor(INCLUIR=OK), tmp_path, ItemFila(3, "AUTO-0201", COMUM))
    assert lote.motivo == "RETORNO_INVALIDO"


def test_procurar_notificacoes_com_borda(tmp_path):
    for nome in ("AUTO-0201.pdf", "AUTO-02010.pdf", "XAUTO-0201.pdf", "AUTO-0201_frente.pdf", "AUTO-0201.txt"):
        pdf(tmp_path, nome)
    assert [p.name for p in procurar_notificacoes(tmp_path, "AUTO-0201")] == ["AUTO-0201.pdf",
                                                                              "AUTO-0201_frente.pdf"]
    assert procurar_notificacoes(tmp_path / "nada", "AUTO-0201") == []
    assert procurar_notificacoes("", "AUTO-0201") == []


@pytest.mark.parametrize("dados,status", [
    ({"auto": "A1", "placa": "rua1a11", "enquadramento": "74550", "orgao": "100", "data": date(2026, 11, 5),
      "hora": time(9, 5)}, "Pendente"),
    ({"auto": "A1", "placa": "RUA1A11", "enquadramento": "74550", "orgao": "100", "data": "05/11/2026",
      "hora": "9:05"}, "Pendente"),
    ({"auto": "A1", "placa": "", "enquadramento": "74550", "orgao": "100", "data": "05/11/2026", "hora": "09:05"},
     "Dados insuficientes"),
    ({"auto": "A1", "placa": "RUA1A11", "enquadramento": "74550", "orgao": "100", "data": "05/11/2026",
      "hora": "25:00"}, "Dados insuficientes"),
    ({"auto": "A1", "placa": "RUA1A11", "enquadramento": "abc", "orgao": "100", "data": "05/11/2026",
      "hora": "09:05"}, "Dados insuficientes"),
    ({"auto": "A1", "placa": "RUA1A11", "enquadramento": "50020", "orgao": "100", "originaria": "a0",
      "valor": "293,47"}, "Pendente"),
    ({"auto": "A1", "placa": "RUA1A11", "enquadramento": "50020", "orgao": "100", "originaria": "A0",
      "valor": 10.555}, "Dados insuficientes"),
])
def test_validacao_da_planilha(dados, status):
    assert validar(dados)[0] == status
    if status == "Pendente" and not dados.get("originaria"):
        assert dados["placa"] == "RUA1A11" and dados["hora_txt"] == "09:05" and dados["data_txt"] == "05/11/2026"


def test_planilha_de_exemplo_e_pdfs(tmp_path):
    caminho, params = FICHA.gerar_exemplo(tmp_path, False)
    pdfs = sorted((tmp_path / "aits").glob("*.pdf"))
    assert params == {"pasta_aits": str(tmp_path / "aits")} and pdfs
    assert all(p.read_bytes().startswith(b"%PDF") for p in pdfs)
    leitura = ler_planilha(caminho, FICHA.perfil)
    assert leitura.linha_cabecalho == 2
    por_auto = {ln.auto: ln for ln in leitura.linhas}
    assert all(ln.status == "Pendente" for ln in leitura.linhas)
    assert por_auto["AUTO-0209"].dados["originaria"] == "AUTO-0210"
    assert por_auto["AUTO-0201"].dados["hora_txt"] == "14:20"


def test_cabecalho_alternativo_na_linha_1(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(["Placa", "Série/AIT", "Código do Enquadramento", "Código do Órgão Autuador",
                      "Data da Infração", "Horário", "AIT Originária"])
    wb.active.append(["RUA1A11", "AUTO-1", "74550", "100", "05/11/2026", "10:00", None])
    wb.save(tmp_path / "c.xlsx")
    leitura = ler_planilha(tmp_path / "c.xlsx", FICHA.perfil)
    assert leitura.linha_cabecalho == 1 and leitura.linhas[0].status == "Pendente"
