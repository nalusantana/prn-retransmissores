"""pacote.py — pacote JSON, validação de campos e controle de duplicatas.

Tudo aqui é função pura (sem socket e sem arquivo), o que permite testar a
validação de pacotes e a regra de TTL isoladamente, como pede o critério
"controle de duplicatas, TTL e validação dos pacotes".

Formato do pacote (sugestão JSON do enunciado)::

    {"origem": "S", "destino": "C", "sequencia": 42, "ttl": 3, "temperatura_c": 27.4}

O par ``(origem, sequencia)`` identifica a leitura dentro de uma execução: as
duas cópias que percorrem caminhos diferentes preservam o identificador e a
temperatura, o que permite ao coletor reconhecer a segunda cópia como duplicata.

Uso:
    from prn_rede import pacote
    bruto = pacote.serializar(pacote.montar_pacote("S", "C", 42, 3, 27.4))
    dados, motivo = pacote.validar_pacote(bruto)
"""

from __future__ import annotations

import json
from typing import Any

from . import config

# --- motivos de descarte (vão para o campo "motivo" do log) -----------------
MOTIVO_JSON_INVALIDO = "json_invalido"
MOTIVO_NAO_OBJETO = "nao_e_objeto"
MOTIVO_CAMPO_AUSENTE = "campo_ausente"
MOTIVO_TIPO_INVALIDO = "tipo_invalido"
MOTIVO_ORIGEM_INVALIDA = "origem_invalida"
MOTIVO_DESTINO_INVALIDO = "destino_invalido"
MOTIVO_SEQUENCIA_INVALIDA = "sequencia_invalida"
MOTIVO_TTL_NEGATIVO = "ttl_negativo"
MOTIVO_TEMPERATURA_INVALIDA = "temperatura_invalida"


def montar_pacote(
    origem: str,
    destino: str,
    sequencia: int,
    ttl: int,
    temperatura_c: float,
) -> dict[str, Any]:
    """Monta o dicionário do pacote a partir dos cinco campos do enunciado."""
    return {
        "origem": origem,
        "destino": destino,
        "sequencia": sequencia,
        "ttl": ttl,
        "temperatura_c": temperatura_c,
    }


def copia_com_ttl(pacote: dict[str, Any], ttl: int) -> dict[str, Any]:
    """Devolve uma cópia independente do pacote com outro TTL.

    A cópia preserva origem, sequência e temperatura — é o que garante que as
    duas cópias de uma leitura continuem sendo a mesma leitura na rede.
    """
    saida = dict(pacote)
    saida["ttl"] = ttl
    return saida


def serializar(pacote: dict[str, Any]) -> bytes:
    """Converte o pacote em bytes UTF-8 prontos para o datagrama UDP."""
    return json.dumps(pacote, ensure_ascii=False, sort_keys=True).encode("utf-8")


def eh_inteiro(valor: Any) -> bool:
    """``True`` para inteiros de verdade (``bool`` é subclasse de ``int``)."""
    return isinstance(valor, int) and not isinstance(valor, bool)


def eh_numero(valor: Any) -> bool:
    """``True`` para ``int`` ou ``float`` de verdade, excluindo ``bool``."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def validar_pacote(bruto: bytes) -> tuple[dict[str, Any] | None, str | None]:
    """Valida formato, campos, tipos, destino e sinal do TTL.

    Devolve ``(pacote, None)`` quando o datagrama é válido e ``(None, motivo)``
    quando não é. A regra de TTL igual a zero não é erro de validação: quem
    decide descartar por limite de saltos é o retransmissor, para que o motivo
    do descarte fique separado do erro de formato.

    Verificações, na ordem em que o enunciado as apresenta:

    1. o datagrama decodifica como JSON de um objeto;
    2. os cinco campos obrigatórios existem;
    3. origem é ``S`` e destino é ``C``;
    4. sequência é inteiro positivo;
    5. TTL é inteiro não negativo;
    6. temperatura é numérica.
    """
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        return None, MOTIVO_JSON_INVALIDO

    try:
        dados = json.loads(texto)
    except json.JSONDecodeError:
        return None, MOTIVO_JSON_INVALIDO

    if not isinstance(dados, dict):
        return None, MOTIVO_NAO_OBJETO

    for campo in config.CAMPOS:
        if campo not in dados:
            return None, f"{MOTIVO_CAMPO_AUSENTE}:{campo}"

    if dados["origem"] != config.SENSOR:
        return None, MOTIVO_ORIGEM_INVALIDA
    if dados["destino"] != config.COLETOR:
        return None, MOTIVO_DESTINO_INVALIDO

    if not eh_inteiro(dados["sequencia"]) or dados["sequencia"] < 1:
        return None, MOTIVO_SEQUENCIA_INVALIDA

    if not eh_inteiro(dados["ttl"]):
        return None, f"{MOTIVO_TIPO_INVALIDO}:ttl"
    if dados["ttl"] < 0:
        return None, MOTIVO_TTL_NEGATIVO

    if not eh_numero(dados["temperatura_c"]):
        return None, f"{MOTIVO_TIPO_INVALIDO}:temperatura_c"

    return dados, None


def identificador(pacote: dict[str, Any]) -> tuple[str, int]:
    """Identificador da leitura dentro do teste: ``(origem, sequencia)``."""
    return pacote["origem"], pacote["sequencia"]


def decidir_repassagem(
    pacote: dict[str, Any],
    ja_encaminhado: bool,
) -> tuple[str, dict[str, Any] | None]:
    """Decide o que um retransmissor faz com um pacote válido.

    Devolve ``(acao, copia)``:

    - ``descarte_duplicata`` e ``None`` se o identificador já foi encaminhado;
    - ``descarte_ttl`` e ``None`` se o TTL recebido é zero (limite de saltos);
    - ``encaminhamento`` e a cópia com TTL reduzido em uma unidade.

    A ordem importa: a duplicata é reconhecida antes do TTL, de modo que uma
    repetição do mesmo pacote nunca gera um segundo encaminhamento.
    """
    if ja_encaminhado:
        return config.ACAO_DESCARTE_DUPLICATA, None
    if pacote["ttl"] == 0:
        return config.ACAO_DESCARTE_TTL, None
    return config.ACAO_ENCAMINHAMENTO, copia_com_ttl(pacote, pacote["ttl"] - 1)


class Identificadores:
    """Conjunto de identificadores já tratados por um nó.

    Usado em dois papéis, sempre com o par ``(origem, sequencia)``:

    - no retransmissor, guarda o que já foi encaminhado — o identificador só
      entra depois de o socket aceitar o envio, para que uma falha de envio não
      consuma a chance de encaminhar a leitura;
    - no coletor, guarda o que já foi entregue — a primeira cópia válida é
      salva e as demais são registradas como duplicata.
    """

    def __init__(self) -> None:
        self._vistos: set[tuple[str, int]] = set()

    def contem(self, ident: tuple[str, int]) -> bool:
        """``True`` se o identificador já foi tratado por este nó."""
        return ident in self._vistos

    def marcar(self, ident: tuple[str, int]) -> None:
        """Registra o identificador como tratado."""
        self._vistos.add(ident)

    def __len__(self) -> int:
        return len(self._vistos)

    def __contains__(self, ident: object) -> bool:
        return ident in self._vistos
