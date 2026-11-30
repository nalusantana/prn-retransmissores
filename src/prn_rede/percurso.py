"""percurso.py — reconstrução do percurso de uma leitura a partir dos logs.

A seção 10 do enunciado pede que uma leitura seja seguida pelos registros de
cada nó. Este módulo lê todos os ``logs/*.jsonl`` de uma execução, filtra o
identificador ``(origem, sequencia)`` e monta a linha do tempo do salto a salto.

Como o relógio do sistema atualiza em tiques, vários eventos de nós diferentes
podem cair no mesmo horário. Nesse empate a ordenação usa o TTL decrescente
(primeiro salto antes do segundo) e depois a ordem de registro em cada nó, o que
reconstrói a ordem causal em vez da ordem alfabética dos nomes.

Uso:
    from prn_rede import percurso
    etapas = percurso.etapas("data/raw/T2/T2_20261119-143012", 42, resumido=True)
    print(percurso.tabela_markdown(etapas))

Ou, pela linha de comando:

    python scripts/percurso.py --execucao T2 --sequencia 42
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import config

# Colunas da tabela gerada.
COLUNAS = ("etapa", "horario", "no", "acao", "remetente", "proximo", "ttl", "temperatura_c")

# Chave interna usada só para a ordenação (não sai na tabela).
INDICE = "_indice_no_arquivo"

# Ações que resumem o percurso: geração, recepções, encaminhamentos, entrega,
# duplicata e descartes. Deixam de fora só as tentativas e os aceites de envio.
ACOES_ESSENCIAIS = (
    config.ACAO_LEITURA_GERADA,
    config.ACAO_RECEPCAO,
    config.ACAO_ENCAMINHAMENTO,
    config.ACAO_ENTREGA,
    config.ACAO_DUPLICATA,
    *config.ACOES_DESCARTE,
)


def chave_de_ordem(evento: dict[str, Any]) -> tuple[Any, ...]:
    """Chave de ordenação cronológica com desempate causal.

    O horário do log é o do relógio do sistema, que atualiza em tiques: vários
    eventos de nós diferentes podem cair no mesmo tique. Nesse empate, a ordem
    é decidida pelo TTL decrescente (o primeiro salto de uma leitura tem TTL
    maior que o segundo, e assim por diante), depois pela posição do nó na
    topologia e, por fim, pela ordem de registro no arquivo daquele nó. O
    resultado é a ordem causal do percurso, e não a ordem alfabética dos nomes.
    """
    ttl = evento.get("ttl")
    profundidade = -(ttl if isinstance(ttl, int) else -1)
    no = evento.get("no") or ""
    posicao = config.NOS.index(no) if no in config.NOS else len(config.NOS)
    return (
        evento.get("horario") or "",
        profundidade,
        posicao,
        evento.get(INDICE) or 0,
    )


def carregar_eventos(pasta_execucao: Path | str) -> list[dict[str, Any]]:
    """Lê todos os logs da execução e devolve os eventos em ordem causal."""
    pasta_logs = Path(pasta_execucao) / "logs"
    if not pasta_logs.is_dir():
        raise FileNotFoundError(f"pasta de logs não encontrada: {pasta_logs}")

    eventos: list[dict[str, Any]] = []
    for arquivo in sorted(pasta_logs.glob("*.jsonl")):
        with open(arquivo, encoding="utf-8") as entrada:
            for indice, linha in enumerate(entrada):
                linha = linha.strip()
                if not linha:
                    continue
                try:
                    evento = json.loads(linha)
                except json.JSONDecodeError:
                    continue
                evento[INDICE] = indice
                eventos.append(evento)

    # O horário ISO 8601 com microssegundos ordena como texto.
    eventos.sort(key=chave_de_ordem)
    return eventos


def da_leitura(
    eventos: list[dict[str, Any]],
    sequencia: int,
    origem: str = config.SENSOR,
) -> list[dict[str, Any]]:
    """Filtra os eventos que pertencem a uma leitura específica."""
    return [
        evento
        for evento in eventos
        if evento.get("sequencia") == sequencia and evento.get("origem") == origem
    ]


def etapas(
    pasta_execucao: Path | str,
    sequencia: int,
    origem: str = config.SENSOR,
    resumido: bool = False,
) -> list[dict[str, Any]]:
    """Devolve a linha do tempo de uma leitura, salto a salto.

    Com ``resumido=True`` ficam só as ações essenciais (geração, recepção,
    encaminhamento, entrega, duplicata e descartes), o que rende uma tabela
    curta o suficiente para a tabela de resultados.
    """
    selecionados = da_leitura(carregar_eventos(pasta_execucao), sequencia, origem)
    if resumido:
        selecionados = [evento for evento in selecionados if evento.get("acao") in ACOES_ESSENCIAIS]
    saida = []
    for indice, evento in enumerate(selecionados, start=1):
        saida.append(
            {
                "etapa": indice,
                "horario": (evento.get("horario") or "")[11:23],
                "no": evento.get("no"),
                "acao": evento.get("acao"),
                "remetente": evento.get("remetente"),
                "proximo": evento.get("proximo"),
                "ttl": evento.get("ttl"),
                "temperatura_c": evento.get("temperatura_c"),
            }
        )
    return saida


def _celula(valor: Any) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, float):
        return f"{valor:.1f}".replace(".", ",")
    return str(valor)


def tabela_markdown(linhas: list[dict[str, Any]]) -> str:
    """Formata as etapas como tabela Markdown, pronta para a documentação."""
    if not linhas:
        return "_(nenhum evento encontrado para esta leitura)_"

    cabecalho = ("Etapa", "Horário", "Nó", "Ação", "Remetente", "Próximo", "TTL", "Temp. (°C)")
    texto = ["| " + " | ".join(cabecalho) + " |", "|" + "|".join("---" for _ in cabecalho) + "|"]
    for linha in linhas:
        texto.append(
            "| "
            + " | ".join(_celula(linha.get(coluna)) for coluna in COLUNAS)
            + " |"
        )
    return "\n".join(texto)


def ramos(linhas: list[dict[str, Any]]) -> list[list[str]]:
    """Devolve os caminhos observados, do sensor até cada folha.

    As arestas saem do próprio registro de cada salto: uma ``recepcao`` no nó X
    com remetente Y é a aresta ``Y → X``. Com dois caminhos ativos aparecem dois
    ramos, como em ``S -> R1 -> R2 -> C`` e ``S -> R3 -> R4 -> C``.
    """
    arestas: dict[str, list[str]] = {}

    def adicionar(origem: str, destino: str) -> None:
        destinos = arestas.setdefault(origem, [])
        if destino not in destinos:
            destinos.append(destino)

    for linha in linhas:
        no = linha.get("no")
        if no not in config.NOS:
            continue
        if linha["acao"] == config.ACAO_RECEPCAO and linha.get("remetente") in config.NOS:
            adicionar(str(linha["remetente"]), no)
        elif linha["acao"] == config.ACAO_ENCAMINHAMENTO and linha.get("proximo"):
            adicionar(no, str(linha["proximo"]))

    def caminhar(no: str, trilha: list[str]) -> list[list[str]]:
        filhos = arestas.get(no, [])
        if not filhos:
            return [trilha]
        saida: list[list[str]] = []
        for filho in filhos:
            if filho in trilha:  # proteção contra laço acidental
                continue
            saida.extend(caminhar(filho, [*trilha, filho]))
        return saida

    return caminhar(config.SENSOR, [config.SENSOR])


def percurso_em_texto(linhas: list[dict[str, Any]]) -> str:
    """Resumo em uma linha: os ramos observados, separados por ``|``."""
    percursos = ramos(linhas)
    if not percursos:
        return "—"
    return "  |  ".join(" -> ".join(percurso) for percurso in percursos)
