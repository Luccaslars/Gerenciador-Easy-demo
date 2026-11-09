"""Configuração lida de variáveis de ambiente (com padrões para a demo)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Config:
    url_portal: str = os.getenv("PORTAL_URL", "http://127.0.0.1:5050")
    usuario: str = os.getenv("PORTAL_USUARIO", "demo")
    senha: str = os.getenv("PORTAL_SENHA", "demo123")
    pasta_saida: Path = Path(os.getenv("SAIDA", "saida"))
    headless: bool = True
    lentidao_ms: int = 0                 # desacelera cliques para gravar vídeo/GIF
    timeout_ms: int = 8_000
    max_tentativas: int = 3
    espera_base_s: float = 0.5           # backoff: 0.5s, 1s, 2s...
    dias_vencimento: int = 10
    minutos_manuais_por_item: float = 6  # estimativa usada no relatório de tempo economizado

    @property
    def pasta_boletos(self) -> Path:
        return self.pasta_saida / "boletos"

    @property
    def pasta_emails(self) -> Path:
        return self.pasta_saida / "emails"

    @property
    def pasta_evidencias(self) -> Path:
        return self.pasta_saida / "evidencias"

    @property
    def pasta_logs(self) -> Path:
        return self.pasta_saida / "logs"

    @property
    def banco(self) -> Path:
        return self.pasta_saida / "historico.sqlite3"

    def preparar_pastas(self) -> None:
        for p in (self.pasta_saida, self.pasta_boletos, self.pasta_emails, self.pasta_evidencias, self.pasta_logs):
            p.mkdir(parents=True, exist_ok=True)
