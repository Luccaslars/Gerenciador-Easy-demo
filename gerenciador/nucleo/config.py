"""Configuração lida de variáveis de ambiente (com padrões para a demo)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    url_portal: str = field(default_factory=lambda: os.getenv("PORTAL_URL", "http://127.0.0.1:5050"))
    usuario: str = field(default_factory=lambda: os.getenv("PORTAL_USUARIO", "demo"))
    senha: str = field(default_factory=lambda: os.getenv("PORTAL_SENHA", "demo123"))
    pasta_saida: Path = Path("saida")
    headless: bool = True
    lentidao_ms: int = 0                 # desacelera cliques para gravar vídeo/GIF
    timeout_ms: int = 8_000
    timeout_envio_ms: int = 4_000        # quanto esperar a confirmação de um envio
    espera_base_s: float = 1.0           # reabrir página: espera 1s, depois 2s
    espera_reconferir_s: float = 1.5     # Despesa: espera antes de pesquisar de novo o número
    minutos_manuais_por_item: float = 6  # estimativa usada no relatório de tempo economizado

    @property
    def pasta_boletos(self) -> Path:
        return self.pasta_saida / "boletos"

    @property
    def pasta_evidencias(self) -> Path:
        return self.pasta_saida / "evidencias"

    @property
    def pasta_logs(self) -> Path:
        return self.pasta_saida / "logs"

    @property
    def pasta_resultados(self) -> Path:
        return self.pasta_saida / "resultados"

    @property
    def banco(self) -> Path:
        return self.pasta_saida / "historico.sqlite3"

    def preparar_pastas(self) -> None:
        for p in (self.pasta_saida, self.pasta_boletos, self.pasta_evidencias, self.pasta_logs, self.pasta_resultados):
            p.mkdir(parents=True, exist_ok=True)
