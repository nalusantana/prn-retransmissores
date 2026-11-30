"""tests — suíte automatizada do projeto PRN.

Módulos:

    test_pacote.py      montagem, validação, TTL e controle de duplicatas
    test_topologia.py   saltos, dois caminhos e conectividade permitida (sem socket)
    test_integracao.py  processos reais em loopback (cenários T1 e T6)

Rode com ``python scripts/verificar.py``, que já aponta ``PYTHONPATH`` para
``src/``.
"""
