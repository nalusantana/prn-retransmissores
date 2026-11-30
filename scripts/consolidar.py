#!/usr/bin/env python3
"""consolidar.py — métricas dos testes T1 a T7 e tabela de resultados.

Lê os logs JSONL e o ``entregas.csv`` de cada execução em ``data/raw/<TESTE>/``
e produz, em ``data/processed/``:

    resumo_testes.csv            uma linha por teste: geradas, únicas, duplicatas, taxa
    envios_por_no.csv            tentativas, envios aceitos e erros por nó
    descartes.csv                descartes por ação e motivo, por nó
    entregas_consolidadas.csv    todas as leituras entregues, com a coluna teste
    resultados.md                tabela esperado x observado, conferência e percurso

A conferência da seção 10 do enunciado (T2: 10 leituras únicas, 10 duplicatas,
40 encaminhamentos, 20 envios do sensor, 60 envios na rede) é recalculada a
partir dos logs, e não digitada à mão.

Uso:
    python scripts/consolidar.py
    python scripts/consolidar.py --teste T2 --teste T7
    python scripts/consolidar.py --execucao data/raw/T2/T2_20261119-143012
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from prn_rede import config, percurso  # noqa: E402

# --- o que o enunciado espera de cada cenário ------------------------------
# "leituras" e "entregas"/"duplicatas" vêm da seção 8; "nota" resume a
# evidência esperada. A consolidação compara esses valores com os logs.
ESPERADO: dict[str, dict[str, Any]] = {
    "T1": {"leituras": 10, "entregas": 10, "duplicatas": 0, "nota": "entrega pelos três saltos do caminho superior"},
    "T2": {"leituras": 10, "entregas": 10, "duplicatas": 10, "nota": "uma leitura salva por identificador e a outra cópia como duplicata"},
    "T3": {"leituras": 20, "entregas": 20, "duplicatas": 10, "nota": "novas leituras chegam pelo caminho R3-R4 após a falha de R1"},
    "T4": {"leituras": 20, "entregas": 20, "duplicatas": 10, "nota": "R1 tenta enviar a R2; o caminho R3-R4 mantém as entregas"},
    "T5": {"leituras": 20, "entregas": 10, "duplicatas": 10, "nota": "leituras 11 a 20 não chegam após a queda dos dois caminhos"},
    "T6": {"leituras": 10, "entregas": 0, "duplicatas": 0, "nota": "R2 e R4 recebem TTL 0 e descartam antes de alcançar C"},
    "T7": {"leituras": 1, "entregas": 1, "duplicatas": 0, "nota": "R1 encaminha uma cópia e descarta a repetição"},
}

DESCRICAO_CURTA = {
    "T1": "Um caminho", "T2": "Dois caminhos", "T3": "Falha de R1",
    "T4": "Falha de R2", "T5": "Dois caminhos interrompidos",
    "T6": "TTL insuficiente", "T7": "Pacote repetido",
}

COLUNAS_ENTREGAS = ("teste", "execucao", "origem", "sequencia", "temperatura_c", "ttl", "ultimo_retransmissor", "horario")


# --- descoberta das execuções ----------------------------------------------
def descobrir_execucoes(raw: Path, testes: list[str] | None = None) -> dict[str, Path]:
    """Devolve a execução mais recente de cada teste encontrada em ``raw``."""
    encontradas: dict[str, Path] = {}
    for pasta_teste in sorted(raw.glob("T*")):
        if not pasta_teste.is_dir():
            continue
        teste = pasta_teste.name
        if testes and teste not in testes:
            continue
        pastas = [p for p in pasta_teste.iterdir() if p.is_dir() and (p / "logs").is_dir()]
        if not pastas:
            continue
        encontradas[teste] = max(pastas, key=lambda p: p.name)
    return dict(sorted(encontradas.items()))


def linhas_jsonl(caminho: Path) -> list[dict[str, Any]]:
    """Lê um arquivo JSONL de eventos, ignorando linhas truncadas."""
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


def carregar_eventos(pasta: Path) -> list[dict[str, Any]]:
    """Lê os logs de todos os nós de uma execução."""
    eventos: list[dict[str, Any]] = []
    for arquivo in sorted((pasta / "logs").glob("*.jsonl")):
        eventos.extend(linhas_jsonl(arquivo))
    eventos.sort(key=lambda evento: (evento.get("horario") or "", evento.get("no") or ""))
    return eventos


def carregar_entregas(pasta: Path) -> list[dict[str, str]]:
    """Lê o CSV do coletor, se existir."""
    caminho = pasta / "entregas.csv"
    if not caminho.exists():
        return []
    with open(caminho, encoding="utf-8", newline="") as entrada:
        return list(csv.DictReader(entrada))


def carregar_metadados(pasta: Path) -> dict[str, Any]:
    """Lê o ``execucao.json`` gravado pelo orquestrador."""
    caminho = pasta / "execucao.json"
    if not caminho.exists():
        return {}
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


# --- métricas ---------------------------------------------------------------
def por_no(eventos: list[dict[str, Any]]) -> dict[str, Counter]:
    """Contagem de ações por nó."""
    contagem: dict[str, Counter] = {}
    for evento in eventos:
        no = evento.get("no") or "?"
        contagem.setdefault(no, Counter())[evento.get("acao") or "?"] += 1
    return contagem


def metricas(pasta: Path, teste: str) -> dict[str, Any]:
    """Calcula as métricas de um teste a partir dos logs."""
    eventos = carregar_eventos(pasta)
    entregas = carregar_entregas(pasta)
    contagem = por_no(eventos)
    sensor = contagem.get(config.SENSOR, Counter())
    coletor = contagem.get(config.COLETOR, Counter())

    leituras = sensor.get(config.ACAO_LEITURA_GERADA, 0)
    unicas = coletor.get(config.ACAO_ENTREGA, 0)
    duplicatas = coletor.get(config.ACAO_DUPLICATA, 0)

    envios_tentados = sum(1 for e in eventos if e.get("acao") == config.ACAO_ENVIO_TENTATIVA)
    envios_aceitos = sum(1 for e in eventos if e.get("acao") == config.ACAO_ENVIO_ACEITO)
    envios_com_erro = sum(1 for e in eventos if e.get("acao") == config.ACAO_ENVIO_ERRO)
    encaminhamentos = sum(
        1
        for e in eventos
        if e.get("acao") == config.ACAO_ENCAMINHAMENTO and e.get("no") in config.RETRANSMISSORES
    )

    descartes: Counter = Counter()
    for evento in eventos:
        if evento.get("acao") in config.ACOES_DESCARTE:
            descartes[(evento.get("no"), evento.get("acao"), evento.get("motivo"))] += 1

    erros_socket: Counter = Counter()
    for evento in eventos:
        if evento.get("acao") == config.ACAO_ERRO_SOCKET:
            erros_socket[(evento.get("no"), evento.get("motivo"))] += 1

    taxa = 100.0 * unicas / leituras if leituras else 0.0

    return {
        "teste": teste,
        "pasta": pasta,
        "metadados": carregar_metadados(pasta),
        "eventos": eventos,
        "entregas": entregas,
        "contagem": contagem,
        "leituras": leituras,
        "unicas": unicas,
        "duplicatas": duplicatas,
        "taxa": taxa,
        "envios_tentados": envios_tentados,
        "envios_aceitos": envios_aceitos,
        "envios_com_erro": envios_com_erro,
        "encaminhamentos": encaminhamentos,
        "envios_sensor": sensor.get(config.ACAO_ENVIO_ACEITO, 0),
        "descartes": descartes,
        "erros_socket": erros_socket,
        "interrupcoes": [
            e for e in eventos if e.get("acao") == config.ACAO_INTERRUPCAO
        ],
    }


def situacao(teste: str, dados: dict[str, Any]) -> str:
    """Compara o observado com o esperado e devolve um rótulo curto."""
    esperado = ESPERADO.get(teste)
    if not esperado:
        return "sem referência"
    ok = (
        dados["leituras"] == esperado["leituras"]
        and dados["unicas"] == esperado["entregas"]
        and dados["duplicatas"] == esperado["duplicatas"]
    )
    return "confere" if ok else "divergente"


# --- saídas -----------------------------------------------------------------
def escrever_resumo(dados: dict[str, dict[str, Any]], pasta: Path) -> Path:
    """Grava ``resumo_testes.csv``, uma linha por teste."""
    caminho = pasta / "resumo_testes.csv"
    with open(caminho, "w", encoding="utf-8", newline="") as saida:
        escritor = csv.writer(saida)
        escritor.writerow(
            [
                "teste", "descricao", "leituras_geradas", "entregues_unicas",
                "duplicatas_C", "taxa_entrega_pct", "encaminhamentos",
                "envios_sensor", "envios_aceitos_total", "envios_tentados",
                "envios_com_erro", "situacao", "execucao",
            ]
        )
        for teste, info in dados.items():
            escritor.writerow(
                [
                    teste,
                    DESCRICAO_CURTA.get(teste, ""),
                    info["leituras"],
                    info["unicas"],
                    info["duplicatas"],
                    f"{info['taxa']:.1f}",
                    info["encaminhamentos"],
                    info["envios_sensor"],
                    info["envios_aceitos"],
                    info["envios_tentados"],
                    info["envios_com_erro"],
                    situacao(teste, info),
                    info["pasta"].name,
                ]
            )
    return caminho


def escrever_envios_por_no(dados: dict[str, dict[str, Any]], pasta: Path) -> Path:
    """Grava ``envios_por_no.csv`` com tentativas, aceitos e erros por nó."""
    caminho = pasta / "envios_por_no.csv"
    with open(caminho, "w", encoding="utf-8", newline="") as saida:
        escritor = csv.writer(saida)
        escritor.writerow(["teste", "no", "tentativas", "aceitos", "erros", "encaminhamentos", "entregas", "duplicatas"])
        for teste, info in dados.items():
            for no in config.NOS:
                contagem = info["contagem"].get(no)
                if contagem is None:
                    continue
                escritor.writerow(
                    [
                        teste,
                        no,
                        contagem.get(config.ACAO_ENVIO_TENTATIVA, 0),
                        contagem.get(config.ACAO_ENVIO_ACEITO, 0),
                        contagem.get(config.ACAO_ENVIO_ERRO, 0),
                        contagem.get(config.ACAO_ENCAMINHAMENTO, 0),
                        contagem.get(config.ACAO_ENTREGA, 0),
                        contagem.get(config.ACAO_DUPLICATA, 0),
                    ]
                )
    return caminho


def escrever_descartes(dados: dict[str, dict[str, Any]], pasta: Path) -> Path:
    """Grava ``descartes.csv`` com os descartes por ação e motivo."""
    caminho = pasta / "descartes.csv"
    with open(caminho, "w", encoding="utf-8", newline="") as saida:
        escritor = csv.writer(saida)
        escritor.writerow(["teste", "no", "acao", "motivo", "total"])
        for teste, info in dados.items():
            for (no, acao, motivo), total in sorted(
                info["descartes"].items(), key=lambda item: (str(item[0][0]), str(item[0][1]), str(item[0][2]))
            ):
                escritor.writerow([teste, no, acao, motivo, total])
    return caminho


def escrever_entregas(dados: dict[str, dict[str, Any]], pasta: Path) -> Path:
    """Grava ``entregas_consolidadas.csv`` com as leituras de todos os testes."""
    caminho = pasta / "entregas_consolidadas.csv"
    with open(caminho, "w", encoding="utf-8", newline="") as saida:
        escritor = csv.writer(saida)
        escritor.writerow(COLUNAS_ENTREGAS)
        for teste, info in dados.items():
            for linha in info["entregas"]:
                escritor.writerow(
                    [
                        teste,
                        linha.get("execucao", ""),
                        linha.get("origem", ""),
                        linha.get("sequencia", ""),
                        linha.get("temperatura_c", ""),
                        linha.get("ttl", ""),
                        linha.get("ultimo_retransmissor", ""),
                        linha.get("horario", ""),
                    ]
                )
    return caminho


def _tabela(cabecalho: tuple[str, ...], linhas: list[tuple[Any, ...]]) -> str:
    """Monta uma tabela Markdown a partir do cabeçalho e das linhas."""
    texto = ["| " + " | ".join(cabecalho) + " |", "|" + "|".join("---" for _ in cabecalho) + "|"]
    for linha in linhas:
        texto.append("| " + " | ".join("—" if valor is None else str(valor) for valor in linha) + " |")
    return "\n".join(texto)


def escrever_resultados(dados: dict[str, dict[str, Any]], pasta: Path, sequencia_pedida: int | None = None) -> Path:
    """Grava ``resultados.md`` com a tabela de resultados do trabalho."""
    caminho = pasta / "resultados.md"
    linhas_tabela = []
    for teste, info in dados.items():
        esperado = ESPERADO.get(teste, {})
        linhas_tabela.append(
            (
                teste,
                DESCRICAO_CURTA.get(teste, ""),
                f"{esperado.get('leituras', '—')}",
                f"{info['leituras']}",
                f"{esperado.get('entregas', '—')}",
                f"{info['unicas']}",
                f"{esperado.get('duplicatas', '—')}",
                f"{info['duplicatas']}",
                f"{info['taxa']:.1f} %".replace(".", ","),
                situacao(teste, info),
            )
        )

    linhas_envios = []
    for teste, info in dados.items():
        for no in config.NOS:
            contagem = info["contagem"].get(no)
            if contagem is None:
                continue
            linhas_envios.append(
                (
                    teste,
                    no,
                    contagem.get(config.ACAO_ENVIO_TENTATIVA, 0),
                    contagem.get(config.ACAO_ENVIO_ACEITO, 0),
                    contagem.get(config.ACAO_ENCAMINHAMENTO, 0),
                    contagem.get(config.ACAO_ENTREGA, 0),
                    contagem.get(config.ACAO_DUPLICATA, 0),
                )
            )

    linhas_descartes = []
    for teste, info in dados.items():
        for (no, acao, motivo), total in sorted(
            info["descartes"].items(), key=lambda item: (str(item[0][0]), str(item[0][1]), str(item[0][2]))
        ):
            linhas_descartes.append((teste, no, acao, motivo, total))

    linhas_socket = []
    for teste, info in dados.items():
        for (no, motivo), total in sorted(info["erros_socket"].items()):
            linhas_socket.append((teste, no, motivo, total))

    partes = ["# Resultados dos testes T1 a T7", ""]
    partes.append(
        "Números extraídos diretamente dos logs JSONL e do `entregas.csv` de cada "
        "execução em `data/raw/`, pelo script `scripts/consolidar.py`. "
        "Taxa de entrega = 100 × leituras únicas entregues ÷ leituras geradas."
    )
    partes.append("")
    partes.append("## Tabela 1 — Esperado × observado")
    partes.append("")
    partes.append(
        _tabela(
            (
                "Teste", "Cenário", "Leituras (esp.)", "Leituras (obs.)",
                "Únicas (esp.)", "Únicas (obs.)", "Duplicatas (esp.)",
                "Duplicatas (obs.)", "Taxa de entrega", "Situação",
            ),
            linhas_tabela,
        )
    )
    partes.append("")

    if "T2" in dados:
        t2 = dados["T2"]
        partes.append("## Tabela 2 — Conferência do T2 (seção 10 do enunciado)")
        partes.append("")
        partes.append(
            _tabela(
                ("Grandeza", "Esperado", "Observado"),
                [
                    ("Leituras geradas pelo sensor", 10, t2["leituras"]),
                    ("Leituras únicas salvas em C", 10, t2["unicas"]),
                    ("Duplicatas registradas em C", 10, t2["duplicatas"]),
                    ("Encaminhamentos nos quatro retransmissores", 40, t2["encaminhamentos"]),
                    ("Envios realizados pelo sensor", 20, t2["envios_sensor"]),
                    ("Envios aceitos na rede (total)", 60, t2["envios_aceitos"]),
                ],
            )
        )
        partes.append("")
        partes.append(
            f"Os {t2['envios_aceitos']} envios da rede se decompõem em "
            f"{t2['envios_sensor']} do sensor (duas cópias por leitura), "
            f"{t2['encaminhamentos']} dos retransmissores (um por cópia recebida) "
            "e nenhum do coletor, que só recebe."
        )
        partes.append("")

    partes.append("## Tabela 3 — Envios por nó e por teste")
    partes.append("")
    partes.append(
        _tabela(
            ("Teste", "Nó", "Tentativas", "Envios aceitos", "Encaminhamentos", "Entregas", "Duplicatas"),
            linhas_envios,
        )
    )
    partes.append("")
    partes.append("## Tabela 4 — Descartes por nó, ação e motivo")
    partes.append("")
    partes.append(
        _tabela(("Teste", "Nó", "Ação", "Motivo", "Total"), linhas_descartes)
        if linhas_descartes
        else "_Nenhum descarte registrado nas execuções consolidadas._"
    )
    partes.append("")
    partes.append("## Tabela 5 — Erros de socket na recepção")
    partes.append("")
    partes.append(
        _tabela(("Teste", "Nó", "Motivo", "Total"), linhas_socket)
        if linhas_socket
        else "_Nenhum erro de socket registrado._"
    )
    partes.append("")
    if linhas_socket:
        partes.append(
            "O motivo `destino_inalcancavel` é o ICMP \"porta inalcançável\" que o "
            "sistema entrega ao socket quando o próximo nó foi desligado. Ele é a "
            "prova de que o envio continuou sendo aceito depois da falha: o que "
            "muda é a ausência de `recepcao` no log do destino."
        )
        partes.append("")

    if "T2" in dados:
        t2 = dados["T2"]
        sequencias = [int(linha["sequencia"]) for linha in t2["entregas"] if linha.get("sequencia")]
        escolhida = sequencia_pedida or (sequencias[len(sequencias) // 2] if sequencias else 1)
        etapas = percurso.etapas(t2["pasta"], escolhida, resumido=True)
        partes.append(f"## Percurso da leitura {escolhida} no T2")
        partes.append("")
        partes.append(
            f"Reconstrução a partir dos logs dos seis nós: **{percurso.percurso_em_texto(etapas)}**."
        )
        partes.append("")
        partes.append(percurso.tabela_markdown(etapas))
        partes.append("")

    partes.append("## Observações")
    partes.append("")
    partes.append(
        "- Um envio aceito pelo socket não comprova a chegada ao próximo nó: nos "
        "testes com falha, os envios continuam sendo aceitos para o nó desligado e "
        "o que muda é a ausência de `recepcao` no log do destino."
    )
    partes.append(
        "- Nos testes T3, T4 e T5 a pausa do sensor e a interrupção dos nós são "
        "registradas no `execucao.json` e no log de cada nó (`interrupcao`)."
    )
    partes.append(
        "- A taxa de entrega cai apenas quando os dois caminhos são interrompidos "
        "(T5) ou quando o TTL é insuficiente (T6); uma falha isolada é absorvida "
        "pelo caminho que permanece."
    )
    partes.append(
        "- Vários eventos de nós diferentes podem cair no mesmo tique do relógio do "
        "sistema. Na tabela de percurso o empate é desempatado pelo TTL decrescente "
        "(primeiro salto antes do segundo) e pela ordem de registro em cada nó, o "
        "que preserva a ordem causal."
    )
    partes.append(
        "- Em T3, T4 e T5 a interrupção é aplicada 1 s depois do início da pausa "
        "(espera do trânsito registrada em `execucao.json`), para que as mensagens já "
        "enviadas terminem de ser processadas antes da falha."
    )
    partes.append(
        "- Nenhum dos sete cenários gera `descarte_formato` nem `descarte_remetente`: "
        "essa evidência vem de `python scripts/injetor.py`, que grava a execução em "
        "`data/raw/injecao/` com o motivo de cada descarte conferido no log do nó."
    )
    partes.append("")

    caminho.write_text("\n".join(partes), encoding="utf-8")
    return caminho


# --- linha de comando -------------------------------------------------------
def construir_parser() -> argparse.ArgumentParser:
    """Analisador de argumentos da consolidação."""
    parser = argparse.ArgumentParser(
        prog="consolidar.py",
        description="Consolida os logs dos testes T1 a T7 e gera a tabela de resultados.",
    )
    parser.add_argument(
        "--raw",
        default=str(RAIZ / "data" / "raw"),
        help="pasta das execuções (padrão: data/raw)",
    )
    parser.add_argument(
        "--processed",
        default=str(RAIZ / "data" / "processed"),
        help="pasta das saídas consolidadas (padrão: data/processed)",
    )
    parser.add_argument(
        "--teste",
        action="append",
        choices=sorted(ESPERADO),
        help="restringe a consolidação a estes testes (pode repetir)",
    )
    parser.add_argument(
        "--execucao",
        action="append",
        default=None,
        help="execução específica a consolidar (caminho da pasta da execução)",
    )
    parser.add_argument(
        "--sequencia",
        type=int,
        default=None,
        help="leitura a reconstruir na tabela de resultados (padrão: a do meio do T2)",
    )
    return parser


def principal(argv: list[str] | None = None) -> int:
    """Ponto de entrada da consolidação."""
    opcoes = construir_parser().parse_args(argv)
    raw = Path(opcoes.raw).resolve()
    processed = Path(opcoes.processed).resolve()
    processed.mkdir(parents=True, exist_ok=True)

    if opcoes.execucao:
        alvos = {}
        for caminho in opcoes.execucao:
            pasta = Path(caminho).resolve()
            if not (pasta / "logs").is_dir():
                print(f"ERRO: pasta de execução sem logs/: {pasta}", file=sys.stderr)
                return 1
            alvos[pasta.parent.name or pasta.name] = pasta
    else:
        alvos = descobrir_execucoes(raw, opcoes.teste)

    if not alvos:
        print(
            f"ERRO: nenhuma execução encontrada em {raw}. "
            "Rode antes:  python scripts/executar_todos.py",
            file=sys.stderr,
        )
        return 1

    dados = {teste: metricas(pasta, teste) for teste, pasta in alvos.items()}

    saidas = [
        escrever_resumo(dados, processed),
        escrever_envios_por_no(dados, processed),
        escrever_descartes(dados, processed),
        escrever_entregas(dados, processed),
        escrever_resultados(dados, processed, opcoes.sequencia),
    ]

    print("==> execuções consolidadas")
    for teste, info in dados.items():
        print(
            f"    {teste}  geradas={info['leituras']:>2}  únicas={info['unicas']:>2}  "
            f"duplicatas={info['duplicatas']:>2}  taxa={info['taxa']:.1f}%  "
            f"[{situacao(teste, info)}]"
        )
    print("==> arquivos")
    for caminho in saidas:
        print(f"    {caminho.relative_to(RAIZ) if str(caminho).startswith(str(RAIZ)) else caminho}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
