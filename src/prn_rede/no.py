"""no.py — o programa único dos seis papéis da topologia.

O mesmo código interpreta o sensor ``S``, os retransmissores ``R1`` a ``R4`` e o
coletor ``C``; o papel vem da linha de comando (``--no``). O que muda entre eles
é apenas o comportamento descrito na seção 5 do enunciado:

S (sensor)
    Gera uma leitura fictícia a cada dois segundos, incrementa a sequência e
    monta o pacote com TTL inicial 3. Envia uma cópia independente a R1 e outra
    a R3, ambas com TTL 2. Registra a leitura gerada e os dois envios.

R1..R4 (retransmissores)
    Verificam o remetente permitido, o formato, o destino e os tipos; descartam
    TTL negativo, identificador já encaminhado e TTL zero; caso contrário criam
    a cópia de saída com TTL reduzido em uma unidade e a enviam ao próximo nó.
    O identificador só é marcado como encaminhado depois de o socket aceitar o
    envio.

C (coletor)
    Valida formato, campos, TTL não negativo, destino C e remetente R2 ou R4.
    Salva a primeira cópia válida de cada identificador no CSV e registra as
    demais como duplicata. Aceita TTL igual a zero, que é o normal aqui.

Uso:
    python -m prn_rede --no R1 --execucao T2_20261119-143012 --pasta data/raw/T2/T2_20261119-143012
"""

from __future__ import annotations

import random
import signal
import socket
import time
from pathlib import Path
from typing import Any

from . import config, pacote
from .registro import Registro

# Tamanho máximo de um datagrama UDP (o pacote JSON é muito menor que isso).
BUFFER = 65535

# Fatia de espera usada para reagir a sinais e ao fim do intervalo de leitura.
FATIA = 0.1


class No:
    """Um processo da rede: sensor, retransmissor ou coletor."""

    def __init__(
        self,
        nome: str,
        execucao: str,
        pasta: Path | str,
        *,
        leituras: int = 10,
        intervalo: float = config.INTERVALO_LEITURA,
        ttl_inicial: int = config.TTL_INICIAL,
        pausa_apos: int = 0,
        pausa_segundos: float = 0.0,
        semente: int = config.SEMENTE_PADRAO,
        copias: int = 1,
        modo: str = "periodico",
        duracao: float = 600.0,
        imprimir: bool = True,
    ) -> None:
        if nome not in config.PORTAS:
            raise ValueError(f"nó desconhecido: {nome!r}")
        if modo not in ("periodico", "repetido"):
            raise ValueError(f"modo desconhecido: {modo!r}")
        if ttl_inicial < 1:
            raise ValueError("o TTL inicial precisa ser positivo")

        self.nome = nome
        self.porta = config.porta(nome)
        self.execucao = execucao
        self.leituras = leituras
        self.intervalo = intervalo
        self.ttl_inicial = ttl_inicial
        self.pausa_apos = pausa_apos
        self.pausa_segundos = pausa_segundos
        self.semente = semente
        self.copias = copias
        self.modo = modo
        self.duracao = duracao

        self.registro = Registro(nome, execucao, pasta, imprimir=imprimir)
        self.identificadores = pacote.Identificadores()
        self.socket = self._abrir_socket()

        self._encerrando = False
        self._interrompido = False

    # -- infraestrutura -----------------------------------------------------
    def _abrir_socket(self) -> socket.socket:
        """Abre o socket UDP do nó na porta fixa, usado para envio e recepção."""
        soquete = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        soquete.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        soquete.bind((config.ENDERECO, self.porta))
        # O timeout curto permite verificar periodicamente se o nó deve encerrar.
        soquete.settimeout(FATIA)
        return soquete

    def _instalar_sinais(self) -> None:
        """Encerra o laço de forma ordenada ao receber sinal de término."""

        def tratar(_sinal: int, _quadro: Any) -> None:
            self._encerrando = True
            self._interrompido = True

        sinais = [signal.SIGINT, getattr(signal, "SIGTERM", None)]
        sinais.append(getattr(signal, "SIGBREAK", None))  # Windows
        for sinal in sinais:
            if sinal is None:
                continue
            try:
                signal.signal(sinal, tratar)
            except (ValueError, OSError):  # sinal indisponível nesta plataforma
                continue

    def _dormir(self, segundos: float) -> bool:
        """Espera em fatias curtas; devolve ``False`` se o nó foi interrompido."""
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            if self._interrompido:
                return False
            time.sleep(min(FATIA, max(0.0, fim - time.monotonic())))
        return not self._interrompido

    # -- envio --------------------------------------------------------------
    def enviar(self, dados: dict[str, Any], destino: str) -> bool:
        """Envia um pacote ao próximo nó registrando tentativa, aceite e erro.

        Um envio aceito pelo socket não comprova a chegada ao próximo nó: a
        chegada só aparece no log do receptor.
        """
        base = {
            "origem": dados["origem"],
            "sequencia": dados["sequencia"],
            "ttl": dados["ttl"],
            "remetente": self.nome,
            "proximo": destino,
        }
        self.registro.evento(config.ACAO_ENVIO_TENTATIVA, **base)
        try:
            enviados = self.socket.sendto(
                pacote.serializar(dados), (config.ENDERECO, config.porta(destino))
            )
        except OSError as erro:
            self.registro.evento(config.ACAO_ENVIO_ERRO, erro=str(erro), **base)
            return False
        self.registro.evento(config.ACAO_ENVIO_ACEITO, bytes=enviados, **base)
        return True

    # -- laço principal -----------------------------------------------------
    def executar(self) -> int:
        """Executa o papel do nó e devolve o código de saída do processo."""
        self._instalar_sinais()
        self.registro.evento(
            config.ACAO_PRONTO,
            motivo="socket_aberto",
            porta=self.porta,
            vizinhos=list(config.VIZINHOS[self.nome]),
            remetentes=list(config.REMETENTES[self.nome]),
        )
        try:
            if self.nome == config.SENSOR:
                self._gerar()
            else:
                self._receber()
        finally:
            self._finalizar()
        return 0

    def _finalizar(self) -> None:
        if self._interrompido:
            self.registro.evento(config.ACAO_INTERRUPCAO, motivo="sinal_de_termino")
        self.registro.evento(
            config.ACAO_ENCERRAMENTO,
            motivo="interrompido" if self._interrompido else "fim_da_execucao",
        )
        self.fechar()

    def fechar(self) -> None:
        """Fecha o socket e os arquivos de registro."""
        try:
            self.socket.close()
        finally:
            self.registro.fechar()

    # -- papel: sensor ------------------------------------------------------
    def _destinos_da_leitura(self) -> tuple[str, ...]:
        """Destinos das cópias de uma leitura.

        No cenário periódico cada leitura sai uma vez por caminho. No modo
        ``repetido`` (T7) as duas cópias vão para o primeiro vizinho, R1, para
        exercitar o descarte por duplicata no retransmissor.
        """
        if self.modo == "repetido":
            return (config.VIZINHOS[config.SENSOR][0],)
        return config.VIZINHOS[config.SENSOR]

    def _gerar(self) -> None:
        """Gera as leituras fictícias e envia uma cópia por caminho."""
        if self.nome != config.SENSOR:
            raise RuntimeError("apenas o sensor gera leituras")

        aleatorio = random.Random(self.semente)
        repetidas = self.copias if self.modo == "repetido" else 1

        for sequencia in range(1, self.leituras + 1):
            if self._encerrando:
                break

            temperatura = round(
                aleatorio.uniform(config.TEMPERATURA_MINIMA, config.TEMPERATURA_MAXIMA), 1
            )
            original = pacote.montar_pacote(
                config.SENSOR, config.COLETOR, sequencia, self.ttl_inicial, temperatura
            )
            self.registro.evento(
                config.ACAO_LEITURA_GERADA,
                origem=config.SENSOR,
                destino=config.COLETOR,
                sequencia=sequencia,
                ttl=self.ttl_inicial,
                temperatura_c=temperatura,
            )

            # A cópia que sai do sensor já perde um salto (TTL 3 -> 2).
            copia = pacote.copia_com_ttl(original, self.ttl_inicial - 1)
            for destino in self._destinos_da_leitura():
                for _ in range(repetidas):
                    if self._encerrando:
                        break
                    self.enviar(copia, destino)

            if (
                self.pausa_apos
                and sequencia == self.pausa_apos
                and sequencia < self.leituras
            ):
                self._pausar(sequencia)

            if sequencia < self.leituras and not self._dormir(self.intervalo):
                break

    def _pausar(self, sequencia: int) -> None:
        """Interrompe a geração para que o orquestrador derrube nós do teste.

        A pausa é registrada no log; é durante ela que os retransmissores são
        desligados nos testes T3, T4 e T5.
        """
        self.registro.evento(
            config.ACAO_PAUSA_INICIO, sequencia=sequencia, motivo="pausa_do_teste"
        )
        self._dormir(self.pausa_segundos)
        self.registro.evento(
            config.ACAO_PAUSA_FIM, sequencia=sequencia, motivo="pausa_do_teste"
        )

    # -- papel: retransmissor e coletor -------------------------------------
    def _receber(self) -> None:
        """Recebe datagramas até o fim da duração configurada ou um sinal."""
        fim = time.monotonic() + self.duracao

        while not self._encerrando and time.monotonic() < fim:
            try:
                bruto, endereco = self.socket.recvfrom(BUFFER)
            except socket.timeout:
                continue
            except ConnectionResetError:
                # Windows: o ICMP "porta inalcançável" de um nó desligado chega
                # como erro de socket. Não é falha do nó que está ouvindo.
                self.registro.evento(
                    config.ACAO_ERRO_SOCKET, motivo="destino_inalcancavel"
                )
                continue
            except OSError as erro:
                if self._encerrando:
                    break
                self.registro.evento(
                    config.ACAO_ERRO_SOCKET, motivo="erro_de_recepcao", erro=str(erro)
                )
                continue

            self._tratar(bruto, endereco)

    def _tratar(self, bruto: bytes, endereco: tuple[str, int]) -> None:
        """Identifica o remetente, valida o pacote e aplica a regra do papel.

        O remetente de cada salto é identificado pelo endereço **e** pela porta
        de origem do datagrama, como pede o enunciado: uma porta conhecida vinda
        de outro endereço não é aceita como se fosse um nó da topologia.
        """
        endereco_origem, porta_origem = endereco
        remetente = config.NOS_POR_PORTA.get(porta_origem)
        if remetente is not None and endereco_origem != config.ENDERECO:
            remetente = None
        rotulo = remetente or f"desconhecido:{porta_origem}"

        dados, motivo = pacote.validar_pacote(bruto)
        self.registro.evento(
            config.ACAO_RECEPCAO,
            remetente=rotulo,
            origem=dados["origem"] if dados else None,
            sequencia=dados["sequencia"] if dados else None,
            ttl=dados["ttl"] if dados else None,
            temperatura_c=dados["temperatura_c"] if dados else None,
            motivo=motivo,
        )

        if self.nome == config.COLETOR:
            self._tratar_coletor(dados, motivo, remetente)
        else:
            self._tratar_retransmissor(dados, motivo, remetente)

    def _tratar_retransmissor(
        self,
        dados: dict[str, Any] | None,
        motivo: str | None,
        remetente: str | None,
    ) -> None:
        """Remetente permitido primeiro, depois formato — como no enunciado."""
        if remetente not in config.REMETENTES[self.nome]:
            self.registro.evento(
                config.ACAO_DESCARTE_REMETENTE,
                remetente=remetente,
                sequencia=dados["sequencia"] if dados else None,
                ttl=dados["ttl"] if dados else None,
                motivo="remetente_fora_da_tabela",
            )
            return

        if dados is None:
            self.registro.evento(
                config.ACAO_DESCARTE_FORMATO,
                remetente=remetente,
                motivo=motivo,
            )
            return

        ident = pacote.identificador(dados)
        acao, copia = pacote.decidir_repassagem(
            dados, self.identificadores.contem(ident)
        )

        if copia is None:
            motivo_descarte = (
                "identificador_ja_encaminhado"
                if acao == config.ACAO_DESCARTE_DUPLICATA
                else "limite_de_saltos"
            )
            self.registro.evento(
                acao,
                remetente=remetente,
                origem=dados["origem"],
                sequencia=dados["sequencia"],
                ttl=dados["ttl"],
                temperatura_c=dados["temperatura_c"],
                motivo=motivo_descarte,
            )
            return

        proximo = config.proximo(self.nome)
        self.registro.evento(
            config.ACAO_ENCAMINHAMENTO,
            remetente=remetente,
            origem=dados["origem"],
            sequencia=dados["sequencia"],
            ttl=copia["ttl"],
            proximo=proximo,
            temperatura_c=dados["temperatura_c"],
            motivo="ttl_reduzido",
        )
        # O identificador só é marcado depois de o socket aceitar o envio.
        if self.enviar(copia, proximo):
            self.identificadores.marcar(ident)

    def _tratar_coletor(
        self,
        dados: dict[str, Any] | None,
        motivo: str | None,
        remetente: str | None,
    ) -> None:
        """Formato e destino primeiro, remetente depois — como no enunciado."""
        if dados is None:
            self.registro.evento(
                config.ACAO_DESCARTE_FORMATO,
                remetente=remetente,
                motivo=motivo,
            )
            return

        if remetente not in config.REMETENTES[self.nome]:
            self.registro.evento(
                config.ACAO_DESCARTE_REMETENTE,
                remetente=remetente,
                origem=dados["origem"],
                sequencia=dados["sequencia"],
                ttl=dados["ttl"],
                motivo="remetente_fora_da_tabela",
            )
            return

        ident = pacote.identificador(dados)
        if self.identificadores.contem(ident):
            self.registro.evento(
                config.ACAO_DUPLICATA,
                remetente=remetente,
                origem=dados["origem"],
                sequencia=dados["sequencia"],
                ttl=dados["ttl"],
                temperatura_c=dados["temperatura_c"],
                motivo="identificador_ja_entregue",
            )
            return

        self.identificadores.marcar(ident)
        linha = self.registro.evento(
            config.ACAO_ENTREGA,
            remetente=remetente,
            origem=dados["origem"],
            sequencia=dados["sequencia"],
            ttl=dados["ttl"],
            temperatura_c=dados["temperatura_c"],
            motivo="primeira_copia_valida",
        )
        self.registro.entregar(linha, ultimo_retransmissor=remetente or "desconhecido")
