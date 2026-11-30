#!/usr/bin/env python3
"""verificar.py — executa a suíte de testes automatizados do projeto.

Um comando só, sem depender de variável de ambiente exportada antes: o script
monta ``PYTHONPATH`` apontando para ``src/`` e chama o ``unittest`` na pasta
``tests/``. Os testes de integração sobem processos reais em loopback, com as
portas deslocadas para 19101+ para não conflitar com uma execução em andamento.

Uso:
    python scripts/verificar.py                 # suíte completa
    python scripts/verificar.py test_pacote     # só um módulo
    python scripts/verificar.py -v              # verboso (padrão)
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def construir_parser() -> argparse.ArgumentParser:
    """Analisador de argumentos do executor de testes."""
    parser = argparse.ArgumentParser(
        prog="verificar.py",
        description="Executa os testes automatizados do projeto PRN.",
    )
    parser.add_argument(
        "modulos",
        nargs="*",
        help="módulos de teste específicos (padrão: todos em tests/)",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="saída resumida",
    )
    return parser


def principal(argv: list[str] | None = None) -> int:
    """Executa a suíte e devolve o código de saída do unittest."""
    opcoes = construir_parser().parse_args(argv)

    ambiente = dict(os.environ)
    ambiente["PYTHONPATH"] = (
        str(RAIZ / "src") + os.pathsep + ambiente["PYTHONPATH"]
        if ambiente.get("PYTHONPATH")
        else str(RAIZ / "src")
    )
    ambiente["PYTHONIOENCODING"] = "utf-8"

    if opcoes.modulos:
        comando = [sys.executable, "-m", "unittest", *opcoes.modulos]
    else:
        comando = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."]
    if not opcoes.quiet:
        comando.append("-v")

    print("==> " + " ".join(comando), flush=True)
    resultado = subprocess.run(comando, cwd=str(RAIZ), env=ambiente, check=False)  # noqa: S603
    print()
    print("==> resultado:", "sucesso" if resultado.returncode == 0 else "falhas", flush=True)
    return resultado.returncode


if __name__ == "__main__":
    raise SystemExit(principal())
