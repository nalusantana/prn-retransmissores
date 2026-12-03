#!/usr/bin/env python3
"""executar_teste.py — sobe os seis processos e executa um cenário de teste.

Cada cenário (T1 a T7, seção 8 do enunciado) é descrito em ``CENARIOS``: quais
nós sobem, quantas leituras o sensor gera, qual o TTL inicial e quais nós são
desligados durante a pausa depois da leitura 10. O script:

1. abre ``data/raw/<TESTE>/<AAAAmmdd-HHMMSS>/`` para a execução;
2. sobe os receptores antes do sensor (o coletor primeiro);
3. espera cada nó registrar ``pronto`` no próprio log;
4. durante a pausa do sensor, desliga os nós do cenário;
5. depois das leituras, espera o dreno e encerra o que restou;
6. grava ``execucao.json`` com parâmetros, versões e interrupções.

A interrupção é registrada em dois lugares: no ``execucao.json`` (pelo
orquestrador) e no log do nó, quando o sistema permite um término ordenado
(``SIGTERM`` no Linux, ``CTRL_BREAK`` no Windows).

Uso:
    python scripts/executar_teste.py T2
    python scripts/executar_teste.py T3 --dreno 8
    python scripts/executar_teste.py T7 --intervalo 0.2
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from prn_rede import config  # noqa: E402

TODOS = list(config.NOS)

# --- cenários da seção 8 do enunciado --------------------------------------
CENARIOS: dict[str, dict[str, Any]] = {
    "T1": {
        "descricao": "Um caminho: S, R1, R2 e C.",
        "nos": ["S", "R1", "R2", "C"],
        "leituras": 10,
    },
    "T2": {
        "descricao": "Dois caminhos: os seis nós ativos.",
        "nos": TODOS,
        "leituras": 10,
    },
    "T3": {
        "descricao": "Falha de R1 durante a pausa após a leitura 10.",
        "nos": TODOS,
        "leituras": 20,
        "pausa_apos": 10,
        "pausa_segundos": 12.0,
        "desligar": ["R1"],
    },
    "T4": {
        "descricao": "Falha de R2 durante a pausa após a leitura 10.",
        "nos": TODOS,
        "leituras": 20,
        "pausa_apos": 10,
        "pausa_segundos": 12.0,
        "desligar": ["R2"],
    },
    "T5": {
        "descricao": "Falha dos dois caminhos: R2 e R4 desligados na pausa.",
        "nos": TODOS,
        "leituras": 20,
        "pausa_apos": 10,
        "pausa_segundos": 12.0,
        "desligar": ["R2", "R4"],
    },
    "T6": {
        "descricao": "TTL inicial 2: as cópias morrem em R2 e R4.",
        "nos": TODOS,
        "leituras": 10,
        "ttl_inicial": 2,
    },
    "T7": {
        "descricao": "Pacote repetido: duas cópias da mesma leitura em R1.",
        "nos": ["S", "R1", "R2", "C"],
        "leituras": 1,
        "modo": "repetido",
        "copias": 2,
    },
}

# Ordem de subida: o coletor primeiro, depois os retransmissores de trás para
# frente, e o sensor por último — os receptores ficam prontos antes do envio.
ORDEM_SUBIDA = ["C", "R2", "R4", "R1", "R3", "S"]


# --- utilidades -------------------------------------------------------------
def agora_iso() -> str:
    """Horário local em ISO 8601 com milissegundos."""
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def linhas_do_log(pasta: Path, no: str) -> list[dict[str, Any]]:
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


def contem_acao(pasta: Path, no: str, acao: str) -> bool:
    """``True`` se o nó já registrou a ação no log (indicador de progresso)."""
    return any(evento.get("acao") == acao for evento in linhas_do_log(pasta, no))


def criar_execucao(base: Path, teste: str) -> tuple[Path, str]:
    """Cria a pasta da execução e devolve ``(pasta, identificador)``."""
    carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
    execucao = f"{teste}_{carimbo}"
    pasta = base / teste / execucao
    (pasta / "logs").mkdir(parents=True, exist_ok=True)
    (pasta / "console").mkdir(parents=True, exist_ok=True)
    return pasta, execucao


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


def comando_do_no(no: str, execucao: str, pasta: Path, cenario: dict[str, Any]) -> list[str]:
    """Monta a linha de comando de um nó do cenário."""
    comando = [
        sys.executable,
        "-m",
        "prn_rede",
        "--no",
        no,
        "--execucao",
        execucao,
        "--pasta",
        str(pasta),
    ]
    if no == config.SENSOR:
        comando += [
            "--leituras",
            str(cenario.get("leituras", 10)),
            "--intervalo",
            str(cenario.get("intervalo", config.INTERVALO_LEITURA)),
            "--ttl-inicial",
            str(cenario.get("ttl_inicial", config.TTL_INICIAL)),
            "--pausa-apos",
            str(cenario.get("pausa_apos", 0)),
            "--pausa-segundos",
            str(cenario.get("pausa_segundos", 0.0)),
            "--modo",
            str(cenario.get("modo", "periodico")),
            "--copias",
            str(cenario.get("copias", 1)),
            "--semente",
            str(cenario.get("semente", config.SEMENTE_PADRAO)),
        ]
    else:
        comando += ["--duracao", str(cenario.get("duracao_receptor", 900))]
    return comando


def iniciar(
    no: str,
    execucao: str,
    pasta: Path,
    cenario: dict[str, Any],
    saidas: dict[str, Any],
) -> subprocess.Popen:
    """Sobe o processo do nó com a saída de console em arquivo."""
    console = pasta / "console" / f"{no}.out"
    saida = open(console, "w", encoding="utf-8")
    saidas[no] = saida

    extra: dict[str, Any] = {}
    if os.name == "nt":
        # Grupo próprio no Windows: permite encerrar o nó com CTRL_BREAK, que o
        # Python do filho trata como SIGBREAK e converte em término ordenado.
        extra["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        extra["start_new_session"] = True

    return subprocess.Popen(  # noqa: S603 - comando montado pelo próprio script
        comando_do_no(no, execucao, pasta, cenario),
        cwd=str(RAIZ),
        env=ambiente_do_filho(),
        stdout=saida,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        **extra,
    )


def aguardar_pronto(pasta: Path, no: str, processo: subprocess.Popen, limite: float = 15.0) -> bool:
    """Espera o nó registrar ``pronto`` no log depois de abrir o socket."""
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if contem_acao(pasta, no, config.ACAO_PRONTO):
            return True
        if processo.poll() is not None:
            return False
        time.sleep(0.05)
    return False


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
        metodo = "terminate"
        processo.terminate()

    try:
        processo.wait(timeout=limite)
    except subprocess.TimeoutExpired:
        processo.kill()
        processo.wait()
        metodo = "kill"
    return metodo


def esperar_sensor(
    pasta: Path,
    processo: subprocess.Popen,
    cenario: dict[str, Any],
    desligar: list[str],
    processos: dict[str, subprocess.Popen],
    interrupcoes: list[dict[str, Any]],
    limite: float,
    espera_transito: float = 1.0,
) -> None:
    """Acompanha o sensor e aplica as falhas previstas durante a pausa.

    A ordem do enunciado é: pausar o sensor, **aguardar o processamento das
    mensagens em trânsito**, desligar os nós indicados e retomar na leitura
    seguinte. A pausa de 12 s dá a janela; ``espera_transito`` é o intervalo
    explícito dado ao trânsito antes de derrubar os nós.
    """
    pausa_atuada = False
    fim = time.monotonic() + limite

    while processo.poll() is None:
        if time.monotonic() > fim:
            print(f"AVISO: limite de {limite:.0f}s atingido; encerrando o sensor.", flush=True)
            interromper(processo)
            break

        if desligar and not pausa_atuada and contem_acao(pasta, config.SENSOR, config.ACAO_PAUSA_INICIO):
            pausa_atuada = True
            print(
                f"--> pausa detectada; aguardando {espera_transito:g}s para o trânsito terminar",
                flush=True,
            )
            time.sleep(espera_transito)
            print(f"--> desligando {', '.join(desligar)}", flush=True)
            for no in desligar:
                alvo = processos.get(no)
                if alvo is None:
                    continue
                horario = agora_iso()
                metodo = interromper(alvo)
                interrupcoes.append(
                    {
                        "no": no,
                        "horario": horario,
                        "apos_sequencia": cenario.get("pausa_apos", 0),
                        "motivo": "falha_do_cenario",
                        "metodo": metodo,
                        "espera_transito_s": espera_transito,
                    }
                )
                print(f"    {no} encerrado ({metodo})", flush=True)

        time.sleep(0.1)

    if desligar and not pausa_atuada:
        # Cinto de segurança: o cenário previa falha, mas a pausa não apareceu.
        for no in desligar:
            alvo = processos.get(no)
            if alvo is not None and alvo.poll() is None:
                interrupcoes.append(
                    {
                        "no": no,
                        "horario": agora_iso(),
                        "apos_sequencia": None,
                        "motivo": "falha_do_cenario_fora_da_pausa",
                        "metodo": interromper(alvo),
                    }
                )


def resumo_da_execucao(pasta: Path, nos: list[str]) -> dict[str, dict[str, int]]:
    """Conta, por nó e por ação, os eventos registrados no teste."""
    resumo: dict[str, dict[str, int]] = {}
    for no in nos:
        contagem: dict[str, int] = {}
        for evento in linhas_do_log(pasta, no):
            acao = evento.get("acao") or "?"
            contagem[acao] = contagem.get(acao, 0) + 1
        resumo[no] = contagem
    return resumo


def salvar_execucao(
    pasta: Path,
    execucao: str,
    teste: str,
    cenario: dict[str, Any],
    inicio: str,
    interrupcoes: list[dict[str, Any]],
) -> Path:
    """Grava ``execucao.json`` com o cenário, as versões e as interrupções."""
    conteudo = {
        "execucao": execucao,
        "teste": teste,
        "descricao": cenario["descricao"],
        "inicio": inicio,
        "fim": agora_iso(),
        "parametros": {
            "leituras": cenario.get("leituras", 10),
            "intervalo_s": cenario.get("intervalo", config.INTERVALO_LEITURA),
            "ttl_inicial": cenario.get("ttl_inicial", config.TTL_INICIAL),
            "pausa_apos": cenario.get("pausa_apos", 0),
            "pausa_segundos": cenario.get("pausa_segundos", 0.0),
            "espera_transito_s": cenario.get("espera_transito", 1.0),
            "modo": cenario.get("modo", "periodico"),
            "copias": cenario.get("copias", 1),
            "semente": cenario.get("semente", config.SEMENTE_PADRAO),
            "temperatura_faixa_c": [config.TEMPERATURA_MINIMA, config.TEMPERATURA_MAXIMA],
        },
        "nos": cenario["nos"],
        "portas": {no: config.PORTAS[no] for no in cenario["nos"]},
        "vizinhos": {no: list(config.VIZINHOS[no]) for no in cenario["nos"]},
        "remetentes_aceitos": {no: list(config.REMETENTES[no]) for no in cenario["nos"]},
        "interrupcoes": interrupcoes,
        "ambiente": {
            "python": platform.python_version(),
            "sistema": f"{platform.system()} {platform.release()}",
            "maquina": platform.machine(),
            # Só o nome do interpretador: o caminho absoluto varia por máquina e
            # não acrescenta nada a um registro que vai para o repositório.
            "executavel": Path(sys.executable).name,
        },
    }
    caminho = pasta / "execucao.json"
    caminho.write_text(json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return caminho


# --- execução ---------------------------------------------------------------
def executar(teste: str, opcoes: argparse.Namespace) -> int:
    """Executa um cenário completo e devolve o código de saída do processo."""
    cenario = dict(CENARIOS[teste])
    if opcoes.intervalo is not None:
        cenario["intervalo"] = opcoes.intervalo
    cenario["espera_transito"] = getattr(opcoes, "espera_transito", 1.0)

    base = Path(opcoes.raw).resolve()
    pasta, execucao = criar_execucao(base, teste)
    inicio = agora_iso()

    print(f"==> {teste}: {cenario['descricao']}", flush=True)
    print(f"==> execução : {execucao}", flush=True)
    print(f"==> pasta    : {pasta}", flush=True)
    print(f"==> nós      : {' '.join(cenario['nos'])}", flush=True)
    print(f"==> portas   : " + " ".join(f"{no}={config.PORTAS[no]}" for no in cenario["nos"]), flush=True)

    saidas: dict[str, Any] = {}
    processos: dict[str, subprocess.Popen] = {}
    interrupcoes: list[dict[str, Any]] = []

    try:
        for no in ORDEM_SUBIDA:
            if no not in cenario["nos"]:
                continue
            processos[no] = iniciar(no, execucao, pasta, cenario, saidas)
            if not aguardar_pronto(pasta, no, processos[no]):
                print(f"ERRO: o nó {no} não registrou 'pronto'; abortando.", file=sys.stderr, flush=True)
                return 1
            print(f"    {no} pronto (porta {config.PORTAS[no]})", flush=True)

        sensor = processos[config.SENSOR]
        desligar = list(cenario.get("desligar", []))
        leituras = cenario.get("leituras", 10)
        intervalo = cenario.get("intervalo", config.INTERVALO_LEITURA)
        limite = leituras * intervalo + cenario.get("pausa_segundos", 0.0) + opcoes.folga

        print(f"--> sensor gerando {leituras} leitura(s) a cada {intervalo:g}s", flush=True)
        esperar_sensor(
            pasta,
            sensor,
            cenario,
            desligar,
            processos,
            interrupcoes,
            limite,
            cenario.get("espera_transito", 1.0),
        )

        codigo = sensor.poll()
        if codigo not in (0, None):
            print(f"AVISO: o sensor terminou com código {codigo}.", flush=True)

        print(f"--> aguardando {opcoes.dreno:g}s para o trânsito terminar", flush=True)
        time.sleep(opcoes.dreno)

        for no, processo in processos.items():
            if processo.poll() is None:
                interrupcoes.append(
                    {
                        "no": no,
                        "horario": agora_iso(),
                        "apos_sequencia": None,
                        "motivo": "fim_do_teste",
                        "metodo": interromper(processo),
                    }
                )
    finally:
        for processo in processos.values():
            if processo.poll() is None:
                processo.kill()
                processo.wait()
        for saida in saidas.values():
            saida.close()

    caminho = salvar_execucao(pasta, execucao, teste, cenario, inicio, interrupcoes)

    resumo = resumo_da_execucao(pasta, cenario["nos"])
    print("==> resumo por nó", flush=True)
    for no in cenario["nos"]:
        contagem = resumo[no]
        texto = " ".join(f"{acao}={quantidade}" for acao, quantidade in sorted(contagem.items()))
        print(f"    {no:<2} {texto}", flush=True)

    entregas = pasta / "entregas.csv"
    if entregas.exists():
        linhas = max(0, len(entregas.read_text(encoding="utf-8").splitlines()) - 1)
        print(f"    C entregas.csv: {linhas} leitura(s) única(s)", flush=True)

    print(f"==> metadados: {caminho}", flush=True)
    return 0


def construir_parser() -> argparse.ArgumentParser:
    """Analisador de argumentos do orquestrador."""
    parser = argparse.ArgumentParser(
        prog="executar_teste.py",
        description="Executa um cenário de teste da rede PRN (T1 a T7).",
    )
    parser.add_argument(
        "teste",
        nargs="?",
        choices=sorted(CENARIOS),
        help="cenário a executar (omita com --listar)",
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
        default=config.TEMPO_DRENO,
        help=f"espera antes de encerrar os receptores (padrão: {config.TEMPO_DRENO})",
    )
    parser.add_argument(
        "--espera-transito",
        type=float,
        default=1.0,
        help="espera do trânsito dentro da pausa, antes de desligar os nós (padrão: 1 s)",
    )
    parser.add_argument(
        "--folga",
        type=float,
        default=60.0,
        help="folga no limite de tempo do sensor, em segundos (padrão: 60)",
    )
    parser.add_argument(
        "--listar",
        action="store_true",
        help="apenas lista os cenários disponíveis",
    )
    return parser


def principal(argv: list[str] | None = None) -> int:
    """Ponto de entrada do orquestrador."""
    parser = construir_parser()
    opcoes = parser.parse_args(argv)
    if opcoes.listar:
        for teste, cenario in CENARIOS.items():
            print(f"{teste}: {cenario['descricao']}")
        return 0
    if not opcoes.teste:
        parser.error("informe o teste a executar (T1 a T7) ou use --listar")
    return executar(opcoes.teste, opcoes)


if __name__ == "__main__":
    raise SystemExit(principal())
