"""Logger com arquivo diário (execucao_AAAAMMDD.log) e saída no console."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path


def criar_logger(log_dir: Path, nome: str = "extracao", nivel: str = "INFO") -> logging.Logger:
    logger = logging.getLogger(nome)
    if logger.handlers:  # evita linhas duplicadas se for chamado de novo
        return logger
    logger.setLevel(getattr(logging, nivel.upper(), logging.INFO))
    formato = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    log_dir.mkdir(parents=True, exist_ok=True)
    arquivo = logging.FileHandler(log_dir / f"execucao_{datetime.now():%Y%m%d}.log", encoding="utf-8")
    console = logging.StreamHandler()
    for handler in (arquivo, console):
        handler.setFormatter(formato)
        logger.addHandler(handler)
    return logger