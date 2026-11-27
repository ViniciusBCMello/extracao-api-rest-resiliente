"""
Demo ponta a ponta, 100% local: sobe uma API fictícia e roda a extração de verdade.

Cenários:
  A) instabilidade: um 502, uma conexão derrubada e um 429 (com Retry-After). A extração
     repete só o que é transitório e termina bem, com os CSVs na pasta local e na "rede";
  B) chave inválida: o erro 401 não é repetido (uma requisição por base) e o processo
     termina com código de saída 1, que é o que o agendador enxerga;
  C) período maior que o limite da API: é dividido em janelas de até 31 dias.

Uso:  python demo_extracao_api.py      (requer: pip install pandas)
"""
from __future__ import annotations

import logging
import os
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd

from api_ficticia.servidor import REGISTROS_POR_DIA, iniciar
from config import carregar_config
from main import executar, montar_tarefas
from modules.cliente_api import ClienteApi
from modules.janelas import dividir_em_janelas

CHAVE = "chave-de-demonstracao"


def novo_cliente(cfg, chave: str) -> ClienteApi:
    # espera_base curta só para o demo não demorar; em produção vale o padrão (2s, 4s, 8s...)
    return ClienteApi(cfg.base_url, chave, max_tentativas=4, espera_base_s=0.05,
                      logger=logging.getLogger("extracao"))  # mesmo log da execução


def main() -> None:
    base = Path(tempfile.mkdtemp(prefix="demo_api_"))
    hoje = date.today()

    # ---------------- Cenário A ----------------
    print("A) API instável: 502 + conexão derrubada + 429 programados\n")
    httpd, url, estado = iniciar(CHAVE, {"/emitidos": [502, "descartar"], "/aprovados": [429]})
    os.environ.update(API_BASE_URL=url, API_KEY=CHAVE, SAIDA_DIR=str(base / "output"),
                      LOG_DIR=str(base / "logs"), REDE_DIR=str(base / "rede"))
    cfg = carregar_config()
    codigo = executar(cfg, hoje, cliente=novo_cliente(cfg, CHAVE))
    httpd.shutdown()

    assert codigo == 0, "a extração deveria ter terminado com sucesso"
    print("\n   Verificações:")
    for tarefa in montar_tarefas(hoje):
        esperado = tarefa.janela.dias * REGISTROS_POR_DIA
        for pasta in (cfg.saida_dir, cfg.rede_dir):
            linhas = len(pd.read_csv(pasta / tarefa.arquivo))
            assert linhas == esperado, f"{tarefa.arquivo}: {linhas} linhas, esperava {esperado}"
        print(f"   {tarefa.arquivo:<22} {esperado:>4} linhas (local e rede)")
    assert not list(cfg.rede_dir.glob(".*.tmp")), "sobrou arquivo temporário na pasta de rede"
    assert estado.contar("/emitidos") == 3 and estado.contar("/aprovados") == 3
    print(f"   requisições: /emitidos = {estado.contar('/emitidos')} (2 falhas + 1 sucesso), "
          f"/aprovados = {estado.contar('/aprovados')} (1 falha + 2 sucessos)")
    print("   sem arquivos temporários na pasta de rede; código de saída = 0")

    # ---------------- Cenário B ----------------
    print("\nB) Chave inválida\n")
    httpd, url, estado = iniciar(CHAVE)
    os.environ.update(API_BASE_URL=url, SAIDA_DIR=str(base / "output_b"), REDE_DIR=str(base / "rede_b"))
    cfg_b = carregar_config()
    codigo_b = executar(cfg_b, hoje, cliente=novo_cliente(cfg_b, "chave-errada"))
    httpd.shutdown()

    assert codigo_b == 1, "falha deveria resultar em código de saída 1"
    assert len(estado.requisicoes) == 3, "o 401 não deveria ser repetido"
    assert not list(cfg_b.saida_dir.glob("*.csv")), "não deveria ter gerado CSV"
    print(f"\n   Verificações: {len(estado.requisicoes)} requisições no total (nenhuma repetida), "
          "nenhum CSV gerado, código de saída = 1")

    # ---------------- Cenário C ----------------
    print("\nC) Período de 70 dias dividido em janelas de até 31 dias\n")
    httpd, url, estado = iniciar(CHAVE)
    cliente = ClienteApi(url, CHAVE)
    total = 0
    for janela in dividir_em_janelas(date(2026, 1, 1), date(2026, 3, 11)):
        registros = cliente.post_json("/emitidos", janela.para_api())
        total += len(registros)
        print(f"   {janela.inicio} a {janela.fim} ({janela.dias} dias): {len(registros)} registros")
    httpd.shutdown()
    assert total == 70 * REGISTROS_POR_DIA
    print(f"   total: {total} registros, sem lacunas e sem sobreposição")

    print("\nOK: extração verificada nos três cenários.")


if __name__ == "__main__":
    main()