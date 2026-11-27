"""
Testes de TLS: a verificação do certificado fica ligada, e certificados extras entram por CA_BUNDLE.
Precisam do `openssl` na máquina para gerar um certificado de teste; sem ele, são ignorados.
"""
import logging
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from api_ficticia.servidor import Estado, Manipulador
from modules.cliente_api import ClienteApi, ErroTls, criar_contexto_ssl

CHAVE = "chave-de-teste"
CORPO = {"dataInicio": "01/03/2026", "dataFim": "03/03/2026"}
silencioso = logging.getLogger("tls-silencioso")
silencioso.addHandler(logging.NullHandler())
silencioso.propagate = False


class _ServidorTls(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):  # handshakes recusados são esperados aqui
        pass


@unittest.skipUnless(shutil.which("openssl"), "openssl não encontrado")
class TestTls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = Path(tempfile.mkdtemp())
        chave, cert = cls.pasta / "chave.pem", cls.pasta / "cert.pem"
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(chave),
             "-out", str(cert), "-days", "1", "-subj", "/CN=localhost",
             "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
            check=True, capture_output=True,
        )
        cls.httpd = _ServidorTls(("127.0.0.1", 0), Manipulador)
        cls.httpd.estado = Estado(CHAVE)
        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.load_cert_chain(cert, chave)
        cls.httpd.socket = contexto.wrap_socket(cls.httpd.socket, server_side=True)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.url, cls.cert = f"https://127.0.0.1:{cls.httpd.server_port}", str(cert)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.pasta, ignore_errors=True)

    def test_certificado_desconhecido_falha_sem_repetir(self):
        esperas = []
        cliente = ClienteApi(self.url, CHAVE, logger=silencioso, dormir=esperas.append)
        with self.assertRaises(ErroTls) as ctx:
            cliente.post_json("/emitidos", CORPO)
        self.assertIn("CA_BUNDLE", str(ctx.exception))
        self.assertEqual(esperas, [])  # erro de certificado não se resolve tentando de novo

    def test_ca_bundle_adicional_permite_a_conexao(self):
        cliente = ClienteApi(self.url, CHAVE, ca_bundle=self.cert, logger=silencioso)
        self.assertEqual(len(cliente.post_json("/emitidos", CORPO)), 9)

    def test_verificacao_esta_sempre_ligada(self):
        for contexto in (criar_contexto_ssl(), criar_contexto_ssl(self.cert)):
            self.assertEqual(contexto.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(contexto.check_hostname)


if __name__ == "__main__":
    unittest.main()