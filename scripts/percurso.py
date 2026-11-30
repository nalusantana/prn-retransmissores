#!/usr/bin/env python3
"""percurso.py — segue uma leitura pelos logs dos seis nós.

A seção 10 do enunciado pede que uma leitura seja reconstruída com os registros
de cada nó. Este script escolhe a execução mais recente de um teste (ou uma
pasta de execução específica), filtra o identificador ``(S, sequência)`` e
imprime a linha do tempo: geração, envios, recepções, encaminhamentos, entrega e
eventual duplicata.

Uso:
    python scripts/percurso.py --sequencia 42
    python scripts/percurso.py --teste T3 --sequencia 15
    python scripts/percurso.py --execucao data/raw/T2/T2_20261119-143012 --sequencia 5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from prn_rede import config, percurso  # noqa: E402


def resolver_execucao(raw: Path, teste: str | None) -> Path:
    """Devolve a execução mais recente do teste dentro de ``data/raw``."""
    candidatos = []
    for pasta_teste in sorted(raw.glob("T*")):
        if not pasta_teste.is_dir():
            continue
        if teste and pasta_teste.name != teste:
            continue
        candidatos.extend(
            pasta for pasta in pasta_teste.iterdir() if pasta.is_dir() and (pasta / "logs").is_dir()
        )
    if not candidatos:
        raise FileNotFoundError(
            f"nenhuma execução encontrada em {raw}"
            + (f" para o teste {teste}" if teste else "")
            + ". Rode antes:  python scripts/executar_teste.py T2"
        )
    return max(candidatos, key=lambda pasta: (pasta.parent.name, pasta.name))


def construir_parser() -> argparse.ArgumentParser:
    """Analisador de argumentos do reconstruidor de percurso."""
    parser = argparse.ArgumentParser(
        prog="percurso.py",
        description="Reconstrói o percurso de uma leitura a partir dos logs.",
    )
    parser.add_argument("--sequencia", type=int, required=True, help="sequência da leitura")
    parser.add_argument("--teste", default=None, help="teste a consultar (padrão: o mais recente)")
    parser.add_argument("--execucao", default=None, help="pasta da execução (ignora --teste)")
    parser.add_argument("--raw", default=str(RAIZ / "data" / "raw"), help="pasta das execuções")
    parser.add_argument("--saida", default=None, help="arquivo Markdown de saída (opcional)")
    parser.add_argument(
        "--resumido",
        action="store_true",
        help="mostra só geração, recepção, encaminhamento, entrega e descartes",
    )
    parser.add_argument(
        "--origem",
        default=config.SENSOR,
        help=f"origem do identificador (padrão: {config.SENSOR})",
    )
    return parser


def principal(argv: list[str] | None = None) -> int:
    """Imprime a linha do tempo da leitura escolhida."""
    opcoes = construir_parser().parse_args(argv)
    try:
        pasta = (
            Path(opcoes.execucao).resolve()
            if opcoes.execucao
            else resolver_execucao(Path(opcoes.raw).resolve(), opcoes.teste)
        )
    except FileNotFoundError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return 1

    etapas = percurso.etapas(pasta, opcoes.sequencia, opcoes.origem, resumido=opcoes.resumido)
    if not etapas:
        print(
            f"AVISO: nenhum evento da leitura {opcoes.sequencia} em {pasta}. "
            "Confira a sequência e se ela foi entregue.",
            file=sys.stderr,
        )
        return 1

    print(f"==> execução : {pasta.parent.name}/{pasta.name}")
    print(f"==> leitura  : origem={opcoes.origem} sequencia={opcoes.sequencia}")
    print(f"==> percurso : {percurso.percurso_em_texto(etapas)}")
    print()
    print(percurso.tabela_markdown(etapas))

    if opcoes.saida:
        destino = Path(opcoes.saida)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(
            f"# Percurso da leitura {opcoes.sequencia}\n\n"
            f"Execução `{pasta.parent.name}/{pasta.name}` — "
            f"caminho observado: **{percurso.percurso_em_texto(etapas)}**.\n\n"
            + percurso.tabela_markdown(etapas)
            + "\n",
            encoding="utf-8",
        )
        print()
        print(f"==> gravado em {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
