"""
Configuração central. Tudo que é sensível ou específico do ambiente vem de variáveis de
ambiente (veja .env.example); nada é gravado no código.

Este módulo não tem efeitos colaterais ao ser importado: pastas só são criadas quando
`preparar_pastas` é chamada.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Config:
    base_url: str
    api_key: str
    saida_dir: Path
    log_dir: Path
    rede_dir: Path | None = None       # pasta compartilhada de destino (opcional)
    ca_bundle: str | None = None       # certificados extras para o TLS (cadeia intermediária)
    timeout_s: float = 30
    max_tentativas: int = 4
    espera_base_s: float = 2.0
    limite_dias_por_chamada: int = 31
    csv_encoding: str = "utf-8"
    csv_separador: str = ","

    def __repr__(self) -> str:  # a chave nunca aparece em log nem em traceback
        return f"Config(base_url={self.base_url!r}, api_key='***', saida_dir={self.saida_dir!r})"


def carregar_config() -> Config:
    faltando = [v for v in ("API_BASE_URL", "API_KEY") if not os.environ.get(v)]
    if faltando:
        raise RuntimeError(f"Defina as variáveis de ambiente: {', '.join(faltando)} (veja .env.example)")
    rede = os.environ.get("REDE_DIR")
    return Config(
        base_url=os.environ["API_BASE_URL"],
        api_key=os.environ["API_KEY"],
        saida_dir=Path(os.environ.get("SAIDA_DIR", BASE_DIR / "output")),
        log_dir=Path(os.environ.get("LOG_DIR", BASE_DIR / "logs")),
        rede_dir=Path(rede) if rede else None,
        ca_bundle=os.environ.get("CA_BUNDLE") or None,
    )


def preparar_pastas(cfg: Config) -> None:
    cfg.saida_dir.mkdir(parents=True, exist_ok=True)
    cfg.log_dir.mkdir(parents=True, exist_ok=True)