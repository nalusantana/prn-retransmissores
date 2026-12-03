"""config.py — topologia, portas e constantes da rede PRN.

Este é o único lugar que decide conectividade: quem cada nó pode ouvir e para
quem pode enviar. Nenhum outro módulo escolhe vizinho por conta própria, de modo
que a rede descrita no enunciado fica auditável em um arquivo só.

Topologia (dois caminhos, três saltos por caminho)::

    S ──► R1 ──► R2 ──┐
     ╲                ├──► C
      ╲──► R3 ──► R4 ─┘

Portas: uma porta UDP fixa por nó, usada tanto para envio quanto para recepção.
O remetente de cada salto é identificado pelo endereço e pela porta de origem do
datagrama, e não por um campo do pacote.

Variável de ambiente:

    PRN_PORTA_BASE   desloca a faixa de portas (padrão 9101). Existe para os
                     testes automatizados rodarem em paralelo a uma execução
                     normal, sem conflito de porta.
"""

from __future__ import annotations

import os

# --- papéis -----------------------------------------------------------------
SENSOR = "S"
COLETOR = "C"
RETRANSMISSORES = ("R1", "R2", "R3", "R4")
NOS = (SENSOR, "R1", "R2", "R3", "R4", COLETOR)

# --- endereçamento ----------------------------------------------------------
# Todos os seis processos rodam na mesma máquina (emulação em loopback).
ENDERECO = "127.0.0.1"

PORTA_BASE = int(os.environ.get("PRN_PORTA_BASE", "9101"))

# Porta UDP fixa por nó, sempre na mesma faixa, para facilitar a conferência.
PORTAS = {no: PORTA_BASE + indice for indice, no in enumerate(NOS)}

# Caminho inverso (porta -> nome) usado para identificar o remetente do salto.
NOS_POR_PORTA = {porta: no for no, porta in PORTAS.items()}

# --- conectividade permitida (tabela 3 do enunciado) ------------------------
# Cada nó envia somente aos destinatários desta tabela.
VIZINHOS = {
    SENSOR: ("R1", "R3"),
    "R1": ("R2",),
    "R2": (COLETOR,),
    "R3": ("R4",),
    "R4": (COLETOR,),
    COLETOR: (),
}

# Remetentes aceitos por nó, derivados da vizinhança para nunca divergirem.
REMETENTES = {no: tuple(origem for origem, destinos in VIZINHOS.items() if no in destinos) for no in NOS}

# Os dois caminhos completos, úteis na documentação e na consolidação.
CAMINHOS = (
    (SENSOR, "R1", "R2", COLETOR),
    (SENSOR, "R3", "R4", COLETOR),
)

# --- parâmetros do protocolo ------------------------------------------------
# TTL do pacote montado no sensor. A cópia que sai do sensor perde um salto
# (sai com ``TTL_INICIAL - 1``), como pede a seção 5 do enunciado; por isso o T6
# (TTL inicial 2) faz as cópias chegarem a R2 e R4 com TTL 0.
TTL_INICIAL = 3
INTERVALO_LEITURA = 2.0  # segundos entre leituras consecutivas
TEMPERATURA_MINIMA = 24.0  # °C — faixa da leitura fictícia
TEMPERATURA_MAXIMA = 32.0  # °C
SEMENTE_PADRAO = 42  # semente da leitura fictícia (execuções reprodutíveis)
TEMPO_DRENO = 5.0  # segundos de espera antes de encerrar os receptores

# Campos obrigatórios do pacote, na ordem em que o enunciado os apresenta.
CAMPOS = ("origem", "destino", "sequencia", "ttl", "temperatura_c")

# --- ações registradas nos logs ---------------------------------------------
# Cada ação distingue um evento diferente, como pede a seção 9 do enunciado.
ACAO_PRONTO = "pronto"
ACAO_LEITURA_GERADA = "leitura_gerada"
ACAO_ENVIO_TENTATIVA = "envio_tentativa"
ACAO_ENVIO_ACEITO = "envio_aceito"
ACAO_ENVIO_ERRO = "envio_erro"
ACAO_RECEPCAO = "recepcao"
ACAO_ENCAMINHAMENTO = "encaminhamento"
ACAO_ENTREGA = "entrega"
ACAO_DUPLICATA = "duplicata"
ACAO_DESCARTE_TTL = "descarte_ttl"
ACAO_DESCARTE_DUPLICATA = "descarte_duplicata"
ACAO_DESCARTE_REMETENTE = "descarte_remetente"
ACAO_DESCARTE_FORMATO = "descarte_formato"
ACAO_ERRO_SOCKET = "erro_socket"
ACAO_PAUSA_INICIO = "pausa_inicio"
ACAO_PAUSA_FIM = "pausa_fim"
ACAO_INTERRUPCAO = "interrupcao"
ACAO_ENCERRAMENTO = "encerramento"

ACOES_DESCARTE = (
    ACAO_DESCARTE_TTL,
    ACAO_DESCARTE_DUPLICATA,
    ACAO_DESCARTE_REMETENTE,
    ACAO_DESCARTE_FORMATO,
)


def porta(no: str) -> int:
    """Devolve a porta UDP fixa do nó."""
    if no not in PORTAS:
        raise ValueError(f"nó desconhecido: {no!r} (esperado um de {', '.join(NOS)})")
    return PORTAS[no]


def proximo(no: str) -> str | None:
    """Devolve o próximo nó do caminho, ou ``None`` para o coletor."""
    destinos = VIZINHOS[no]
    return destinos[0] if destinos else None
