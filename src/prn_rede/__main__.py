"""__main__.py — interface de linha de comando do nó.

O mesmo programa atende aos seis papéis; ``--no`` escolhe qual. Para o sensor
valem ``--leituras``, ``--intervalo``, ``--ttl-inicial``, ``--pausa-apos``,
``--pausa-segundos``, ``--copias`` e ``--modo``; para os receptores vale
``--duracao``, que funciona como rede de segurança contra processo órfão.

Uso:
    python -m prn_rede --no S    --execucao T2_20261119-143012 --pasta data/raw/T2/T2_20261119-143012 --leituras 10 --pausa-apos 10 --pausa-segundos 12
    python -m prn_rede --no R1   --execucao T2_20261119-143012 --pasta data/raw/T2/T2_20261119-143012
    python -m prn_rede --no C    --execucao T2_20261119-143012 --pasta data/raw/T2/T2_20261119-143012
"""

from __future__ import annotations

import argparse
import sys

from . import config
from .no import No


def construir_parser() -> argparse.ArgumentParser:
    """Monta o analisador de argumentos do processo de um nó."""
    parser = argparse.ArgumentParser(
        prog="prn_rede",
        description="Nó de uma rede por pacotes com retransmissão (sensor, "
        "retransmissor ou coletor).",
    )
    parser.add_argument(
        "--no",
        required=True,
        choices=list(config.NOS),
        help="papel do processo na topologia",
    )
    parser.add_argument(
        "--execucao",
        required=True,
        help="identificador da execução, repetido nos logs e nos nomes de arquivo",
    )
    parser.add_argument(
        "--pasta",
        required=True,
        help="pasta da execução, onde ficam logs/ e entregas.csv",
    )
    parser.add_argument(
        "--leituras",
        type=int,
        default=10,
        help="quantidade de leituras geradas pelo sensor (padrão: 10)",
    )
    parser.add_argument(
        "--intervalo",
        type=float,
        default=config.INTERVALO_LEITURA,
        help=f"segundos entre leituras (padrão: {config.INTERVALO_LEITURA})",
    )
    parser.add_argument(
        "--ttl-inicial",
        type=int,
        default=config.TTL_INICIAL,
        help=f"TTL inicial do pacote no sensor (padrão: {config.TTL_INICIAL})",
    )
    parser.add_argument(
        "--pausa-apos",
        type=int,
        default=0,
        help="pausa a geração depois desta sequência (0 desliga a pausa)",
    )
    parser.add_argument(
        "--pausa-segundos",
        type=float,
        default=0.0,
        help="duração da pausa, em segundos",
    )
    parser.add_argument(
        "--copias",
        type=int,
        default=1,
        help="cópias por destino no modo repetido (padrão: 1)",
    )
    parser.add_argument(
        "--modo",
        choices=("periodico", "repetido"),
        default="periodico",
        help="periodico: uma cópia por caminho; repetido: cópias iguais em R1 (T7)",
    )
    parser.add_argument(
        "--semente",
        type=int,
        default=config.SEMENTE_PADRAO,
        help=f"semente da leitura fictícia (padrão: {config.SEMENTE_PADRAO})",
    )
    parser.add_argument(
        "--duracao",
        type=float,
        default=600.0,
        help="tempo máximo de espera dos receptores, em segundos (padrão: 600)",
    )
    parser.add_argument(
        "--silencioso",
        action="store_true",
        help="não imprime os eventos no console (os logs JSONL continuam)",
    )
    return parser


def principal(argv: list[str] | None = None) -> int:
    """Ponto de entrada: cria o nó e executa o papel escolhido."""
    argumentos = construir_parser().parse_args(argv)
    try:
        no = No(
            argumentos.no,
            argumentos.execucao,
            argumentos.pasta,
            leituras=argumentos.leituras,
            intervalo=argumentos.intervalo,
            ttl_inicial=argumentos.ttl_inicial,
            pausa_apos=argumentos.pausa_apos,
            pausa_segundos=argumentos.pausa_segundos,
            semente=argumentos.semente,
            copias=argumentos.copias,
            modo=argumentos.modo,
            duracao=argumentos.duracao,
            imprimir=not argumentos.silencioso,
        )
    except (OSError, ValueError) as erro:
        print(f"ERRO: não foi possível iniciar o nó {argumentos.no}: {erro}", file=sys.stderr)
        return 1
    return no.executar()


if __name__ == "__main__":
    raise SystemExit(principal())
