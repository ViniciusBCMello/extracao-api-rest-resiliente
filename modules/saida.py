"""Gravação dos CSVs e publicação na pasta compartilhada."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pandas as pd


def salvar_csv(df: pd.DataFrame, nome: str, pasta: Path, encoding: str = "utf-8", separador: str = ",") -> Path:
    """Grava num arquivo temporário e troca pelo definitivo: nunca fica um CSV pela metade."""
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / nome
    temporario = pasta / f".{nome}.tmp"
    df.to_csv(temporario, index=False, encoding=encoding, sep=separador, lineterminator="\r\n")
    os.replace(temporario, destino)
    return destino


def publicar_na_rede(arquivo: Path, rede_dir: Path) -> Path:
    """
    Copia para a pasta compartilhada de forma atômica: copia para um nome temporário e
    renomeia no fim. Quem lê a pasta (um dashboard, por exemplo) nunca encontra um
    arquivo incompleto.
    """
    rede_dir.mkdir(parents=True, exist_ok=True)
    destino = rede_dir / arquivo.name
    temporario = rede_dir / f".{arquivo.name}.tmp"
    shutil.copy2(arquivo, temporario)
    os.replace(temporario, destino)
    return destino