"""Regra única de "código ou Status -> como aparece na tela": etiqueta e grupo de filtro da Situação, contagem das
pílulas, nome legível das etapas e frase do fim da fila. Sem widgets e sem Qt; importar não executa nenhuma operação.

Também mora aqui o que a pessoa faz com cada pendência ("O que fazer") e se a linha pode ser repetida. A planilha de
resultado não muda: o Status real da linha continua guardado, e a tela só o mostra de um jeito uniforme.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

SITUACOES_MANUAIS = ("Dados insuficientes", "Fazer manualmente")   # trabalho manual antes da fila
ROTULO_MANUAL = "Manual"
ROTULO_VERIFICAR, ROTULO_PRONTA = "Verificar", "Pronta"
CONFIRMAR_LANCAMENTO = "Confirmar Lançamento"   # Status próprio da Despesa: também pede conferência
NA_FILA = "Na fila"

#: o que a tabela mostra para uma linha apta que ainda não rodou ("Pronta para cadastrar")
VERBO_PRONTA = {"CADASTRO": "cadastrar", "DESPESA": "lançar", "FATURAMENTO": "faturar"}
#: Situação da linha que está rodando agora
EM_ANDAMENTO = {"CADASTRO": "Cadastrando…", "DESPESA": "Lançando…", "FATURAMENTO": "Faturando…"}

#: etapa da fila -> texto da tela (o mesmo na faixa, na tela da automação e no widget)
ETAPAS = {
    "PREPARACAO": "Preparando o portal", "PESQUISA": "Pesquisando o Auto", "PESQUISA_AIT": "Pesquisando o AIT",
    "PESQUISA_ORIGINARIA": "Pesquisando a multa originária", "PESQUISA_DESPESA": "Pesquisando a despesa",
    "CLASSIFICACAO": "Classificando a multa", "ABRIR_DETALHES": "Abrindo os detalhes",
    "ABRIR_INCLUSAO": "Abrindo a inclusão", "ABRIR_NIC": "Abrindo a NIC", "PREENCHER": "Preenchendo o formulário",
    "ALTERAR": "Salvando a alteração", "INCLUIR": "Incluindo a multa", "ANEXAR": "Anexando a notificação",
    "CONFIRMAR_CADASTRO": "Conferindo o cadastro na grade", "CONFIRMAR_DESPESA": "Conferindo o número da despesa",
    "RECONFERIR_DESPESA": "Pesquisando a despesa de novo", "CONTRATO": "Lançando no contrato",
    "DOCUMENTOS": "Conferindo os documentos", "LER_DESPESA": "Lendo a despesa já lançada",
    "CONFERIR_LANCADA": "Conferindo a despesa lançada",
    "FATURAMENTO": "Gerando a fatura", "GERAR_BOLETO": "Gerando o boleto", "SALVAR_PDF": "Salvando o PDF do boleto",
    "FINALIZAR_BOLETO": "Finalizando o boleto", "ANEXO": "Anexando o boleto", "EMAIL": "Enviando o e-mail",
    "RECUPERAR_AMBIENTE": "Voltando à tela inicial",
}

#: motivo do fim da fila (ResultadoLote.motivo) e estado do histórico -> frase da tela
FRASES = {
    "FILA_CONCLUIDA": "Finalizada", "PARADA_SOLICITADA": "Parada", "FILA_VAZIA": "Fila vazia",
    "LIMITE_ATINGIDO": "Limite atingido", "PREPARACAO_FALHOU": "Preparação do portal falhou",
    "RETORNO_INVALIDO": "Retorno inválido", "EXECUCAO_INDETERMINADA": "Execução indeterminada",
    "ESTADO_INDETERMINADO": "Estado indeterminado", "RECUPERACAO_NAO_CONFIRMADA": "Recuperação não confirmada",
    "REGISTRO_EXECUCAO_NAO_CONFIRMADO": "Registro da execução não confirmado",
    "RESULTADO_NAO_REGISTRADO": "Resultado não registrado", "LINHA_ALTERADA": "Linha alterada",
    "EMAIL_NAO_CONFIRMADO": "E-mail não confirmado", "DESPESA_DIFERENTE": "Despesa diferente da planilha",
    "EM_ANDAMENTO": "Em andamento sem confirmação", "RESULTADO_PENDENTE": "Resultado não gravado",
    "RECUPERACAO_PENDENTE": "Recuperação pendente",
}
_CODIGO = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+")   # palavra_com_sublinhado nunca é texto de tela

#: estado do widget e do cabeçalho no fim da fila
FILA_CONCLUIDA, FILA_PARADA = "Finalizada", "Parada"
INTERROMPIDA = "Interrompida: confira antes de continuar"


def texto_legivel(codigo: str) -> str:
    """Código interno -> texto da tela: a frase conhecida ou, para um código desconhecido, "_" vira espaço e só a
    primeira letra fica maiúscula. Texto que não é código não muda."""
    texto = str(codigo or "").strip()
    if texto in FRASES:
        return FRASES[texto]
    if texto in ETAPAS:
        return ETAPAS[texto]
    if _CODIGO.fullmatch(texto):
        return texto.replace("_", " ").capitalize()
    return texto


def mensagem_legivel(mensagem: str) -> str:
    """Mensagem que é só um código, ou que termina em ": CÓDIGO", sai legível; o resto não muda."""
    texto = str(mensagem or "")
    if _CODIGO.fullmatch(texto.strip()):
        return texto_legivel(texto)
    return re.sub(r"(?<=: )([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+)(?=\.?$)",
                  lambda m: texto_legivel(m.group(1)), texto)


def nome_etapa(etapa: str) -> str:
    return ETAPAS.get(etapa) or texto_legivel(etapa)


def plural(n: int, singular: str, varios: str) -> str:
    """'N <palavra>' concordado: plural(1, 'linha', 'linhas') -> '1 linha'; 0 vai no plural."""
    return f"{n} {singular if n == 1 else varios}"


def texto_da_celula(chave: str, valor: object) -> str:
    """Valor da planilha -> texto da tabela: data em dd/mm/aaaa e valor em reais (R$ 1.234,56)."""
    if valor is None:
        return ""
    if hasattr(valor, "strftime"):
        return valor.strftime("%d/%m/%Y")
    if chave == "valor" and not isinstance(valor, bool):
        try:
            numero = Decimal(str(valor).strip())
        except InvalidOperation:
            return str(valor)   # texto inválido aparece como está: a validação da linha já aponta o erro
        return "R$ " + f"{numero:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return str(valor)


def rotulo_da_situacao(status: str) -> str:
    """Etiqueta da coluna Situação para o Status real da linha."""
    if status in SITUACOES_MANUAIS:
        return ROTULO_MANUAL
    if (status or "").startswith("Pronta para"):
        return ROTULO_PRONTA
    if (status or "").casefold().startswith("verificar"):
        return ROTULO_VERIFICAR
    if (status or "").startswith("Já "):   # "Já lançada <fornecedor> <vencimento> <valor>": a tela fica com o começo
        texto = " ".join(status.split()[:2])
        return texto[:-1] + "a" if texto.endswith("o") else texto
    return status


def categoria(status: str, ja_feito: str) -> str | None:
    """Grupo de filtro do Status real: prontas, manuais, fila, andamento, concluidas, erros, conferir, ja ou None
    (Pendente, Não selecionado: só aparecem em Todas)."""
    s = status or ""
    if s.startswith("Pronta para"):
        return "prontas"
    if s in SITUACOES_MANUAIS:
        return "manuais"
    if s == NA_FILA:
        return "fila"
    if s.endswith("…") and s in EM_ANDAMENTO.values():
        return "andamento"
    if s == "Concluída":
        return "concluidas"
    if s == "Erro":
        return "erros"
    if s.casefold().startswith("verificar") or s == CONFIRMAR_LANCAMENTO:
        return "conferir"
    if s == ja_feito or s.startswith("Já "):
        return "ja"
    return None


#: grupos que esperam uma pessoa depois da fila
PENDENTES = ("erros", "conferir")
#: ícone de cada grupo na coluna Situação
ICONE_DA_CATEGORIA = {"prontas": "circulo", "manuais": "mao", "fila": "relogio", "andamento": "iniciar",
                      "concluidas": "certo", "erros": "xis", "conferir": "alerta", "ja": "repetida"}
#: tom do texto e do ícone por grupo
TOM_DA_CATEGORIA = {"prontas": "neutro", "manuais": "manual", "fila": "neutro", "andamento": "informacao",
                    "concluidas": "sucesso", "erros": "erro", "conferir": "atencao", "ja": "destaque"}

RESOLVIDO = "Confira no portal e marque como Resolvido."
#: começo do Resultado -> (o que fazer, a linha pode ser repetida?)
O_QUE_FAZER = (
    ("Verificar Cadastro", "Cadastre a multa e rode a linha de novo.", True),
    ("Mais de um Resultado", "Confira no portal e faça à mão.", False),
    ("Multa Cancelada", RESOLVIDO, False),
    ("Originária Cancelada", RESOLVIDO, False),
    ("Originária com NIC", RESOLVIDO, False),
    ("Conexão Perdida", "Rode a linha de novo.", True),
    ("Boleto Titulo", RESOLVIDO, False),
    ("Verificar Filial", "Fature à mão no portal.", False),
    ("Faturamento Manual", "Fature à mão no portal.", False),
    ("Contrato não confirmado", "Confira o contrato e rode a linha de novo.", True),
    ("Boleto anterior anexado", "Confira o boleto em Documentos e marque como Resolvido.", False),
    ("Falta Documento da Infração", "Anexe o documento e rode a linha de novo.", True),
    ("Mais de um Documento", "Deixe um só documento e rode a linha de novo.", True),
    ("Cliente do Avulso", "Corrija o cliente no portal e rode a linha de novo.", True),
    ("Falta Órgão Autuador", "Corrija o órgão e rode a linha de novo.", True),
    ("Corrigir Nota Fiscal", "Corrija a nota fiscal e rode a linha de novo.", True),
    ("Popup desconhecido", "Veja o Detalhe e resolva o aviso antes de repetir.", True),
    ("Notificação Duplicada", "Deixe um só PDF e rode a linha de novo.", True),
    ("Notificação com mais de um", "Renomeie o PDF e rode a linha de novo.", True),
    ("AIT cadastrado", "Confira a placa no portal.", True),
    ("Conferir Originária", "Confira a multa originária.", True),
    ("Cadastrar Originária", "Cadastre a originária e rode a linha de novo.", True),
    ("Verificar Placa", "Confira a placa e rode a linha de novo.", True),
    ("Enquadramento sem desdobramento", "Corrija o código na planilha.", False),
    ("Enquadramento sem Descrição", "Confira o enquadramento no portal.", True),
    ("Estado incerto", "Se não foi feita, rode de novo; se foi, marque como Resolvido.", True),
)


def o_que_fazer(status: str, resultado: str, bloqueada: bool = False) -> tuple[str, bool]:
    """(orientação, pode repetir?) de uma linha com Erro ou Verificar. `bloqueada`: a fila espera a conferência dela."""
    if bloqueada:
        return "Confira no portal e libere a fila.", False
    for comeco, texto, repete in O_QUE_FAZER:
        if (resultado or "").casefold().startswith(comeco.casefold()):
            return texto, repete
    if status == "Erro":
        return "Corrija e rode a linha de novo.", True
    return RESOLVIDO, False


def tipo_da_pendencia(status: str, resultado: str) -> str:
    """Nome do grupo na caixa Tipo: o começo do Resultado, ou o Status quando o Resultado é um número."""
    comeco = (resultado or "").split(" | ", 1)[0].strip()
    return status if status == CONFIRMAR_LANCAMENTO or not comeco or comeco.isdigit() else comeco


def contar(statuses, ja_feito: str) -> dict[str, int]:
    """Quantas linhas há em cada grupo."""
    contagem = dict.fromkeys(("prontas", "manuais", "fila", "andamento", "concluidas", "erros", "conferir", "ja"), 0)
    for s in statuses:
        c = categoria(s, ja_feito)
        if c:
            contagem[c] += 1
    return contagem


def contagem_da_pilula(chave: str, total: int, contagem: dict[str, int]) -> int:
    """Número da pílula: Todas = total; Na fila inclui a linha em andamento; Pendências soma Erro (falha
    sem efeito no sistema) e Verificar (pode ter tido efeito, ou precisa de uma pessoa)."""
    if chave == "todas":
        return total
    if chave == "fila":
        return contagem["fila"] + contagem["andamento"]
    if chave == "pendencias":
        return sum(contagem[g] for g in PENDENTES)
    return contagem[chave]


def corresponde(chave: str, status: str, ja_feito: str) -> bool:
    """A linha com este Status aparece no filtro `chave`?"""
    if chave == "todas":
        return True
    c = categoria(status, ja_feito)
    if chave == "fila":
        return c in ("fila", "andamento")
    if chave == "pendencias":
        return c in PENDENTES
    return c == chave


def resumo(concluidas: int, erros: int, conferir: int, ja: int = 0, ja_rotulo: str = "") -> str:
    """"N concluídas · M erros" (+ "K verificar" e "J já feitas" quando houver): o mesmo texto no widget, no
    cabeçalho da automação e na notificação do fim da fila."""
    partes = [plural(concluidas, "concluída", "concluídas"), plural(erros, "erro", "erros")]
    if conferir:
        partes.append(f"{conferir} {ROTULO_VERIFICAR.lower()}")
    if ja:
        partes.append(f"{ja} {rotulo_da_situacao(ja_rotulo).lower()}{'' if ja == 1 else 's'}")
    return " · ".join(partes)


def fim_da_fila(motivo: str, interrompido: bool) -> tuple[str, str]:
    """(estado, tom) do fim da fila, como o widget e o cabeçalho mostram."""
    if motivo == "PARADA_SOLICITADA":
        return FILA_PARADA, "neutro"
    if interrompido:
        return INTERROMPIDA, "erro"
    return FILA_CONCLUIDA, "sucesso"
