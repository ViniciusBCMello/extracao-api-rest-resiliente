"""
Orquestrador: extrai as bases EMITIDOS e APROVADOS, salva em CSV e publica na rede.

Cada base é independente: se uma falha, as outras continuam, e o processo termina com
código de saída diferente de zero. Isso importa para o agendador (Task Scheduler, cron),
que só enxerga o código de saída para saber se a execução deu certo.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date

from config import Config, carregar_config, preparar_pastas
from modules.cliente_api import ClienteApi
from modules.janelas import Janela, janela_atual, janela_mes_anterior
from modules.saida import publicar_na_rede, salvar_csv
from modules.tratamento import json_para_dataframe, tratar_nulos
from modules.utils import criar_logger


@dataclass(frozen=True)
class Tarefa:
    rotulo: str
    caminho_api: str
    janela: Janela
    arquivo: str


def montar_tarefas(hoje: date) -> list[Tarefa]:
    atual, anterior = janela_atual(hoje), janela_mes_anterior(hoje)
    return [
        Tarefa("EMITIDOS", "/emitidos", atual, "EMITIDOS.csv"),
        Tarefa(f"APROVADOS ({anterior.mes_pt})", "/aprovados", anterior, f"APROVADOS_{anterior.mes_pt}.csv"),
        Tarefa(f"APROVADOS ({atual.mes_pt})", "/aprovados", atual, f"APROVADOS_{atual.mes_pt}.csv"),
    ]


def executar(cfg: Config, hoje: date | None = None, cliente: ClienteApi | None = None) -> int:
    """Devolve 0 se tudo deu certo e 1 se alguma base falhou."""
    preparar_pastas(cfg)
    log = criar_logger(cfg.log_dir)
    cliente = cliente or ClienteApi(
        cfg.base_url, cfg.api_key, cfg.timeout_s, cfg.max_tentativas, cfg.espera_base_s, cfg.ca_bundle, log
    )
    hoje = hoje or date.today()

    log.info("========== INÍCIO DA EXECUÇÃO ==========")
    falhas = 0
    for tarefa in montar_tarefas(hoje):
        try:
            log.info("Processando %s [%s a %s]", tarefa.rotulo, tarefa.janela.inicio, tarefa.janela.fim)
            dados = cliente.post_json(tarefa.caminho_api, tarefa.janela.para_api())
            df = tratar_nulos(json_para_dataframe(dados))
            arquivo = salvar_csv(df, tarefa.arquivo, cfg.saida_dir, cfg.csv_encoding, cfg.csv_separador)
            if cfg.rede_dir:
                publicar_na_rede(arquivo, cfg.rede_dir)
            log.info("%s concluído: %s registros", tarefa.rotulo, len(df))
        except Exception as erro:  # noqa: BLE001 - registra e segue para a próxima base
            falhas += 1
            log.error("%s FALHOU: %s", tarefa.rotulo, erro)

    log.info("========== FIM DA EXECUÇÃO (%s) ==========", "SUCESSO" if not falhas else f"{falhas} FALHA(S)")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(executar(carregar_config()))