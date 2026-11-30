"""registro.py — registros de execução em JSONL por nó e entregas em CSV.

Cada evento vira uma linha JSON com os campos exigidos na seção 9 do enunciado:
identificador da execução, horário, nó, origem, sequência, remetente do salto,
próximo nó (quando aplicável), TTL e ação. Os campos que não se aplicam a um
evento aparecem como ``null``, o que mantém a consolidação simples.

Arquivos gerados dentro da pasta da execução::

    logs/S.jsonl        um por nó, em ordem cronológica, com flush a cada linha
    entregas.csv        apenas o coletor: uma linha por leitura única entregue

O CSV guarda a primeira cópia válida de cada identificador, com horário e último
retransmissor; as demais cópias ficam registradas no log como ``duplicata``.

Uso:
    from prn_rede import registro, config
    reg = registro.Registro("R1", execucao, pasta)
    reg.evento(config.ACAO_RECEPCAO, sequencia=1, ttl=2, remetente="S")
    reg.fechar()
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from . import config

# Campos fixos de toda linha de log, na ordem em que aparecem no arquivo.
CAMPOS_LOG = (
    "execucao",
    "horario",
    "no",
    "acao",
    "origem",
    "sequencia",
    "remetente",
    "proximo",
    "ttl",
    "temperatura_c",
    "motivo",
    "destino",
    "erro",
)

# Colunas do CSV do coletor.
COLUNAS_CSV = (
    "execucao",
    "origem",
    "sequencia",
    "temperatura_c",
    "ttl",
    "ultimo_retransmissor",
    "horario",
)


def agora() -> datetime:
    """Horário local com fuso, usado em todos os registros."""
    return datetime.now().astimezone()


def agora_iso() -> str:
    """Horário local em ISO 8601 com microssegundos (ordenável como texto).

    A resolução de microssegundos é necessária porque os seis processos rodam em
    loopback e um salto completo leva menos de um milissegundo: com precisão de
    milissegundos, eventos de nós diferentes empatavam e a reconstrução do
    percurso perdia a ordem causal.
    """
    return agora().isoformat(timespec="microseconds")


class Registro:
    """Escreve o log JSONL de um nó e, no coletor, o CSV de entregas.

    ``pasta`` é a pasta da execução (a mesma para os seis nós), de modo que os
    logs de um teste ficam juntos em ``pasta/logs/``.
    """

    def __init__(
        self,
        no: str,
        execucao: str,
        pasta: Path | str,
        imprimir: bool = True,
    ) -> None:
        self.no = no
        self.execucao = execucao
        self.imprimir = imprimir

        pasta = Path(pasta)
        pasta_logs = pasta / "logs"
        pasta_logs.mkdir(parents=True, exist_ok=True)

        self.caminho_log = pasta_logs / f"{no}.jsonl"
        self._log = open(self.caminho_log, "a", encoding="utf-8")

        self.caminho_csv: Path | None = None
        self._csv = None
        if no == config.COLETOR:
            self.caminho_csv = pasta / "entregas.csv"
            novo = not self.caminho_csv.exists()
            self._csv = open(self.caminho_csv, "a", encoding="utf-8", newline="")
            if novo:
                escritor = csv.writer(self._csv)
                escritor.writerow(COLUNAS_CSV)
                self._csv.flush()

    # -- escrita ------------------------------------------------------------
    def evento(self, acao: str, **campos: Any) -> dict[str, Any]:
        """Registra um evento do nó e devolve a linha gravada."""
        linha: dict[str, Any] = {campo: None for campo in CAMPOS_LOG}
        linha["execucao"] = self.execucao
        linha["horario"] = agora_iso()
        linha["no"] = self.no
        linha["acao"] = acao
        for campo, valor in campos.items():
            linha[campo] = valor

        self._log.write(json.dumps(linha, ensure_ascii=False) + "\n")
        self._log.flush()

        if self.imprimir:
            print(self._formatar(linha), flush=True)
        return linha

    def entregar(self, linha: dict[str, Any], ultimo_retransmissor: str) -> None:
        """Grava no CSV a primeira cópia válida de uma leitura."""
        if self._csv is None:
            raise RuntimeError("só o coletor grava entregas em CSV")
        escritor = csv.writer(self._csv)
        escritor.writerow(
            [
                self.execucao,
                linha["origem"],
                linha["sequencia"],
                linha["temperatura_c"],
                linha["ttl"],
                ultimo_retransmissor,
                linha["horario"],
            ]
        )
        self._csv.flush()

    def fechar(self) -> None:
        """Fecha os arquivos abertos (idempotente)."""
        if not self._log.closed:
            self._log.close()
        if self._csv is not None and not self._csv.closed:
            self._csv.close()

    def __enter__(self) -> "Registro":
        return self

    def __exit__(self, *_excecao: object) -> None:
        self.fechar()

    # -- console ------------------------------------------------------------
    def _formatar(self, linha: dict[str, Any]) -> str:
        """Linha compacta para o terminal da demonstração (só ASCII)."""
        partes = [f"[{linha['horario'][11:23]}]", f"{linha['no']:<2}", f"{linha['acao']:<20}"]
        if linha["sequencia"] is not None:
            partes.append(f"seq={linha['sequencia']}")
        if linha["remetente"] is not None:
            partes.append(f"rem={linha['remetente']}")
        if linha["proximo"] is not None:
            partes.append(f"->{linha['proximo']}")
        if linha["ttl"] is not None:
            partes.append(f"ttl={linha['ttl']}")
        if linha["temperatura_c"] is not None:
            partes.append(f"temp={linha['temperatura_c']}")
        if linha["motivo"] is not None:
            partes.append(f"motivo={linha['motivo']}")
        if linha["erro"] is not None:
            partes.append(f"erro={linha['erro']}")
        return " ".join(partes)
