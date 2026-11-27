import unittest
from datetime import date, timedelta

from modules.janelas import dividir_em_janelas, janela_atual, janela_mes_anterior


def par(janela):
    return janela.inicio, janela.fim


class TestJanelas(unittest.TestCase):
    def test_meio_do_mes(self):
        hoje = date(2026, 4, 24)
        self.assertEqual(par(janela_atual(hoje)), (date(2026, 4, 1), date(2026, 4, 23)))
        self.assertEqual(par(janela_mes_anterior(hoje)), (date(2026, 3, 1), date(2026, 3, 31)))

    def test_dia_1_usa_o_mes_anterior_completo(self):
        hoje = date(2026, 4, 1)
        self.assertEqual(par(janela_atual(hoje)), (date(2026, 3, 1), date(2026, 3, 31)))
        self.assertEqual(par(janela_mes_anterior(hoje)), (date(2026, 2, 1), date(2026, 2, 28)))

    def test_dia_2_tem_janela_de_um_dia(self):
        self.assertEqual(par(janela_atual(date(2026, 4, 2))), (date(2026, 4, 1), date(2026, 4, 1)))

    def test_virada_de_ano(self):
        hoje = date(2026, 1, 1)
        self.assertEqual(par(janela_atual(hoje)), (date(2025, 12, 1), date(2025, 12, 31)))
        self.assertEqual(par(janela_mes_anterior(hoje)), (date(2025, 11, 1), date(2025, 11, 30)))

    def test_fevereiro_bissexto(self):
        hoje = date(2028, 3, 1)
        self.assertEqual(par(janela_atual(hoje)), (date(2028, 2, 1), date(2028, 2, 29)))
        self.assertEqual(par(janela_mes_anterior(hoje)), (date(2028, 1, 1), date(2028, 1, 31)))

    def test_propriedades_em_todos_os_dias_de_5_anos(self):
        dia = date(2025, 1, 1)
        while dia <= date(2029, 12, 31):
            atual, anterior = janela_atual(dia), janela_mes_anterior(dia)
            self.assertLessEqual(atual.dias, 31, dia)       # cabe no limite da API
            self.assertLessEqual(anterior.dias, 31, dia)
            self.assertEqual(anterior.fim + timedelta(days=1), atual.inicio, dia)  # sem lacuna
            self.assertLess(atual.fim, dia, dia)             # nunca pede o dia de hoje
            dia += timedelta(days=1)

    def test_dividir_periodo_longo(self):
        janelas = dividir_em_janelas(date(2026, 1, 1), date(2026, 3, 11))  # 70 dias
        self.assertEqual([j.dias for j in janelas], [31, 31, 8])
        self.assertEqual(janelas[0].inicio, date(2026, 1, 1))
        self.assertEqual(janelas[-1].fim, date(2026, 3, 11))
        for anterior, seguinte in zip(janelas, janelas[1:]):
            self.assertEqual(anterior.fim + timedelta(days=1), seguinte.inicio)

    def test_dividir_um_dia_e_erro_de_ordem(self):
        self.assertEqual(len(dividir_em_janelas(date(2026, 5, 5), date(2026, 5, 5))), 1)
        with self.assertRaises(ValueError):
            dividir_em_janelas(date(2026, 5, 6), date(2026, 5, 5))

    def test_formato_enviado_para_a_api(self):
        self.assertEqual(
            janela_atual(date(2026, 4, 24)).para_api(),
            {"dataInicio": "01/04/2026", "dataFim": "23/04/2026"},
        )


if __name__ == "__main__":
    unittest.main()