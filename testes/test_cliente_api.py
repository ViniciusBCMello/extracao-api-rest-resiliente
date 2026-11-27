import logging
import unittest

from api_ficticia.servidor import iniciar
from modules.cliente_api import (
    ClienteApi, ErroApi, ErroEsgotado, ErroNaoRepetivel, mensagem_de_erro,
)

CHAVE = "chave-de-teste"
CORPO = {"dataInicio": "01/03/2026", "dataFim": "03/03/2026"}  # 3 dias -> 9 registros
silencioso = logging.getLogger("teste-silencioso")
silencioso.addHandler(logging.NullHandler())
silencioso.propagate = False


class Base(unittest.TestCase):
    def subir(self, falhas=None, chave=CHAVE, **opcoes):
        httpd, url, estado = iniciar(CHAVE, falhas)
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        self.esperas: list[float] = []
        cliente = ClienteApi(url, chave, logger=silencioso, dormir=self.esperas.append,
                             sorteio=lambda: 0.5, **opcoes)  # sorteio 0.5 => jitter neutro
        return cliente, estado


class TestRetentativas(Base):
    def test_repete_falha_temporaria_e_tem_sucesso(self):
        cliente, estado = self.subir({"/emitidos": [502, 502]})
        dados = cliente.post_json("/emitidos", CORPO)
        self.assertEqual(len(dados), 9)
        self.assertEqual(estado.contar("/emitidos"), 3)
        self.assertEqual(self.esperas, [2.0, 4.0])  # backoff exponencial: 2s, 4s

    def test_conexao_derrubada_e_repetida(self):
        cliente, estado = self.subir({"/emitidos": ["descartar"]})
        self.assertEqual(len(cliente.post_json("/emitidos", CORPO)), 9)
        self.assertEqual(estado.contar("/emitidos"), 2)

    def test_respeita_retry_after_quando_maior_que_o_backoff(self):
        cliente, _ = self.subir({"/aprovados": [429]}, espera_base_s=0.1)
        cliente.post_json("/aprovados", CORPO)
        self.assertEqual(self.esperas, [1.0])  # a API pediu 1s; o backoff calculado era 0,1s

    def test_esgota_as_tentativas(self):
        cliente, estado = self.subir({"/emitidos": [502] * 5}, max_tentativas=3)
        with self.assertRaises(ErroEsgotado):
            cliente.post_json("/emitidos", CORPO)
        self.assertEqual(estado.contar("/emitidos"), 3)
        self.assertEqual(len(self.esperas), 2)  # não espera depois da última tentativa

    def test_servidor_fora_do_ar_repete_e_esgota(self):
        httpd, url, _ = iniciar(CHAVE)
        httpd.shutdown()
        httpd.server_close()  # a porta passa a recusar conexões
        esperas = []
        cliente = ClienteApi(url, CHAVE, max_tentativas=2, logger=silencioso, dormir=esperas.append)
        with self.assertRaises(ErroEsgotado):
            cliente.post_json("/emitidos", CORPO)
        self.assertEqual(len(esperas), 1)


class TestErrosQueNaoSeRepetem(Base):
    def test_chave_invalida_falha_na_hora(self):
        cliente, estado = self.subir(chave="chave-errada")
        with self.assertRaises(ErroNaoRepetivel) as ctx:
            cliente.post_json("/emitidos", CORPO)
        self.assertEqual(ctx.exception.status, 401)
        self.assertEqual(estado.contar("/emitidos"), 1)  # uma única requisição
        self.assertEqual(self.esperas, [])               # e nenhuma espera

    def test_periodo_acima_do_limite_traz_a_mensagem_da_api(self):
        cliente, estado = self.subir()
        with self.assertRaises(ErroNaoRepetivel) as ctx:
            cliente.post_json("/aprovados", {"dataInicio": "01/01/2026", "dataFim": "15/03/2026"})
        self.assertEqual(ctx.exception.status, 422)
        self.assertIn("31 dias", ctx.exception.mensagem)
        self.assertEqual(estado.contar("/aprovados"), 1)


class TestMensagemDeErro(unittest.TestCase):
    def test_formata_detalhes(self):
        corpo = '{"message": "Inválido", "errors": [{"sourcePointer": "/dataFim", "message": "fora do limite"}]}'
        self.assertEqual(mensagem_de_erro(corpo), "Inválido | Detalhes: /dataFim: fora do limite")

    def test_corpo_que_nao_e_json(self):
        self.assertEqual(mensagem_de_erro("Bad Gateway"), "Bad Gateway")


class TestFormatoDeResposta(unittest.TestCase):
    def test_resposta_que_nao_e_lista_e_rejeitada(self):
        with self.assertRaises(ErroApi):
            ClienteApi._interpretar('{"a": 1}')
        self.assertEqual(ClienteApi._interpretar("  "), [])


if __name__ == "__main__":
    unittest.main()