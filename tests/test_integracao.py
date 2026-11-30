"""test_integracao.py — sobe processos reais em loopback e confere os logs.

Os testes unitários provam a lógica; este prova o sistema: quatro processos UDP
reais (S, R1, R2 e C), portas deslocadas por ``PRN_PORTA_BASE`` para não
conflitar com a bateria T1-T7, e as asserções sobre os arquivos gerados.

Cobre o cenário T1 (caminho único de três saltos) e o T6 (TTL inicial 2, que
faz as cópias morrerem em R2 antes de chegar ao coletor).
"""

from __future__ import annotations

import csv
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PORTA_BASE = "19101"  # faixa 19101..19106, longe da faixa padrão 9101..9106
ORDEM_SUBIDA = ["C", "R2", "R1", "S"]
TEMPO_LIMITE = 60.0


def ambiente() -> dict[str, str]:
    """Ambiente dos filhos: pacote importável e portas deslocadas."""
    valores = dict(os.environ)
    valores["PYTHONPATH"] = str(RAIZ / "src")
    valores["PYTHONIOENCODING"] = "utf-8"
    valores["PRN_PORTA_BASE"] = PORTA_BASE
    return valores


def iniciar(no: str, pasta: Path, leituras: int, ttl_inicial: int) -> subprocess.Popen:
    """Sobe um nó da topologia mínima do teste de integração."""
    comando = [
        sys.executable, "-m", "prn_rede",
        "--no", no,
        "--execucao", "integracao",
        "--pasta", str(pasta),
    ]
    if no == "S":
        comando += [
            "--leituras", str(leituras),
            "--intervalo", "0.2",
            "--ttl-inicial", str(ttl_inicial),
            "--silencioso",
        ]
    else:
        comando += ["--duracao", "60", "--silencioso"]

    extra: dict[str, object] = {}
    if os.name == "nt":
        extra["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        extra["start_new_session"] = True

    return subprocess.Popen(
        comando,
        cwd=str(RAIZ),
        env=ambiente(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        **extra,
    )


def parar(processo: subprocess.Popen, limite: float = 5.0) -> None:
    """Encerra o nó de forma ordenada, com queda para kill."""
    if processo.poll() is not None:
        return
    try:
        if os.name == "nt":
            processo.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            processo.send_signal(signal.SIGTERM)
        processo.wait(timeout=limite)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        processo.kill()
        processo.wait()


def esperar_pronto(pasta: Path, no: str, limite: float = 15.0) -> None:
    """Espera o nó registrar ``pronto`` no log."""
    caminho = pasta / "logs" / f"{no}.jsonl"
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if caminho.exists() and '"pronto"' in caminho.read_text(encoding="utf-8"):
            return
        time.sleep(0.05)
    raise AssertionError(f"o nó {no} não registrou 'pronto' em {limite:.0f}s")


def eventos(pasta: Path, no: str) -> list[dict]:
    """Eventos registrados por um nó."""
    caminho = pasta / "logs" / f"{no}.jsonl"
    if not caminho.exists():
        return []
    return [
        json.loads(linha)
        for linha in caminho.read_text(encoding="utf-8").splitlines()
        if linha.strip()
    ]


def contar(pasta: Path, no: str, acao: str) -> int:
    """Quantidade de eventos de uma ação registrados por um nó."""
    return sum(1 for evento in eventos(pasta, no) if evento.get("acao") == acao)


def executar_cenario(leituras: int, ttl_inicial: int) -> Path:
    """Sobe S, R1, R2 e C, gera leituras e devolve a pasta da execução."""
    pasta = Path(tempfile.mkdtemp(prefix="prn-integracao-"))
    processos: dict[str, subprocess.Popen] = {}
    try:
        for no in ORDEM_SUBIDA:
            processos[no] = iniciar(no, pasta, leituras, ttl_inicial)
            esperar_pronto(pasta, no)

        sensor = processos["S"]
        sensor.wait(timeout=TEMPO_LIMITE)
        time.sleep(1.0)  # deixa o trânsito restante chegar ao coletor
    finally:
        for processo in processos.values():
            parar(processo)
    return pasta


class TestCaminhoUnico(unittest.TestCase):
    """T1: um caminho de três saltos entrega todas as leituras."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pasta = executar_cenario(leituras=3, ttl_inicial=3)

    def test_coletor_salva_uma_linha_por_leitura(self) -> None:
        with open(self.pasta / "entregas.csv", encoding="utf-8", newline="") as entrada:
            linhas = list(csv.DictReader(entrada))
        self.assertEqual(len(linhas), 3)
        self.assertEqual([int(linha["sequencia"]) for linha in linhas], [1, 2, 3])
        self.assertEqual({linha["origem"] for linha in linhas}, {"S"})
        self.assertEqual({linha["ultimo_retransmissor"] for linha in linhas}, {"R2"})

    def test_leituras_do_sensor(self) -> None:
        self.assertEqual(contar(self.pasta, "S", "leitura_gerada"), 3)
        # Duas cópias por leitura, uma para cada vizinho.
        self.assertEqual(contar(self.pasta, "S", "envio_aceito"), 6)

    def test_encaminhamento_em_cada_retransmissor(self) -> None:
        self.assertEqual(contar(self.pasta, "R1", "encaminhamento"), 3)
        self.assertEqual(contar(self.pasta, "R2", "encaminhamento"), 3)
        # Sem nenhum descarte: não há duplicata no caminho único.
        self.assertEqual(contar(self.pasta, "R1", "descarte_duplicata"), 0)
        self.assertEqual(contar(self.pasta, "R2", "descarte_ttl"), 0)

    def test_ultimo_salto_chega_com_ttl_zero(self) -> None:
        recepcoes = [
            evento
            for evento in eventos(self.pasta, "C")
            if evento.get("acao") == "recepcao"
        ]
        self.assertTrue(recepcoes)
        self.assertEqual({evento["ttl"] for evento in recepcoes}, {0})


class TestTtlInsuficiente(unittest.TestCase):
    """T6: TTL inicial 2 descarta as cópias em R2, sem entrega em C."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pasta = executar_cenario(leituras=2, ttl_inicial=2)

    def test_nada_chega_ao_coletor(self) -> None:
        caminho = self.pasta / "entregas.csv"
        linhas = caminho.read_text(encoding="utf-8").splitlines() if caminho.exists() else []
        self.assertEqual(len(linhas), 1)  # só o cabeçalho

    def test_descarte_por_limite_de_saltos(self) -> None:
        self.assertEqual(contar(self.pasta, "R1", "encaminhamento"), 2)
        self.assertEqual(contar(self.pasta, "R2", "descarte_ttl"), 2)
        self.assertEqual(contar(self.pasta, "C", "entrega"), 0)

    def test_envio_aceito_nao_prova_chegada(self) -> None:
        # R2 recebe as duas cópias, encaminha zero e não houve erro de envio.
        self.assertEqual(contar(self.pasta, "R2", "recepcao"), 2)
        self.assertEqual(contar(self.pasta, "R2", "envio_tentativa"), 0)


if __name__ == "__main__":
    unittest.main()
