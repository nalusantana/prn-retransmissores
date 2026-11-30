"""test_topologia.py — as regras da rede, sem socket.

Simula os saltos chamando a mesma função que o processo usa
(:func:`prn_rede.pacote.decidir_repassagem`), com um conjunto de identificadores por
nó. Serve para provar a lógica de TTL, o controle de duplicatas e a
conectividade permitida da topologia sem depender de rede.
"""

from __future__ import annotations

import unittest

from prn_rede import config, pacote


class Mensagens:
    """Coleta as ações decididas em cada nó, no formato do log."""

    def __init__(self) -> None:
        self.eventos: list[tuple[str, str]] = []

    def registrar(self, no: str, acao: str) -> None:
        self.eventos.append((no, acao))

    def acoes(self, no: str) -> list[str]:
        return [acao for origem, acao in self.eventos if origem == no]

    def contar(self, no: str, acao: str) -> int:
        return self.acoes(no).count(acao)


def simular(caminho: tuple[str, ...], ttl_no_sensor: int, leituras: int = 1, copias_por_destino: int = 1) -> tuple[Mensagens, dict[str, pacote.Identificadores], list[dict]]:
    """Percorre os saltos de um caminho aplicando as regras de cada nó.

    Devolve as ações registradas, o conjunto de identificadores de cada nó e as
    leituras que chegaram ao coletor (após a deduplicação).
    """
    registro = Mensagens()
    vistos = {no: pacote.Identificadores() for no in config.NOS}
    entregues: list[dict] = []

    for sequencia in range(1, leituras + 1):
        original = pacote.montar_pacote(config.SENSOR, config.COLETOR, sequencia, ttl_no_sensor, 27.4)
        registro.registrar(config.SENSOR, config.ACAO_LEITURA_GERADA)

        for _ in range(copias_por_destino):
            dados = pacote.copia_com_ttl(original, ttl_no_sensor - 1)
            registro.registrar(config.SENSOR, config.ACAO_ENVIO_ACEITO)

            # Cada nó do caminho aplica a regra do retransmissor, exceto o
            # coletor, que apenas deduplica.
            for no in caminho[1:-1]:
                ident = pacote.identificador(dados)
                acao, copia = pacote.decidir_repassagem(dados, vistos[no].contem(ident))
                registro.registrar(no, acao)
                if copia is None:
                    break
                vistos[no].marcar(ident)
                dados = copia
            else:
                coletor = caminho[-1]
                ident = pacote.identificador(dados)
                if vistos[coletor].contem(ident):
                    registro.registrar(coletor, config.ACAO_DUPLICATA)
                else:
                    vistos[coletor].marcar(ident)
                    registro.registrar(coletor, config.ACAO_ENTREGA)
                    entregues.append(dados)

    return registro, vistos, entregues


class TestSaltos(unittest.TestCase):
    """Um caminho completo tem três saltos e chega com TTL zero."""

    def test_tres_saltos_ate_o_coletor(self) -> None:
        registro, _, entregues = simular(("S", "R1", "R2", "C"), ttl_no_sensor=3)
        self.assertEqual(
            registro.acoes("R1"), [config.ACAO_ENCAMINHAMENTO]
        )
        self.assertEqual(
            registro.acoes("R2"), [config.ACAO_ENCAMINHAMENTO]
        )
        self.assertEqual(registro.acoes("C"), [config.ACAO_ENTREGA])
        self.assertEqual(len(entregues), 1)
        # O coletor aceita TTL zero: o último salto chega sem saldo.
        self.assertEqual(entregues[0]["ttl"], 0)

    def test_ttl_insuficiente_para_no_retransmissor(self) -> None:
        # Cenário T6: TTL inicial 2 faz a cópia morrer em R2.
        registro, _, entregues = simular(("S", "R1", "R2", "C"), ttl_no_sensor=2)
        self.assertEqual(registro.contar("R1", config.ACAO_ENCAMINHAMENTO), 1)
        self.assertEqual(registro.contar("R2", config.ACAO_DESCARTE_TTL), 1)
        self.assertEqual(registro.contar("C", config.ACAO_ENTREGA), 0)
        self.assertEqual(entregues, [])


class TestDoisCaminhos(unittest.TestCase):
    """Cada caminho usa nós distintos; o coletor reconhece a segunda cópia."""

    def test_caminhos_independentes_geram_uma_entrega_e_uma_duplicata(self) -> None:
        # As duas cópias são a mesma leitura, mas chegam por nós distintos: cada
        # retransmissor encaminha uma vez e o coletor reconhece a segunda cópia.
        vistos = {no: pacote.Identificadores() for no in config.NOS}
        eventos: list[tuple[str, str]] = []
        entregues: list[dict] = []

        for caminho in (("S", "R1", "R2", "C"), ("S", "R3", "R4", "C")):
            dados = pacote.montar_pacote("S", "C", 1, 3, 27.4)
            dados = pacote.copia_com_ttl(dados, 2)
            for no in caminho[1:-1]:
                ident = pacote.identificador(dados)
                acao, copia = pacote.decidir_repassagem(dados, vistos[no].contem(ident))
                eventos.append((no, acao))
                self.assertIsNotNone(copia)
                vistos[no].marcar(ident)
                dados = copia
            ident = pacote.identificador(dados)
            if vistos[config.COLETOR].contem(ident):
                eventos.append((config.COLETOR, config.ACAO_DUPLICATA))
            else:
                vistos[config.COLETOR].marcar(ident)
                eventos.append((config.COLETOR, config.ACAO_ENTREGA))
                entregues.append(dados)

        self.assertEqual(len(entregues), 1)
        self.assertEqual([acao for no, acao in eventos if no == config.COLETOR],
                         [config.ACAO_ENTREGA, config.ACAO_DUPLICATA])
        # Os quatro retransmissores encaminham uma cópia cada.
        for no in config.RETRANSMISSORES:
            self.assertEqual([acao for origem, acao in eventos if origem == no],
                             [config.ACAO_ENCAMINHAMENTO])

    def test_pacote_repetido_no_mesmo_caminho_e_descartado(self) -> None:
        # Cenário T7: duas cópias idênticas para R1.
        registro, _, entregues = simular(
            ("S", "R1", "R2", "C"), ttl_no_sensor=3, copias_por_destino=2
        )
        self.assertEqual(registro.contar("R1", config.ACAO_ENCAMINHAMENTO), 1)
        self.assertEqual(registro.contar("R1", config.ACAO_DESCARTE_DUPLICATA), 1)
        self.assertEqual(len(entregues), 1)


class TestConectividade(unittest.TestCase):
    """A tabela de vizinhos e a lista de remetentes aceitos são consistentes."""

    def test_remetentes_sao_o_inverso_dos_vizinhos(self) -> None:
        for destino, origens in config.REMETENTES.items():
            esperado = tuple(
                origem for origem, vizinhos in config.VIZINHOS.items() if destino in vizinhos
            )
            self.assertEqual(origens, esperado)

    def test_quem_recebe_de_quem(self) -> None:
        self.assertEqual(config.REMETENTES["R1"], ("S",))
        self.assertEqual(config.REMETENTES["R2"], ("R1",))
        self.assertEqual(config.REMETENTES["R3"], ("S",))
        self.assertEqual(config.REMETENTES["R4"], ("R3",))
        self.assertEqual(set(config.REMETENTES["C"]), {"R2", "R4"})
        self.assertEqual(config.REMETENTES["S"], ())

    def test_portas_unicas_e_por_no(self) -> None:
        self.assertEqual(len(set(config.PORTAS.values())), len(config.NOS))
        for no in config.NOS:
            self.assertEqual(config.NOS_POR_PORTA[config.PORTAS[no]], no)

    def test_dois_caminhos_de_tres_saltos(self) -> None:
        for caminho in config.CAMINHOS:
            self.assertEqual(len(caminho), 4)  # S + dois retransmissores + C
            self.assertEqual(caminho[0], config.SENSOR)
            self.assertEqual(caminho[-1], config.COLETOR)
            for atual, seguinte in zip(caminho, caminho[1:]):
                self.assertIn(seguinte, config.VIZINHOS[atual])


if __name__ == "__main__":
    unittest.main()
