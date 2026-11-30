#!/usr/bin/env python3
"""injetor.py — envia pacotes inválidos para provar os descartes de validação.

Os cenários T1 a T7 só exercitam tráfego legítimo: nenhum deles produz
`descarte_formato` nem `descarte_remetente`. A validação existe, está testada em
`tests/test_pacote.py`, mas não havia evidência dela nos logs entregues. Este
script fecha essa lacuna: sobe `C`, `R2` e `R1`, injeta casos inválidos e confere
no log de cada nó qual descarte foi registrado.

Casos cobertos:

    formato     JSON malformado, texto que não é objeto, campo ausente,
                TTL negativo, TTL booleano, destino diferente de C
    remetente   pacote de um nó que existe mas não é vizinho permitido do alvo
                (R3 -> R2) e pacote de uma porta fora da topologia
    controle    um pacote válido do sensor, para mostrar que a rede continua
                entregando depois de receber lixo (R1 -> R2 -> C)

A execução fica em ``data/raw/injecao/<AAAAmmdd-HHMMSS>/``, com os logs dos nós,
``logs/INJETOR.jsonl`` (o que foi enviado e por quê) e ``injecao.json`` (resumo).
O código de saída é 1 se alguma expectativa não aparecer no log.

Uso:
    python scripts/injetor.py
    python scripts/injetor.py --pasta data/raw/injecao/teste --espera 1.5
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from prn_rede import config, pacote  # noqa: E402
from prn_rede.registro import Registro  # noqa: E402

NOME_INJETOR = "INJETOR"
NO_ALVO = "R1"
NO_ALVO_2 = "R2"

# Ordem de subida: receptores primeiro, o alvo por último.
ORDEM_SUBIDA = [config.COLETOR, NO_ALVO_2, NO_ALVO]

# Porta fora da topologia, usada para simular um remetente desconhecido.
PORTA_DESCONHECIDA = config.PORTA_BASE + 90

# --- casos injetados --------------------------------------------------------
# Cada caso leva: nome, destino, porta de origem, bytes do datagrama e a lista
# de expectativas (nó, ação, motivo, sequência) que devem aparecer nos logs.
CASOS: list[dict[str, Any]] = [
    {
        "nome": "json_malformado",
        "descricao": "datagrama que não decodifica como JSON",
        "destino": NO_ALVO,
        "porta_origem": config.PORTAS[config.SENSOR],
        "payload": b"{isto nao e json",
        "esperado": [(NO_ALVO, config.ACAO_DESCARTE_FORMATO, "json_invalido", None)],
    },
    {
        "nome": "nao_e_objeto",
        "descricao": "JSON válido, mas uma lista em vez de um objeto",
        "destino": NO_ALVO,
        "porta_origem": config.PORTAS[config.SENSOR],
        "payload": b"[1, 2, 3]",
        "esperado": [(NO_ALVO, config.ACAO_DESCARTE_FORMATO, "nao_e_objeto", None)],
    },
    {
        "nome": "campo_ausente",
        "descricao": "pacote sem o campo temperatura_c",
        "destino": NO_ALVO,
        "porta_origem": config.PORTAS[config.SENSOR],
        "payload": json.dumps(
            {"origem": "S", "destino": "C", "sequencia": 1, "ttl": 2}
        ).encode("utf-8"),
        "esperado": [(NO_ALVO, config.ACAO_DESCARTE_FORMATO, "campo_ausente:temperatura_c", None)],
    },
    {
        "nome": "ttl_negativo",
        "descricao": "TTL -1, que o retransmissor precisa recusar",
        "destino": NO_ALVO,
        "porta_origem": config.PORTAS[config.SENSOR],
        "payload": pacote.serializar(pacote.montar_pacote("S", "C", 2, -1, 25.0)),
        "esperado": [(NO_ALVO, config.ACAO_DESCARTE_FORMATO, "ttl_negativo", None)],
    },
    {
        "nome": "ttl_booleano",
        "descricao": "TTL true (bool é subclasse de int e passaria sem a checagem)",
        "destino": NO_ALVO,
        "porta_origem": config.PORTAS[config.SENSOR],
        "payload": json.dumps(
            {"origem": "S", "destino": "C", "sequencia": 3, "ttl": True, "temperatura_c": 25.0}
        ).encode("utf-8"),
        "esperado": [(NO_ALVO, config.ACAO_DESCARTE_FORMATO, "tipo_invalido:ttl", None)],
    },
    {
        "nome": "destino_invalido",
        "descricao": "pacote endereçado a R2, mas o destino tem de ser C",
        "destino": NO_ALVO,
        "porta_origem": config.PORTAS[config.SENSOR],
        "payload": pacote.serializar(pacote.montar_pacote("S", "R2", 4, 2, 25.0)),
        "esperado": [(NO_ALVO, config.ACAO_DESCARTE_FORMATO, "destino_invalido", None)],
    },
    {
        "nome": "remetente_fora_da_vizinhanca",
        "descricao": "R3 existe na rede, mas R2 não aceita pacotes de R3",
        "destino": NO_ALVO_2,
        "porta_origem": config.PORTAS["R3"],
        "payload": pacote.serializar(pacote.montar_pacote("S", "C", 5, 2, 25.0)),
        "esperado": [(NO_ALVO_2, config.ACAO_DESCARTE_REMETENTE, "remetente_fora_da_tabela", None)],
    },
    {
        "nome": "remetente_desconhecido",
        "descricao": f"datagrama vindo de uma porta fora da topologia ({PORTA_DESCONHECIDA})",
        "destino": NO_ALVO,
        "porta_origem": PORTA_DESCONHECIDA,
        "payload": pacote.serializar(pacote.montar_pacote("S", "C", 6, 2, 25.0)),
        "esperado": [(NO_ALVO, config.ACAO_DESCARTE_REMETENTE, "remetente_fora_da_tabela", None)],
    },
    {
        "nome": "controle_valido",
        "descricao": "leitura válida do sensor: a rede continua entregando após o lixo",
        "destino": NO_ALVO,
        "sequencia": 900,
        "porta_origem": config.PORTAS[config.SENSOR],
        "payload": pacote.serializar(pacote.montar_pacote("S", "C", 900, 2, 27.4)),
        "esperado": [
            (NO_ALVO, config.ACAO_ENCAMINHAMENTO, None, 900),
            (config.COLETOR, config.ACAO_ENTREGA, None, 900),
        ],
    },
]


# --- utilidades -------------------------------------------------------------
def agora_iso() -> str:
    """Horário local em ISO 8601 com microssegundos."""
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def ambiente_do_filho() -> dict[str, str]:
    """Ambiente com ``src/`` no caminho de importação e saída em UTF-8."""
    ambiente = dict(os.environ)
    origem = str(RAIZ / "src")
    ambiente["PYTHONPATH"] = (
        origem + os.pathsep + ambiente["PYTHONPATH"]
        if ambiente.get("PYTHONPATH")
        else origem
    )
    ambiente["PYTHONIOENCODING"] = "utf-8"
    return ambiente


def iniciar(no: str, execucao: str, pasta: Path, saidas: dict[str, Any]) -> subprocess.Popen:
    """Sobe um nó da rede com a saída de console em arquivo."""
    console = pasta / "console" / f"{no}.out"
    saida = open(console, "w", encoding="utf-8")
    saidas[no] = saida

    extra: dict[str, Any] = {}
    if os.name == "nt":
        extra["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        extra["start_new_session"] = True

    return subprocess.Popen(  # noqa: S603 - comando montado pelo próprio script
        [
            sys.executable,
            "-m",
            "prn_rede",
            "--no",
            no,
            "--execucao",
            execucao,
            "--pasta",
            str(pasta),
            "--duracao",
            "120",
            "--silencioso",
        ],
        cwd=str(RAIZ),
        env=ambiente_do_filho(),
        stdout=saida,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        **extra,
    )


def ler_eventos(pasta: Path, no: str) -> list[dict[str, Any]]:
    """Lê o log JSONL de um nó, ignorando linhas truncadas."""
    caminho = pasta / "logs" / f"{no}.jsonl"
    if not caminho.exists():
        return []
    eventos = []
    for linha in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
        linha = linha.strip()
        if not linha:
            continue
        try:
            eventos.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return eventos


def esperar_pronto(pasta: Path, no: str, processo: subprocess.Popen, limite: float = 15.0) -> None:
    """Espera o nó registrar ``pronto``, ou falha com mensagem clara."""
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if any(e.get("acao") == config.ACAO_PRONTO for e in ler_eventos(pasta, no)):
            return
        if processo.poll() is not None:
            raise RuntimeError(
                f"o nó {no} terminou antes de ficar pronto — a porta {config.PORTAS[no]} "
                "está em uso? Encerre a bateria T1–T7 antes de rodar o injetor."
            )
        time.sleep(0.05)
    raise RuntimeError(f"o nó {no} não registrou 'pronto' em {limite:.0f}s")


def interromper(processo: subprocess.Popen, limite: float = 5.0) -> str:
    """Encerra um nó de forma ordenada quando possível; devolve o método usado."""
    if processo.poll() is not None:
        return "ja_encerrado"
    metodo = "terminate"
    try:
        if os.name == "nt":
            processo.send_signal(signal.CTRL_BREAK_EVENT)
            metodo = "ctrl_break"
        else:
            processo.send_signal(signal.SIGTERM)
            metodo = "sigterm"
    except (OSError, ValueError):
        processo.terminate()
    try:
        processo.wait(timeout=limite)
    except subprocess.TimeoutExpired:
        processo.kill()
        processo.wait()
        metodo = "kill"
    return metodo


def injetar(caso: dict[str, Any]) -> tuple[bool, str]:
    """Envia o datagrama de um caso a partir da porta de origem indicada."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as soquete:
        soquete.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            soquete.bind((config.ENDERECO, caso["porta_origem"]))
        except OSError as erro:
            return False, f"não foi possível usar a porta {caso['porta_origem']}: {erro}"
        try:
            enviados = soquete.sendto(
                caso["payload"], (config.ENDERECO, config.PORTAS[caso["destino"]])
            )
        except OSError as erro:
            return False, f"falha no envio: {erro}"
    return enviados == len(caso["payload"]), f"{enviados} bytes"


# --- verificação ------------------------------------------------------------
def conferir(pasta: Path) -> tuple[list[dict[str, Any]], bool]:
    """Confere nos logs se cada expectativa dos casos apareceu."""
    resultados: list[dict[str, Any]] = []
    tudo_ok = True

    for caso in CASOS:
        achados = []
        for no, acao, motivo, sequencia in caso["esperado"]:
            eventos = [
                evento
                for evento in ler_eventos(pasta, no)
                if evento.get("acao") == acao
                and (motivo is None or evento.get("motivo") == motivo)
                and (sequencia is None or evento.get("sequencia") == sequencia)
            ]
            ok = bool(eventos)
            tudo_ok = tudo_ok and ok
            rotulo = f"{no} {acao}"
            if motivo:
                rotulo += f" ({motivo})"
            if sequencia is not None:
                rotulo += f" seq={sequencia}"
            achados.append({"esperado": rotulo, "ok": ok, "ocorrencias": len(eventos)})
        resultados.append({"caso": caso["nome"], "descricao": caso["descricao"], "verificacoes": achados})

    return resultados, tudo_ok


# --- execução ---------------------------------------------------------------
def criar_pasta(opcoes: argparse.Namespace) -> tuple[Path, str]:
    """Cria (ou reutiliza) a pasta da execução de injeção."""
    if opcoes.pasta:
        pasta = Path(opcoes.pasta).resolve()
        execucao = pasta.name
    else:
        carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
        execucao = f"injecao_{carimbo}"
        pasta = Path(opcoes.raw).resolve() / "injecao" / execucao
    (pasta / "logs").mkdir(parents=True, exist_ok=True)
    (pasta / "console").mkdir(parents=True, exist_ok=True)
    return pasta, execucao


def executar(opcoes: argparse.Namespace) -> int:
    """Sobe a rede mínima, injeta os casos e confere os descartes."""
    pasta, execucao = criar_pasta(opcoes)
    inicio = agora_iso()

    print("==> injeção de pacotes inválidos", flush=True)
    print(f"==> execução : {execucao}", flush=True)
    print(f"==> pasta    : {pasta}", flush=True)
    print(f"==> nós      : {' '.join(ORDEM_SUBIDA)}", flush=True)

    saidas: dict[str, Any] = {}
    processos: dict[str, subprocess.Popen] = {}
    registro = Registro(NOME_INJETOR, execucao, pasta, imprimir=False)
    enviados: list[dict[str, Any]] = []

    try:
        for no in ORDEM_SUBIDA:
            processos[no] = iniciar(no, execucao, pasta, saidas)
            esperar_pronto(pasta, no, processos[no])
            print(f"    {no} pronto (porta {config.PORTAS[no]})", flush=True)

        for caso in CASOS:
            enviado, detalhe = injetar(caso)
            enviados.append({"caso": caso["nome"], "enviado": enviado, "detalhe": detalhe})
            registro.evento(
                "injecao_enviada",
                remetente=f"porta_{caso['porta_origem']}",
                proximo=caso["destino"],
                sequencia=caso.get("sequencia"),
                motivo=caso["nome"],
                erro=None if enviado else detalhe,
            )
            estado = "enviado" if enviado else f"FALHOU ({detalhe})"
            print(f"    {caso['nome']:<28} -> {caso['destino']}: {estado}", flush=True)
            time.sleep(0.1)

        print(f"--> aguardando {opcoes.espera:g}s para o processamento", flush=True)
        time.sleep(opcoes.espera)
    finally:
        for processo in processos.values():
            interromper(processo)
        registro.fechar()
        for saida in saidas.values():
            saida.close()

    resultados, tudo_ok = conferir(pasta)

    print()
    print("==> conferência nos logs")
    for resultado in resultados:
        for verificacao in resultado["verificacoes"]:
            marca = "ok " if verificacao["ok"] else "FALTA"
            print(
                f"    {marca} {resultado['caso']:<28} {verificacao['esperado']}"
                + (f"  ({verificacao['ocorrencias']} ocorrência(s))" if verificacao["ocorrencias"] > 1 else ""),
                flush=True,
            )

    resumo = {
        "execucao": execucao,
        "inicio": inicio,
        "fim": agora_iso(),
        "alvos": [NO_ALVO, NO_ALVO_2],
        "portas": {no: config.PORTAS[no] for no in ORDEM_SUBIDA},
        "porta_desconhecida": PORTA_DESCONHECIDA,
        "espera_s": opcoes.espera,
        "casos": resultados,
        "envios": enviados,
        "conferiu": tudo_ok,
        "ambiente": {"python": sys.version.split()[0], "sistema": os.name},
    }
    caminho = pasta / "injecao.json"
    caminho.write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print()
    print(f"==> resumo  : {caminho}", flush=True)
    print(f"==> logs    : {pasta / 'logs'}", flush=True)
    print(f"==> resultado: {'todas as expectativas apareceram' if tudo_ok else 'ALGUMA EXPECTATIVA FALTOU'}", flush=True)
    return 0 if tudo_ok else 1


def construir_parser() -> argparse.ArgumentParser:
    """Analisador de argumentos do injetor."""
    parser = argparse.ArgumentParser(
        prog="injetor.py",
        description="Injeta pacotes inválidos e confere os descartes nos logs.",
    )
    parser.add_argument(
        "--pasta",
        default=None,
        help="pasta da execução (padrão: data/raw/injecao/injecao_<carimbo>)",
    )
    parser.add_argument(
        "--raw",
        default=str(RAIZ / "data" / "raw"),
        help="pasta base das execuções (padrão: data/raw)",
    )
    parser.add_argument(
        "--espera",
        type=float,
        default=1.0,
        help="espera para o processamento dos datagramas, em segundos (padrão: 1)",
    )
    parser.add_argument(
        "--listar",
        action="store_true",
        help="apenas lista os casos injetados",
    )
    return parser


def principal(argv: list[str] | None = None) -> int:
    """Ponto de entrada do injetor."""
    opcoes = construir_parser().parse_args(argv)
    if opcoes.listar:
        for caso in CASOS:
            print(f"{caso['nome']:<28} {caso['destino']:<2} porta {caso['porta_origem']:<5} {caso['descricao']}")
        return 0
    try:
        return executar(opcoes)
    except RuntimeError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(principal())
