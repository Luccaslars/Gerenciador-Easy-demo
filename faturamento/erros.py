"""Hierarquia de erros: o tipo do erro decide o que o pipeline faz com ele."""


class ErroAutomacao(Exception):
    """Falha técnica sem nova tentativa (ex.: tela inesperada após um envio)."""


class ErroTransitorio(ErroAutomacao):
    """Falha passageira (lentidão, 503, timeout). A etapa é repetida com espera crescente."""


class PortalIndisponivel(ErroTransitorio):
    """O portal respondeu com a página de 'serviço indisponível'."""


class Pendencia(Exception):
    """Regra de negócio impede o faturamento. Não adianta repetir: precisa de análise humana."""


class JaFaturado(Exception):
    """O auto já consta como faturado no portal. O item é pulado sem erro."""
