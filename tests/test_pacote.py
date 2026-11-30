"""test_pacote.py — montagem, validação, TTL e controle de duplicatas.

Cobre as funções puras de :mod:`prn_rede.pacote`: nada aqui abre socket, então os
testes rodam em qualquer máquina e explicam exatamente onde cada regra do
enunciado está implementada.
"""

from __future__ import annotations

import json
import unittest

from prn_rede import config, pacote


def bruto(**campos: object) -> bytes:
    """Serializa um pacote a partir de campos arbitrários (para casos inválidos)."""
    base = {"origem": "S", "destino": "C", "sequencia": 1, "ttl": 2, "temperatura_c": 27.4}
    base.update(campos)
    return json.dumps(base).encode("utf-8")


class TestMontagem(unittest.TestCase):
    """O dicionário do pacote tem exatamente os cinco campos do enunciado."""

    def test_campos_obrigatorios(self) -> None:
        dados = pacote.montar_pacote("S", "C", 42, 3, 27.4)
        self.assertEqual(set(dados), set(config.CAMPOS))
        self.assertEqual(dados["sequencia"], 42)
        self.assertEqual(dados["ttl"], 3)

    def test_serializacao_ida_e_volta(self) -> None:
        dados = pacote.montar_pacote("S", "C", 42, 3, 27.4)
        recuperado, motivo = pacote.validar_pacote(pacote.serializar(dados))
        self.assertIsNone(motivo)
        self.assertEqual(recuperado, dados)

    def test_copia_reduz_ttl_sem_alterar_original(self) -> None:
        original = pacote.montar_pacote("S", "C", 42, 3, 27.4)
        copia = pacote.copia_com_ttl(original, 2)
        self.assertEqual(copia["ttl"], 2)
        self.assertEqual(original["ttl"], 3)
        # A cópia preserva o identificador e a temperatura: é a mesma leitura.
        self.assertEqual(pacote.identificador(copia), pacote.identificador(original))
        self.assertEqual(copia["temperatura_c"], original["temperatura_c"])


class TestValidacao(unittest.TestCase):
    """Cada motivo de descarte por formato tem o seu caso."""

    def test_pacote_valido(self) -> None:
        dados, motivo = pacote.validar_pacote(bruto())
        self.assertIsNotNone(dados)
        self.assertIsNone(motivo)

    def test_ttl_zero_e_valido(self) -> None:
        # TTL zero não é erro de formato: é o coletor quem aceita, e o
        # retransmissor quem descarta por limite de saltos.
        dados, motivo = pacote.validar_pacote(bruto(ttl=0))
        self.assertIsNotNone(dados)
        self.assertIsNone(motivo)

    def test_json_invalido(self) -> None:
        dados, motivo = pacote.validar_pacote(b"{isso nao e json")
        self.assertIsNone(dados)
        self.assertEqual(motivo, pacote.MOTIVO_JSON_INVALIDO)

    def test_texto_que_nao_e_objeto(self) -> None:
        dados, motivo = pacote.validar_pacote(b'[1, 2, 3]')
        self.assertIsNone(dados)
        self.assertEqual(motivo, pacote.MOTIVO_NAO_OBJETO)

    def test_campo_ausente(self) -> None:
        dados, motivo = pacote.validar_pacote(bruto())
        self.assertIsNone(motivo)

        sem_temperatura = json.dumps(
            {"origem": "S", "destino": "C", "sequencia": 1, "ttl": 2}
        ).encode("utf-8")
        dados, motivo = pacote.validar_pacote(sem_temperatura)
        self.assertIsNone(dados)
        self.assertEqual(motivo, f"{pacote.MOTIVO_CAMPO_AUSENTE}:temperatura_c")

    def test_destino_precisa_ser_o_coletor(self) -> None:
        _, motivo = pacote.validar_pacote(bruto(destino="R2"))
        self.assertEqual(motivo, pacote.MOTIVO_DESTINO_INVALIDO)

    def test_origem_precisa_ser_o_sensor(self) -> None:
        _, motivo = pacote.validar_pacote(bruto(origem="R1"))
        self.assertEqual(motivo, pacote.MOTIVO_ORIGEM_INVALIDA)

    def test_ttl_negativo_e_descartado(self) -> None:
        _, motivo = pacote.validar_pacote(bruto(ttl=-1))
        self.assertEqual(motivo, pacote.MOTIVO_TTL_NEGATIVO)

    def test_ttl_fracionario_e_descartado(self) -> None:
        _, motivo = pacote.validar_pacote(bruto(ttl=1.5))
        self.assertEqual(motivo, f"{pacote.MOTIVO_TIPO_INVALIDO}:ttl")

    def test_ttl_booleano_e_descartado(self) -> None:
        # bool é subclasse de int em Python: seria aceito por engano sem checagem.
        _, motivo = pacote.validar_pacote(bruto(ttl=True))
        self.assertEqual(motivo, f"{pacote.MOTIVO_TIPO_INVALIDO}:ttl")

    def test_sequencia_precisa_ser_inteiro_positivo(self) -> None:
        _, motivo = pacote.validar_pacote(bruto(sequencia=0))
        self.assertEqual(motivo, pacote.MOTIVO_SEQUENCIA_INVALIDA)
        _, motivo = pacote.validar_pacote(bruto(sequencia="7"))
        self.assertEqual(motivo, pacote.MOTIVO_SEQUENCIA_INVALIDA)

    def test_temperatura_precisa_ser_numerica(self) -> None:
        _, motivo = pacote.validar_pacote(bruto(temperatura_c="27,4"))
        self.assertEqual(motivo, f"{pacote.MOTIVO_TIPO_INVALIDO}:temperatura_c")


class TestRepassagem(unittest.TestCase):
    """A regra de encaminhamento do retransmissor."""

    def test_ttl_positivo_encaminha_com_menos_um(self) -> None:
        dados = pacote.montar_pacote("S", "C", 1, 2, 27.4)
        acao, copia = pacote.decidir_repassagem(dados, ja_encaminhado=False)
        self.assertEqual(acao, config.ACAO_ENCAMINHAMENTO)
        self.assertIsNotNone(copia)
        self.assertEqual(copia["ttl"], 1)

    def test_ttl_zero_descarta_por_limite_de_saltos(self) -> None:
        dados = pacote.montar_pacote("S", "C", 1, 0, 27.4)
        acao, copia = pacote.decidir_repassagem(dados, ja_encaminhado=False)
        self.assertEqual(acao, config.ACAO_DESCARTE_TTL)
        self.assertIsNone(copia)

    def test_duplicata_tem_prioridade_sobre_o_ttl(self) -> None:
        dados = pacote.montar_pacote("S", "C", 1, 0, 27.4)
        acao, copia = pacote.decidir_repassagem(dados, ja_encaminhado=True)
        self.assertEqual(acao, config.ACAO_DESCARTE_DUPLICATA)
        self.assertIsNone(copia)


class TestIdentificadores(unittest.TestCase):
    """O conjunto de identificadores usados no controle de duplicatas."""

    def test_marca_e_consulta(self) -> None:
        vistos = pacote.Identificadores()
        chave = ("S", 42)
        self.assertFalse(vistos.contem(chave))
        vistos.marcar(chave)
        self.assertTrue(vistos.contem(chave))
        self.assertIn(chave, vistos)
        self.assertEqual(len(vistos), 1)

    def test_sequencias_diferentes_sao_leituras_diferentes(self) -> None:
        vistos = pacote.Identificadores()
        vistos.marcar(("S", 1))
        self.assertFalse(vistos.contem(("S", 2)))


if __name__ == "__main__":
    unittest.main()
