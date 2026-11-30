"""prn_rede — rede por pacotes com retransmissão (Packet Radio Network).

Um único programa interpreta os seis papéis da topologia do trabalho: o sensor
``S``, os retransmissores ``R1`` a ``R4`` e o coletor ``C``. A escolha do papel
vem da linha de comando (``python -m prn_rede --no R1``); a conectividade
permitida, as portas e os parâmetros do protocolo estão em
:mod:`prn_rede.config`.

O pacote se chama ``prn_rede`` e não ``prn`` por um motivo prático: ``PRN`` é
nome de dispositivo reservado no Windows (a impressora legada), e ferramentas do
sistema — inclusive o Git — não conseguem abrir arquivos guardados em uma pasta
com esse nome exato. O prefixo mantém a identidade da rede e evita o conflito nas
três plataformas.

Módulos:

    config.py      topologia, portas, TTL e nomes das ações de log
    pacote.py      montagem e validação do pacote JSON, controle de duplicatas
    registro.py    registros JSONL por nó e CSV de entregas do coletor
    no.py          laço de cada papel (gerar, receber, encaminhar, entregar)
    percurso.py    reconstrução do percurso de uma leitura a partir dos logs
    __main__.py    interface de linha de comando
"""

__version__ = "1.0.0"
