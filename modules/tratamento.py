"""Converte o JSON da API em DataFrame, sem alterar a estrutura (modo bruto)."""
from __future__ import annotations

import pandas as pd


def json_para_dataframe(dados: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(dados) if dados else pd.DataFrame()


def tratar_nulos(df: pd.DataFrame) -> pd.DataFrame:
    """Mantém vazio em vez de NaN, para o CSV abrir limpo no Excel e em ferramentas de BI."""
    return df.fillna("")