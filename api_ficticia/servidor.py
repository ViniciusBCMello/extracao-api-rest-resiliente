"""
API fictícia local, só para demonstração e testes. Não representa nenhum serviço real.

Comportamentos simulados:
  - autenticação por cabeçalho X-API-Key (401 se a chave estiver errada);
  - validação do corpo: datas no formato dd/mm/aaaa e período de no máximo 31 dias (422);
  - falhas transitórias programadas por rota: um status (502, 429...) ou "descartar"
    (a conexão é derrubada sem resposta);
  - registros 100% fictícios, gerados de forma determinística por dia.
"""
from __future__ import annotations

import json
import random
import socket
import sys
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FORMATO = "%d/%m/%Y"
LIMITE_DIAS = 31
REGISTROS_POR_DIA = 3
PRODUTOS = ["Certificado A1", "Certificado A3", "Certificado em nuvem"]
PONTOS = ["Ponto 01", "Ponto 02", "Ponto 03"]


class Estado:
    """Configuração e registro das requisições recebidas (para os testes conferirem)."""

    def __init__(self, api_key: str, falhas: dict[str, list] | None = None):
        self.api_key = api_key
        self.falhas = {rota: list(lista) for rota, lista in (falhas or {}).items()}
        self.requisicoes: list[tuple[str, int | str]] = []  # (rota, status devolvido)
        self.trava = threading.Lock()

    def proxima_falha(self, rota: str):
        with self.trava:
            fila = self.falhas.get(rota)
            return fila.pop(0) if fila else None

    def registrar(self, rota: str, resultado: int | str) -> None:
        with self.trava:
            self.requisicoes.append((rota, resultado))

    def contar(self, rota: str) -> int:
        with self.trava:
            return sum(1 for r, _ in self.requisicoes if r == rota)


def gerar_registros(rota: str, inicio, fim) -> list[dict]:
    campo_data = "dataEmissao" if rota == "/emitidos" else "dataAprovacao"
    status = "EMITIDO" if rota == "/emitidos" else "APROVADO"
    registros, dia = [], inicio
    while dia <= fim:
        rng = random.Random(f"{rota}-{dia.toordinal()}")
        for n in range(REGISTROS_POR_DIA):
            registros.append({
                "protocolo": f"P{dia:%Y%m%d}{n:03d}",
                "produto": rng.choice(PRODUTOS),
                campo_data: dia.isoformat(),
                "pontoAtendimento": rng.choice(PONTOS),
                "status": status,
            })
        dia += timedelta(days=1)
    return registros


class Manipulador(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        estado: Estado = self.server.estado
        rota = self.path
        corpo_bruto = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))

        falha = estado.proxima_falha(rota)
        if falha == "descartar":
            estado.registrar(rota, "descartada")
            self.close_connection = True
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return
        if isinstance(falha, int):
            extras = {"Retry-After": "1"} if falha == 429 else None
            return self._erro(rota, falha, "Falha temporária simulada", extras=extras)

        if rota not in ("/emitidos", "/aprovados"):
            return self._erro(rota, 404, "Rota não encontrada")
        if self.headers.get("X-API-Key") != estado.api_key:
            return self._erro(rota, 401, "Chave de API inválida")

        try:
            dados = json.loads(corpo_bruto or b"{}")
            inicio = datetime.strptime(dados["dataInicio"], FORMATO).date()
            fim = datetime.strptime(dados["dataFim"], FORMATO).date()
        except (ValueError, KeyError, TypeError):
            return self._erro(rota, 422, "Parâmetros inválidos", [
                {"sourcePointer": "/dataInicio", "message": "use o formato dd/mm/aaaa"},
            ])
        if fim < inicio or (fim - inicio).days + 1 > LIMITE_DIAS:
            return self._erro(rota, 422, f"Período inválido: máximo de {LIMITE_DIAS} dias", [
                {"sourcePointer": "/dataFim", "message": "período acima do limite"},
            ])

        self._responder(rota, 200, gerar_registros(rota, inicio, fim))

    # -- respostas ----------------------------------------------------------
    def _erro(self, rota: str, status: int, mensagem: str, detalhes=None, extras=None) -> None:
        self._responder(rota, status, {"status": "error", "message": mensagem, "errors": detalhes or []}, extras)

    def _responder(self, rota: str, status: int, conteudo, extras: dict | None = None) -> None:
        corpo = json.dumps(conteudo).encode("utf-8")
        self.server.estado.registrar(rota, status)  # registra ANTES de responder: quem conta depois já vê
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        for chave, valor in (extras or {}).items():
            self.send_header(chave, valor)
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args) -> None:  # silencia o log de acessos
        pass


class Servidor(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address) -> None:
        # Conexões derrubadas pelo cliente ou pela simulação são esperadas aqui.
        if isinstance(sys.exc_info()[1], (ConnectionError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def iniciar(api_key: str = "chave-de-demonstracao", falhas: dict[str, list] | None = None):
    """Sobe a API numa porta livre, em segundo plano. Devolve (servidor, url_base, estado)."""
    httpd = Servidor(("127.0.0.1", 0), Manipulador)
    httpd.estado = Estado(api_key, falhas)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_port}", httpd.estado