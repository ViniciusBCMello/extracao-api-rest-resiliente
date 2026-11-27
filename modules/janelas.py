"""
Janelas de datas da extração, como funções puras.

A data de referência (`hoje`) é um parâmetro, e não `date.today()` escondido dentro da
função: assim os casos de borda (dia 1, virada de ano, fevereiro bissexto) podem ser
testados sem esperar o calendário.

Regra da janela atual:
  - dia 1 do mês  -> o mês anterior completo;
  - demais dias   -> do dia 1 do mês até ontem (D-1).
A API aceita no máximo 31 dias por chamada; `dividir_em_janelas` cobre períodos maiores.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

FORMATO_API = "%d/%m/%Y"
MESES_PT = {
    1: "JANEIRO", 2: "FEVEREIRO", 3: "MARCO", 4: "ABRIL", 5: "MAIO", 6: "JUNHO",
    7: "JULHO", 8: "AGOSTO", 9: "SETEMBRO", 10: "OUTUBRO", 11: "NOVEMBRO", 12: "DEZEMBRO",
}


@dataclass(frozen=True)
class Janela:
    inicio: date
    fim: date

    @property
    def dias(self) -> int:
        return (self.fim - self.inicio).days + 1

    @property
    def mes_pt(self) -> str:
        return MESES_PT[self.inicio.month]

    def para_api(self) -> dict[str, str]:
        return {"dataInicio": self.inicio.strftime(FORMATO_API), "dataFim": self.fim.strftime(FORMATO_API)}


def _ultimo_dia_do_mes_anterior(d: date) -> date:
    return d.replace(day=1) - timedelta(days=1)


def janela_atual(hoje: date) -> Janela:
    if hoje.day == 1:
        fim = _ultimo_dia_do_mes_anterior(hoje)
        return Janela(fim.replace(day=1), fim)
    return Janela(hoje.replace(day=1), hoje - timedelta(days=1))


def janela_mes_anterior(hoje: date) -> Janela:
    """Mês completo imediatamente anterior ao mês da janela atual."""
    fim = _ultimo_dia_do_mes_anterior(janela_atual(hoje).inicio)
    return Janela(fim.replace(day=1), fim)


def dividir_em_janelas(inicio: date, fim: date, max_dias: int = 31) -> list[Janela]:
    """Quebra [inicio, fim] em janelas consecutivas de até `max_dias` dias, sem lacunas nem sobreposição."""
    if fim < inicio:
        raise ValueError("A data final é anterior à inicial.")
    janelas, cursor = [], inicio
    while cursor <= fim:
        ultimo = min(cursor + timedelta(days=max_dias - 1), fim)
        janelas.append(Janela(cursor, ultimo))
        cursor = ultimo + timedelta(days=1)
    return janelas