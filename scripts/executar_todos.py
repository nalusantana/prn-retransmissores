#!/usr/bin/env python3
"""executar_todos.py — executa T1 a T7 em sequência e consolida os resultados.

É o comando único do trabalho: cada teste sobe os seus processos, grava a
execução em ``data/raw/<TESTE>/<AAAAmmdd-HHMMSS>/`` e, ao final, a consolidação
atualiza ``data/processed/``.

Tempo aproximado com o intervalo padrão de 2 s: cerca de 5 minutos, porque os
testes com falha (T3, T4 e T5) têm 20 leituras e uma pausa de 12 s.

Uso:
    python scripts/executar_todos.py
    python scripts/executar_todos.py --testes T1 T2 T7
    python scripts/executar_todos.py --intervalo 0.5      # demonstração rápida
    python scripts/executar_todos.py --sem-consolidar
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))

import executar_teste  # noqa: E402

ORDEM = ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]


def construir_parser() -> argparse.ArgumentParser:
    """Analisador de argumentos do lote de testes."""
    parser = argparse.ArgumentParser(
        prog="executar_todos.py",
        description="Executa a bateria T1 a T7 e consolida os resultados.",
    )
    parser.add_argument(
        "--testes",
        nargs="+",
        choices=ORDEM,
        default=ORDEM,
        help="testes a executar (padrão: todos, na ordem do enunciado)",
    )
    parser.add_argument(
        "--raw",
        default=str(RAIZ / "data" / "raw"),
        help="pasta onde as execuções são gravadas (padrão: data/raw)",
    )
    parser.add_argument(
        "--intervalo",
        type=float,
        default=None,
        help="sobrescreve o intervalo entre leituras, em segundos",
    )
    parser.add_argument(
        "--dreno",
        type=float,
        default=5.0,
        help="espera antes de encerrar os receptores (padrão: 5)",
    )
    parser.add_argument(
        "--espera-transito",
        type=float,
        default=1.0,
        help="espera do trânsito dentro da pausa, antes de desligar os nós (padrão: 1 s)",
    )
    parser.add_argument(
        "--sem-consolidar",
        action="store_true",
        help="não roda a consolidação ao final",
    )
    return parser


def principal(argv: list[str] | None = None) -> int:
    """Executa os testes escolhidos e devolve 0 se todos terminarem bem."""
    opcoes = construir_parser().parse_args(argv)
    falhas = 0
    inicio = time.monotonic()

    for indice, teste in enumerate(opcoes.testes, start=1):
        print()
        print(f"########## {teste} ({indice}/{len(opcoes.testes)}) ##########")
        cenario = SimpleNamespace(
            raw=opcoes.raw,
            intervalo=opcoes.intervalo,
            dreno=opcoes.dreno,
            folga=60.0,
            espera_transito=opcoes.espera_transito,
        )
        codigo = executar_teste.executar(teste, cenario)
        if codigo != 0:
            falhas += 1
            print(f"AVISO: {teste} terminou com código {codigo}.", file=sys.stderr)

    decorrido = time.monotonic() - inicio
    print()
    print(f"==> testes executados: {len(opcoes.testes)} em {decorrido / 60:.1f} min")
    if falhas:
        print(f"==> {falhas} teste(s) com problema", file=sys.stderr)

    if not opcoes.sem_consolidar:
        print()
        print("########## consolidação ##########")
        subprocess.run(  # noqa: S603 - comando montado pelo próprio script
            [sys.executable, str(AQUI / "consolidar.py"), "--raw", opcoes.raw],
            cwd=str(RAIZ),
            check=False,
        )

    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(principal())
