# PRN com retransmissão — dois caminhos, TTL e controle de duplicatas

Rede por pacotes em Python sobre sockets UDP: um sensor `S` distante do coletor
`C` entrega suas leituras por quatro retransmissores organizados em dois caminhos
de três saltos, com os dois caminhos ativos, controle de duplicatas e limite de
saltos por TTL.

Engenharia de Software — Redes Móveis, IFG Câmpus Inhumas, 2026/2.
Integrantes: Ana Luiza Maconi e Bruna Borges da Silva.

## Requisitos

- Python 3.11 ou superior (desenvolvido e testado em 3.11.9, no Windows 11;
  também roda em Linux — o encerramento ordenado usa `SIGTERM` em vez do
  `CTRL_BREAK` do Windows).
- Nenhuma dependência externa: só a biblioteca padrão do Python, sem nenhum
  pacote de terceiros (`socket` para UDP, `json`, `csv`, `unittest`, `argparse`).
  Veja [`requirements.txt`](requirements.txt).
- Portas 9101 a 9106 livres em `127.0.0.1` (os testes automatizados usam
  19101 a 19106 e não conflitam; `PRN_PORTA_BASE` desloca a faixa inteira).

## Instalação

```bash
git clone https://github.com/nalusantana/prn-retransmissores.git
cd prn-retransmissores
python --version
```

Não é preciso `pip install`. Todos os comandos deste README são executados a
partir da raiz do repositório.

## Verificação rápida (≈ 5 s)

```bash
python scripts/verificar.py
```

Esperado ao final: `Ran 35 tests` e `OK`. Os testes unitários provam o pacote, o
TTL e o controle de duplicatas; os dois cenários de integração sobem processos
reais em loopback nas portas 19101 a 19106, sem tocar em `data/`.

A bateria completa dos sete cenários leva cerca de 5 minutos e está no item 2 de
**Comandos**, adiante.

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
consolidação. Para uma execução mais rápida, `--intervalo 0.5`.

### 3. Consolidar os resultados

```bash
python scripts/consolidar.py
python scripts/percurso.py --teste T2 --sequencia 5
```

Gera em `data/processed/` o resumo por teste, os envios por nó, os descartes por
motivo, as leituras consolidadas e a tabela de resultados com o percurso de uma
leitura. Para cada teste a consolidação usa a execução **mais recente** em
`data/raw/<TESTE>/`; para escolher outra, use `--execucao <pasta>`.

### 4. Pacotes inválidos (descarte por formato e por remetente)

```bash
python scripts/injetor.py
```

Injeta os casos inválidos, confere o descarte no log de cada nó e termina com um
controle positivo. Rode com a bateria parada — as portas são as mesmas.

### 5. Execução manual, um terminal por nó

```bash
export PYTHONPATH=src          # Windows (PowerShell): $env:PYTHONPATH = "src"
python -m prn_rede --help
python -m prn_rede --no C  --execucao demo --pasta data/raw/demo
python -m prn_rede --no R2 --execucao demo --pasta data/raw/demo
python -m prn_rede --no R1 --execucao demo --pasta data/raw/demo
python -m prn_rede --no R3 --execucao demo --pasta data/raw/demo
python -m prn_rede --no R4 --execucao demo --pasta data/raw/demo
python -m prn_rede --no S  --execucao demo --pasta data/raw/demo --leituras 5
```

Cada processo imprime um evento por linha no terminal e grava o mesmo evento em
`data/raw/demo/logs/<no>.jsonl`. Encerre os receptores com `Ctrl+C`. A pasta é
reaproveitada: uma nova execução manual **acrescenta** linhas aos logs anteriores
(para começar limpo, apague `data/raw/demo/` antes).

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

Cada rodada cria uma pasta nova em `data/raw/`; `data/processed/` é sempre
sobrescrita pela consolidação.

## Reprodutibilidade

O repositório já traz uma bateria completa de T1 a T7 em `data/raw/<TESTE>/` e a
consolidação correspondente em `data/processed/`. Para refazer tudo do zero:

```bash
python scripts/executar_todos.py
```

O que se repete e o que varia entre execuções:

- **Repete:** a temperatura, porque é gerada com semente fixa (`--semente 42`); e
  todos os números da seção 10 do enunciado. No T2 o esperado é 10 leituras
  únicas, 10 duplicatas, 40 encaminhamentos nos quatro retransmissores, 20 envios
  do sensor e 60 envios na rede. `scripts/consolidar.py` recalcula esses valores
  a partir dos logs e marca `confere` ou `divergente` em
  `data/processed/resumo_testes.csv`.
- **Varia:** horários, o nome da pasta da execução e a ordem de chegada das duas
  cópias de uma leitura (o caminho superior e o inferior competem pelo
  escalonamento do sistema operacional). Por isso o percurso é reconstruído com
  desempate por TTL, e não pela ordem de escrita dos arquivos.

O encerramento de um nó no fim do teste é ordenado (`CTRL_BREAK` no Windows,
`SIGTERM` no Linux), o que mantém o evento `interrupcao` no log de cada nó.

## Problemas comuns

| Sintoma | Causa e solução |
|---|---|
| "endereço já em uso" ao subir um nó | as portas 9101 a 9106 estão ocupadas (bateria ou injetor ainda rodando). Encerre os processos ou desloque a faixa com a variável `PRN_PORTA_BASE` (por exemplo, 9301). |
| `o nó R1 não registrou 'pronto'` | mesmo caso acima: a porta do nó está ocupada. O `console/<no>.out` da execução traz o erro exato. |
| acentos aparecem trocados no terminal do Windows | é o code page do console. Rode `chcp 65001` antes, ou defina `PYTHONIOENCODING=utf-8`. Os arquivos gerados são sempre UTF-8. |
| `No module named 'prn_rede'` | faltou `PYTHONPATH=src` ao chamar `python -m prn_rede` diretamente; os scripts em `scripts/` já configuram isso. |
| `nenhuma execução encontrada em data/raw` | o `consolidar.py` só lê o que existe em `data/raw`. Rode antes `python scripts/executar_todos.py`. |

## Documentação

- [`docs/planejamento.md`](docs/planejamento.md) — portas, vizinhos, campos e parâmetros
- [`docs/prototipo.md`](docs/prototipo.md) — os marcos do desenvolvimento com commits, testes e logs
- [`docs/topologia.md`](docs/topologia.md) — diagrama, vizinhança e efeito de cada falha
- [`docs/protocolo.md`](docs/protocolo.md) — validação, TTL, duplicatas e ações de log
- [`data/processed/resultados.md`](data/processed/resultados.md) — tabela de resultados da última bateria

## Licença

GPL-2.0 (veja [`LICENSE`](LICENSE)).
