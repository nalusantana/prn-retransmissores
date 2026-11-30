# PRN com retransmissão — dois caminhos, TTL e controle de duplicatas

Rede por pacotes em Python sobre sockets UDP: um sensor `S` distante do coletor
`C` entrega suas leituras por quatro retransmissores organizados em dois caminhos
de três saltos, com os dois caminhos ativos, controle de duplicatas e limite de
saltos por TTL.

Engenharia de Software — Redes Móveis, IFG Câmpus Inhumas, 2026/2.
Integrantes: Ana Luiza Maconi e Bruna Borges da Silva.

## Requisitos

- Python 3.11 ou superior (desenvolvido e testado em 3.11.9).
- Nenhuma dependência externa: apenas a biblioteca padrão (`socket`, `json`,
  `csv`, `unittest`, `argparse`, `platform`, `random`). Veja `requirements.txt`.
- Portas 9101 a 9106 livres em `127.0.0.1` (os testes automatizados usam
  19101 a 19106 e não conflitam).

## Instalação

```bash
git clone https://github.com/nalusantana/prn-retransmissores.git
cd prn-retransmissores
python --version
```

Não é preciso `pip install`.

## Topologia e portas

```
        caminho superior
        S ─────► R1 ─────► R2 ─────┐
        │                          ▼
        │                          C
        │                          ▲
        └─────► R3 ─────► R4 ─────┘
        caminho inferior
```

| Nó | Porta | Recebe de | Envia para |
|---|---|---|---|
| `S` | 9101 | — | `R1`, `R3` |
| `R1` | 9102 | `S` | `R2` |
| `R2` | 9103 | `R1` | `C` |
| `R3` | 9104 | `S` | `R4` |
| `R4` | 9105 | `R3` | `C` |
| `C` | 9106 | `R2`, `R4` | — |

A porta é a mesma para envio e recepção; o remetente de cada salto é
identificado pelo endereço e pela porta de origem do datagrama. A configuração
fica em [`src/prn_rede/config.py`](src/prn_rede/config.py) — a lista de
remetentes aceitos é derivada da vizinhança. `PRN_PORTA_BASE` desloca a faixa.

## Pacote

```json
{"origem": "S", "destino": "C", "sequencia": 42, "ttl": 3, "temperatura_c": 27.4}
```

| Campo | Tipo | Regra |
|---|---|---|
| `origem` | texto | sempre `S` |
| `destino` | texto | sempre `C` |
| `sequencia` | inteiro | ≥ 1, cresce a cada leitura |
| `ttl` | inteiro | ≥ 0; 3 no sensor e 2 na cópia enviada |
| `temperatura_c` | número | leitura fictícia em graus Celsius |

O par `(origem, sequencia)` identifica a leitura: as duas cópias preservam esse
par e a temperatura, o que permite ao coletor reconhecer a duplicata.

## Comandos

### 1. Um cenário de teste

Sobe os processos do cenário, espera cada nó registrar `pronto`, aplica a falha
prevista durante a pausa do sensor, aguarda o dreno e encerra o que restou.

```bash
python scripts/executar_teste.py T2
python scripts/executar_teste.py --listar
```

Cada execução vira `data/raw/T2/T2_AAAAmmdd-HHMMSS/` com `logs/`, `console/`,
`entregas.csv` e `execucao.json`.

### 2. Bateria completa (T1 a T7)

```bash
python scripts/executar_todos.py
```

Cerca de 5 minutos com o intervalo padrão de 2 s. Ao final o próprio lote roda a
consolidação. Para uma demonstração rápida, `--intervalo 0.5`.

### 3. Consolidar os resultados

```bash
python scripts/consolidar.py
python scripts/percurso.py --teste T2 --sequencia 5
```

Gera em `data/processed/` o resumo por teste, os envios por nó, os descartes por
motivo, as leituras consolidadas e a tabela de resultados com o percurso de uma
leitura.

### 4. Pacotes inválidos (descarte por formato e por remetente)

```bash
python scripts/injetor.py
```

Injeta os casos inválidos, confere o descarte no log de cada nó e termina com um
controle positivo. Rode com a bateria parada — as portas são as mesmas.

### 5. Demonstração manual, um terminal por nó

```bash
export PYTHONPATH=src          # Windows (PowerShell): $env:PYTHONPATH = "src"
python -m prn_rede --no C  --execucao demo --pasta data/raw/demo
python -m prn_rede --no R2 --execucao demo --pasta data/raw/demo
python -m prn_rede --no R1 --execucao demo --pasta data/raw/demo
python -m prn_rede --no R3 --execucao demo --pasta data/raw/demo
python -m prn_rede --no R4 --execucao demo --pasta data/raw/demo
python -m prn_rede --no S  --execucao demo --pasta data/raw/demo --leituras 5
```

Cada processo imprime um evento por linha no terminal e grava o mesmo evento em
`data/raw/demo/logs/<no>.jsonl`. Encerre os receptores com `Ctrl+C`.

### 6. Testes automatizados

```bash
python scripts/verificar.py
```

35 testes: validação do pacote, regra de repassagem, consistência da topologia e
dois cenários de integração com processos reais em loopback.

## Testes obrigatórios

| Teste | Configuração ou ação | Evidência esperada |
|---|---|---|
| T1 | só `S`, `R1`, `R2` e `C` | entrega pelos três saltos do caminho superior |
| T2 | os seis nós | uma leitura salva por identificador e a outra cópia como duplicata |
| T3 | desligar `R1` na pausa após a leitura 10 | novas leituras chegam pelo caminho `R3 → R4` |
| T4 | desligar `R2` na pausa após a leitura 10 | `R1` tenta enviar a `R2`; `R3 → R4` mantém as entregas |
| T5 | desligar `R2` e `R4` na pausa após a leitura 10 | leituras 11 a 20 não chegam ao coletor |
| T6 | todos com TTL inicial 2 | `R2` e `R4` recebem TTL 0 e descartam |
| T7 | `S` envia duas cópias idênticas a `R1` | `R1` encaminha uma e descarta a repetição |

T1, T2 e T6 geram 10 leituras; T3, T4 e T5 geram 20, com pausa de 12 s após a
décima.

## Saídas

| Saída | Caminho |
|---|---|
| Logs por nó e por teste | `data/raw/<TESTE>/<execucao>/logs/<no>.jsonl` |
| Console por nó | `data/raw/<TESTE>/<execucao>/console/<no>.out` |
| Leituras salvas pelo coletor | `data/raw/<TESTE>/<execucao>/entregas.csv` |
| Parâmetros, portas, versões e interrupções | `data/raw/<TESTE>/<execucao>/execucao.json` |
| Resumo por teste | `data/processed/resumo_testes.csv` |
| Envios por nó | `data/processed/envios_por_no.csv` |
| Descartes por motivo | `data/processed/descartes.csv` |
| Leituras consolidadas | `data/processed/entregas_consolidadas.csv` |
| Tabela de resultados e percurso | `data/processed/resultados.md` |
| Injeção de pacotes inválidos | `data/raw/injecao/<execucao>/injecao.json` |

## Documentação

- [`docs/planejamento.md`](docs/planejamento.md) — portas, vizinhos, campos e divisão de tarefas
- [`docs/prototipo.md`](docs/prototipo.md) — os marcos do desenvolvimento com commits, testes e logs
- [`docs/topologia.md`](docs/topologia.md) — diagrama, vizinhança e efeito de cada falha
- [`docs/protocolo.md`](docs/protocolo.md) — validação, TTL, duplicatas e ações de log
- [`docs/roteiro_apresentacao.md`](docs/roteiro_apresentacao.md) — roteiro da demonstração
- [`data/processed/resultados.md`](data/processed/resultados.md) — tabela de resultados da última bateria

## Licença

GPL-2.0 (veja [`LICENSE`](LICENSE)).
