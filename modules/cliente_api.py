"""
Cliente HTTP resiliente para a API REST.

Regras de retentativa:
  - REPETE: falha de conexão, timeout e status transitórios (408, 425, 429, 500, 502, 503, 504);
  - NÃO REPETE: certificado TLS não verificado e qualquer outro status. Chave inválida, parâmetro ausente ou período acima do
    limite não se resolvem tentando de novo, então o erro sobe na hora, com a mensagem da API.
Espera entre tentativas: backoff exponencial com jitter, respeitando `Retry-After` quando a
API o envia (limite de taxa).

A verificação do certificado TLS fica SEMPRE ligada. Se o servidor não enviar a cadeia
intermediária completa, forneça-a em CA_BUNDLE: ela é somada às autoridades do sistema.
"""
from __future__ import annotations

import http.client
import json
import logging
import random
import ssl
import time
from typing import Callable
from urllib.parse import urlparse

STATUS_REPETIVEIS = {408, 425, 429, 500, 502, 503, 504}
ESPERA_MAXIMA_S = 60.0


class ErroApi(Exception):
    """Base dos erros deste cliente."""


class ErroNaoRepetivel(ErroApi):
    def __init__(self, status: int, mensagem: str):
        super().__init__(f"Erro {status} na API: {mensagem}")
        self.status, self.mensagem = status, mensagem


class ErroEsgotado(ErroApi):
    """Todas as tentativas foram usadas sem sucesso."""


class ErroTls(ErroApi):
    """O certificado do servidor não passou na verificação. Repetir não resolve."""


def criar_contexto_ssl(ca_bundle: str | None = None) -> ssl.SSLContext:
    """Contexto com verificação ligada. `ca_bundle` ADICIONA certificados; não substitui os do sistema."""
    contexto = ssl.create_default_context()
    if ca_bundle:
        contexto.load_verify_locations(cafile=ca_bundle)
    return contexto


def mensagem_de_erro(corpo: str) -> str:
    """Extrai a mensagem do corpo de erro da API: {"message": "...", "errors": [{"sourcePointer", "message"}]}."""
    try:
        dados = json.loads(corpo)
        mensagem = dados.get("message", "")
        detalhes = "; ".join(
            f"{e.get('sourcePointer', '?')}: {e.get('message', '')}" for e in dados.get("errors", [])
        )
        return mensagem + (f" | Detalhes: {detalhes}" if detalhes else "")
    except Exception:  # noqa: BLE001 - corpo que não é JSON
        return corpo[:200]


class ClienteApi:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_s: float = 30,
        max_tentativas: int = 4,
        espera_base_s: float = 2.0,
        ca_bundle: str | None = None,
        logger: logging.Logger | None = None,
        dormir: Callable[[float], None] = time.sleep,
        sorteio: Callable[[], float] = random.random,
    ):
        self._url = urlparse(base_url)
        self._api_key = api_key
        self.timeout_s, self.max_tentativas, self.espera_base_s = timeout_s, max_tentativas, espera_base_s
        self._contexto = criar_contexto_ssl(ca_bundle) if self._url.scheme == "https" else None
        self.log = logger or logging.getLogger("api")
        self._dormir, self._sorteio = dormir, sorteio  # injetáveis: os testes não esperam de verdade

    # -- infraestrutura --------------------------------------------------
    def _enviar(self, caminho: str, corpo: dict) -> tuple[int, dict[str, str], str]:
        host, porta = self._url.hostname, self._url.port
        if self._url.scheme == "https":
            conexao = http.client.HTTPSConnection(host, porta, timeout=self.timeout_s, context=self._contexto)
        else:
            conexao = http.client.HTTPConnection(host, porta, timeout=self.timeout_s)
        try:
            conexao.request(
                "POST", self._url.path.rstrip("/") + caminho, json.dumps(corpo),
                {"X-API-Key": self._api_key, "Content-Type": "application/json", "Accept": "application/json"},
            )
            resposta = conexao.getresponse()
            return resposta.status, {k.lower(): v for k, v in resposta.getheaders()}, resposta.read().decode("utf-8")
        finally:
            conexao.close()

    def _espera(self, tentativa: int, retry_after: str | None) -> float:
        espera = self.espera_base_s * (2 ** (tentativa - 1))
        espera *= 0.8 + 0.4 * self._sorteio()  # jitter de ±20%: evita clientes sincronizados
        if retry_after and retry_after.strip().isdigit():
            espera = max(espera, float(retry_after))  # a API pediu esse mínimo
        return min(espera, ESPERA_MAXIMA_S)

    # -- uso -------------------------------------------------------------
    def post_json(self, caminho: str, corpo: dict) -> list[dict]:
        ultimo_motivo = ""
        for tentativa in range(1, self.max_tentativas + 1):
            retry_after = None
            try:
                self.log.info("POST %s | tentativa %s/%s", caminho, tentativa, self.max_tentativas)
                status, cabecalhos, texto = self._enviar(caminho, corpo)
            except ssl.SSLCertVerificationError as erro:
                self.log.error("Certificado TLS não verificado: %s", erro.verify_message)
                raise ErroTls(
                    f"Certificado do servidor não verificado ({erro.verify_message}). "
                    "Se faltar a cadeia intermediária, informe-a em CA_BUNDLE; não desligue a verificação."
                ) from erro
            except (OSError, http.client.HTTPException) as erro:  # inclui timeout e conexão recusada
                ultimo_motivo = f"falha de conexão: {type(erro).__name__}"
                self.log.warning("%s", ultimo_motivo)
            else:
                if status == 200:
                    return self._interpretar(texto)
                mensagem = mensagem_de_erro(texto)
                if status not in STATUS_REPETIVEIS:
                    self.log.error("Erro %s (não repetível) | %s", status, mensagem)
                    raise ErroNaoRepetivel(status, mensagem)
                ultimo_motivo = f"HTTP {status}"
                retry_after = cabecalhos.get("retry-after")
                self.log.warning("Erro HTTP %s (transitório) | %s", status, mensagem)

            if tentativa < self.max_tentativas:
                espera = self._espera(tentativa, retry_after)
                self.log.info("Aguardando %.1fs para nova tentativa", espera)
                self._dormir(espera)
        raise ErroEsgotado(f"Falha após {self.max_tentativas} tentativas em {caminho} (último motivo: {ultimo_motivo})")

    @staticmethod
    def _interpretar(texto: str) -> list[dict]:
        if not texto.strip():
            return []
        dados = json.loads(texto)
        if not isinstance(dados, list):
            raise ErroApi(f"Formato inesperado de resposta: esperava uma lista, veio {type(dados).__name__}")
        return dados