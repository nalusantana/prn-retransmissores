# PRN com retransmissão — dois caminhos, TTL e controle de duplicatas

Rede por pacotes (Packet Radio Network) em Python sobre sockets UDP. Um sensor
`S` está distante da estação coletora `C` e depende de quatro retransmissores
organizados em dois caminhos de três saltos. O sistema mantém os dois caminhos
ativos ao mesmo tempo, elimina duplicatas no coletor, limita os saltos pelo TTL
e continua entregando quando um retransmissor cai.

- **Topologia:** `S` + `R1..R4` + `C`, dois caminhos de três saltos
  (`S → R1 → R2 → C` e `S → R3 → R4 → C`), seis processos e uma porta UDP fixa
  por nó.
- **Protocolo:** pacote JSON com `origem`, `destino`, `sequencia`, `ttl` e
  `temperatura_c`; o par `(origem, sequencia)` identifica a leitura.
- **Redundância:** cada leitura sai do sensor duas vezes, com TTL 2; o coletor
  salva a primeira cópia válida e registra a outra como duplicata.
- **Bateria:** os sete testes obrigatórios (T1 a T7) rodam com um comando e
  deixam logs separados por teste, CSVs de leituras e a tabela de resultados em
  `data/processed/`.

Resultados da última bateria: [`data/processed/resultados.md`](data/processed/resultados.md).

## Estrutura

```
prn-retransmissores/
├── src/prn_rede/
│   ├── config.py           # topologia, portas, TTL e nomes das ações de log
│   ├── pacote.py           # pacote JSON, validação e controle de duplicatas
│   ├── registro.py         # logs JSONL por nó e entregas.csv do coletor
│   ├── no.py               # laço de cada papel: gerar, receber, encaminhar, entregar
│   ├── percurso.py         # reconstrução do percurso de uma leitura pelos logs
│   └── __main__.py         # linha de comando (--no S|R1|R2|R3|R4|C)
├── scripts/
│   ├── executar_teste.py   # sobe os processos e executa um cenário (T1..T7)
│   ├── executar_todos.py   # bateria completa + consolidação
│   ├── consolidar.py       # métricas por teste -> data/processed/
│   ├── injetor.py          # pacotes inválidos -> descartes de validação
│   ├── percurso.py         # percurso de uma leitura (tabela Markdown)
│   └── verificar.py        # suíte de testes automatizados
├── tests/                  # unittest: pacote, topologia e integração com sockets
├── docs/                   # planejamento, protótipo, topologia, protocolo e roteiro
├── data/
│   ├── raw/<TESTE>/<AAAAmmdd-HHMMSS>/   # logs, console, entregas.csv, execucao.json
│   └── processed/                       # CSVs consolidados e tabela de resultados
├── requirements.txt        # sem dependências externas (biblioteca padrão)
└── README.md
```

O pacote Python se chama `prn_rede`, e não `prn`, porque `PRN` é nome de
dispositivo reservado no Windows: ferramentas do sistema — inclusive o Git — não
conseguem abrir arquivos em uma pasta com esse nome exato. O prefixo mantém a
identidade da rede e evita o conflito nas três plataformas.

## Topologia e portas

```
        caminho superior
        S ─────► R1 ─────► R2 ─────┐
        │                          ▼
        │                          C
        │                          ▲
        └─────► R3 ─────► R4 ─────┘
        caminho inferior

  S (9101) ─► R1 (9102) ─► R2 (9103) ─► C (9106)
  S (9101) ─► R3 (9104) ─► R4 (9105) ─► C (9106)
```

| Nó | Porta | Recebe de | Envia para | Responsabilidade |
|---|---|---|---|---|
| `S` | 9101 | — | `R1`, `R3` | gera a leitura e envia uma cópia por caminho |
| `R1` | 9102 | `S` | `R2` | encaminha a primeira cópia válida |
| `R2` | 9103 | `R1` | `C` | entrega a cópia do caminho superior |
| `R3` | 9104 | `S` | `R4` | encaminha a primeira cópia válida |
| `R4` | 9105 | `R3` | `C` | entrega a cópia do caminho inferior |
| `C` | 9106 | `R2`, `R4` | — | salva cada leitura uma vez e registra duplicatas |

A porta é a mesma para envio e recepção, e o remetente de cada salto é
identificado pelo endereço e pela porta de origem do datagrama — não por um
campo do pacote. A configuração completa está em
[`src/prn_rede/config.py`](src/prn_rede/config.py); a lista de remetentes aceitos é
derivada dela, de modo que vizinhança e aceitação nunca divergem.

## Requisitos

- Python 3.11 ou superior (desenvolvido e testado em 3.11.9).
- Nenhuma dependência externa: apenas `socket`, `json`, `csv`, `unittest`,
  `argparse`, `platform` e `random` da biblioteca padrão.
- Portas 9101 a 9106 livres em `127.0.0.1` (os testes automatizados usam
  19101 a 19106 e não conflitam).

## Instalação

📁 **Pasta:** onde o repositório será clonado

```bash
git clone https://github.com/nalusantana/prn-retransmissores.git
cd prn-retransmissores
```

📁 **Pasta:** `prn-retransmissores/`

Confirme a versão do Python (não é preciso `pip install`, o projeto não tem
dependências):

```bash
python --version
```

Se preferir um ambiente virtual isolado (opcional):

```bash
python -m venv .venv
source .venv/bin/activate        # Linux
.venv\Scripts\Activate.ps1       # Windows (PowerShell)
```

## Execução

### 1. Demonstração manual: um terminal por nó

O programa é um só; o papel vem de `--no`. Nos comandos abaixo, `--pasta` é a
pasta da execução e `--execucao` é o identificador que aparece em todos os logs.
Abra um terminal por nó, a partir da raiz do repositório:

```bash
# Linux/macOS — em cada terminal, uma vez:
export PYTHONPATH=src

# Windows (PowerShell) — em cada terminal, uma vez:
$env:PYTHONPATH = "src"

# Terminal 1..4: coletor e retransmissores (na ordem C, R2, R4, R1, R3)
python -m prn_rede --no C  --execucao demo --pasta data/raw/demo
python -m prn_rede --no R2 --execucao demo --pasta data/raw/demo
python -m prn_rede --no R1 --execucao demo --pasta data/raw/demo
python -m prn_rede --no R3 --execucao demo --pasta data/raw/demo
python -m prn_rede --no R4 --execucao demo --pasta data/raw/demo

# Terminal 5: sensor, depois dos receptores prontos
python -m prn_rede --no S --execucao demo --pasta data/raw/demo --leituras 5
```

Cada processo imprime uma linha por evento no terminal e grava o mesmo evento em
`data/raw/demo/logs/<no>.jsonl`. O coletor grava as leituras únicas em
`data/raw/demo/entregas.csv`. Ao terminar, encerre os receptores com `Ctrl+C`.
Nos testes com falha, abra um terminal extra e interrompa o nó indicado.

### 2. Um cenário automatizado

O orquestrador sobe todos os processos do cenário, espera cada um registrar
`pronto`, aplica a falha prevista na pausa do sensor, espera o dreno de 5 s e
encerra o que restou:

```bash
python scripts/executar_teste.py T2
python scripts/executar_teste.py --listar        # lista os sete cenários
```

Cada execução vira `data/raw/T2/T2_AAAAmmdd-HHMMSS/` com `logs/`, `console/`,
`entregas.csv` e `execucao.json` (parâmetros, portas, versões e interrupções).

### 3. Bateria completa

```bash
python scripts/executar_todos.py
```

Com o intervalo padrão de 2 s a bateria leva cerca de 5 minutos, porque T3, T4 e
T5 têm 20 leituras e uma pausa de 12 s. Ao final, o próprio lote roda a
consolidação. Para uma demonstração rápida:

```bash
python scripts/executar_todos.py --intervalo 0.5
python scripts/executar_todos.py --testes T1 T2 T7
```

### 4. Consolidar e acompanhar uma leitura

```bash
python scripts/consolidar.py                      # data/processed/
python scripts/percurso.py --teste T2 --sequencia 5
```

O `consolidar.py` gera `resumo_testes.csv`, `envios_por_no.csv`,
`descartes.csv`, `entregas_consolidadas.csv` e `resultados.md`, com a
tabela esperado × observado, a conferência do T2 e o percurso de uma leitura. O
`percurso.py` reconstrói a linha do tempo de qualquer leitura, salto a salto.

### 5. Testes automatizados

```bash
python scripts/verificar.py          # todos os módulos
python scripts/verificar.py tests.test_pacote
```

A suíte cobre a validação do pacote (campo ausente, tipo errado, TTL negativo,
`bool` em campo inteiro), a regra de repassagem (TTL zero, duplicata
encaminhada), a topologia (vizinhança, remetentes aceitos, três saltos) e dois
cenários de integração com processos reais em loopback (T1 e T6).

### 6. Injeção de pacotes inválidos

Os testes T1 a T7 usam só tráfego legítimo, então não produzem
`descarte_formato` nem `descarte_remetente`. O injetor cobre essa lacuna: sobe
`C`, `R2` e `R1`, envia casos inválidos e **confere no log de cada nó** qual
descarte foi registrado.

```bash
python scripts/injetor.py
python scripts/injetor.py --listar     # lista os nove casos
```

Casos: JSON malformado, JSON que não é objeto, campo ausente, TTL negativo, TTL
booleano, destino diferente de `C`, remetente fora da vizinhança (`R3` → `R2`) e
remetente de porta fora da topologia. O último caso é um **controle positivo**:
uma leitura válida que percorre `R1 → R2 → C`, provando que a rede continua
entregando depois de receber lixo. Situação esperada na saída:

```
    ok  json_malformado              R1 descarte_formato (json_invalido)
    ok  remetente_fora_da_vizinhanca R2 descarte_remetente (remetente_fora_da_tabela)
    ok  controle_valido              C entrega seq=900
```

A execução fica em `data/raw/injecao/<AAAAmmdd-HHMMSS>/` com `logs/`,
`console/` e `injecao.json`; o código de saída é 1 se alguma expectativa não
aparecer. Rode com a bateria parada — as portas são as mesmas.

## Formato do pacote

O pacote é um objeto JSON, o menor formato que preserva os cinco campos pedidos:

```json
{"origem": "S", "destino": "C", "sequencia": 42, "ttl": 3, "temperatura_c": 27.4}
```

| Campo | Exemplo | Finalidade |
|---|---|---|
| `origem` | `S` | identificar quem gerou a leitura |
| `destino` | `C` | identificar o coletor |
| `sequencia` | `42` | numerar as leituras dentro de uma execução |
| `ttl` | `3` | limitar os saltos disponíveis |
| `temperatura_c` | `27.4` | transportar o valor fictício em graus Celsius |

Regras aplicadas na validação: decodifica como JSON de um objeto; os cinco
campos existem; `origem` é `S`; `destino` é `C`; `sequencia` é inteiro positivo;
`ttl` é inteiro não negativo; `temperatura_c` é numérica. `bool` é rejeitado nos
campos inteiros, mesmo sendo subclasse de `int` em Python. As duas cópias de uma
leitura preservam `(origem, sequencia)` e `temperatura_c`.

## Regras da rede

- **TTL.** O sensor monta o pacote com TTL 3 e envia as cópias com TTL 2. Cada
  retransmissor recebe um TTL positivo, cria a cópia de saída com uma unidade a
  menos e envia ao próximo nó. TTL recebido igual a zero é descarte por limite
  de saltos; TTL negativo é pacote inválido. O coletor aceita TTL zero, que é o
  valor com que o último salto chega.
- **Remetentes.** Cada nó aceita pacotes somente de `REMETENTES[no]`, derivado
  da tabela de vizinhos. O retransmissor verifica o remetente antes do formato;
  o coletor verifica o formato antes do remetente — a ordem segue o enunciado e
  fica visível no motivo registrado.
- **Duplicatas.** O retransmissor guarda `(origem, sequencia)` em
  `Identificadores` **somente depois** de o socket aceitar o envio, e descarta a
  repetição. O coletor guarda o identificador ao salvar a primeira cópia válida
  e registra as demais como `duplicata`.
- **Envios.** Tentativa, aceite do socket e erro de envio são três eventos
  distintos. Um envio aceito não comprova a chegada ao próximo nó: a chegada
  só aparece como `recepcao` no log do destino.
- **Execução.** Cada teste começa com processos e conjuntos de identificadores
  reiniciados, em pasta própria, e a sequência recomeça em 1.

## As ações registradas nos logs

| Ação | Quem registra | Significado |
|---|---|---|
| `pronto` | todos | socket aberto e nó ouvindo (usado pelo orquestrador) |
| `leitura_gerada` | `S` | temperatura fictícia criada e pacote montado |
| `envio_tentativa` | qualquer | tentativa de envio registrada antes do `sendto` |
| `envio_aceito` | qualquer | o socket aceitou o envio |
| `envio_erro` | qualquer | o `sendto` falhou |
| `recepcao` | receptores | datagrama recebido, com remetente identificado pela porta |
| `encaminhamento` | `R1..R4` | cópia de saída criada com TTL reduzido |
| `entrega` | `C` | primeira cópia válida de uma leitura |
| `duplicata` | `C` | cópia de uma leitura já entregue |
| `descarte_ttl` | `R1..R4` | TTL recebido igual a zero |
| `descarte_duplicata` | `R1..R4` | identificador já encaminhado |
| `descarte_remetente` | qualquer | remetente fora da tabela de vizinhos |
| `descarte_formato` | qualquer | JSON inválido, campo ausente, tipo errado, TTL negativo |
| `erro_socket` | receptores | erro de socket na recepção (ex.: destino inalcançável) |
| `pausa_inicio` / `pausa_fim` | `S` | janela em que os testes derrubam nós |
| `interrupcao` | qualquer | término ordenado por sinal |
| `encerramento` | todos | fim normal ou interrompido, com o motivo |

Cada linha JSON traz `execucao`, `horario` (ISO 8601 com microssegundos), `no`,
`acao`, `origem`, `sequencia`, `remetente`, `proximo`, `ttl`,
`temperatura_c`, `motivo`, `destino` e `erro` — os campos não aplicáveis ficam
`null`.

## Testes obrigatórios

| Teste | Configuração ou ação | Evidência esperada |
|---|---|---|
| T1 | só `S`, `R1`, `R2` e `C` | entrega pelos três saltos do caminho superior |
| T2 | todos os seis nós | uma leitura salva por identificador e a outra cópia como duplicata |
| T3 | desligar `R1` na pausa após a leitura 10 | novas leituras chegam pelo caminho `R3 → R4` |
| T4 | desligar `R2` na pausa após a leitura 10 | `R1` tenta enviar a `R2`; `R3 → R4` mantém as entregas |
| T5 | desligar `R2` e `R4` na pausa após a leitura 10 | leituras 11 a 20 não chegam ao coletor |
| T6 | todos rodando com TTL inicial 2 | `R2` e `R4` recebem TTL 0 e descartam |
| T7 | `S` envia duas cópias idênticas a `R1` | `R1` encaminha uma e descarta a repetição |

Em T1, T2 e T6 o sensor gera 10 leituras; em T3, T4 e T5, 20 leituras com pausa
após a décima; T7 substitui a geração periódica por uma única leitura com duas
cópias. A pausa dura 12 s e é justamente a janela em que o orquestrador desliga
os nós do cenário.

## Resultados da última bateria

Execução de 29/11/2026, intervalo de 2 s, semente 42. Tabela completa em
[`data/processed/resultados.md`](data/processed/resultados.md);
CSVs em [`data/processed/`](data/processed).

| Teste | Cenário | Leituras | Únicas em C | Duplicatas | Taxa de entrega |
|---|---|---|---|---|---|
| T1 | um caminho | 10 | 10 | 0 | 100 % |
| T2 | dois caminhos | 10 | 10 | 10 | 100 % |
| T3 | falha de R1 | 20 | 20 | 10 | 100 % |
| T4 | falha de R2 | 20 | 20 | 10 | 100 % |
| T5 | dois caminhos interrompidos | 20 | 10 | 10 | 50 % |
| T6 | TTL inicial 2 | 10 | 0 | 0 | 0 % |
| T7 | pacote repetido | 1 | 1 | 0 | 100 % |

No T2 a conferência fecha exatamente com a seção 10 do enunciado: 10 leituras
únicas, 10 duplicatas, 40 encaminhamentos nos quatro retransmissores, 20 envios
do sensor e 60 envios na rede.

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
| Todas as leituras entregues | `data/processed/entregas_consolidadas.csv` |
| Tabela de resultados e percurso | `data/processed/resultados.md` |
| Injeção de pacotes inválidos | `data/raw/injecao/<execucao>/injecao.json` |

## Reprodutibilidade

- A temperatura fictícia usa semente fixa (`--semente`, padrão 42), então a
  mesma sequência de leituras se repete em qualquer máquina.
- A topologia e as portas são dados de `src/prn_rede/config.py`; a tabela de
  remetentes aceitos é derivada da vizinhança, não digitada à mão.
- Cada execução grava `execucao.json` com parâmetros, portas, vizinhança,
  interrupções, versão do Python e sistema operacional.
- `PRN_PORTA_BASE` desloca a faixa de portas, o que permite rodar a bateria e a
  suíte de testes ao mesmo tempo.
- A ordem de chegada das duas cópias varia entre execuções; o que não varia é
  quantas leituras únicas e quantas duplicatas o coletor registra.

## Limitações

- **Emulação, não rádio.** Os seis processos rodam em `127.0.0.1` e a
  conectividade é uma lista de vizinhos: não há alcance, colisão, atenuação,
  ruído nem captura de portadora. O que se mede é o encaminhamento, o TTL e a
  deduplicação, não o desempenho do meio físico.
- **Sem confirmação de salto.** O cenário básico não exige ACK nem repetição
  automática: um envio aceito pelo socket pode não chegar ao próximo nó, e isso
  só é detectável nos logs (`envio_aceito` sem `recepcao` correspondente).
- **Sem descoberta de rotas.** A tabela de vizinhos é fixa; não há protocolo de
  roteamento nem reconfiguração quando um nó cai. A tolerância a falhas vem da
  redundância de caminhos, não de recuperação de rota.
- **Sem relógio comum.** O horário é o do sistema local; a ordem entre nós
  depende dele. Com a resolução de microssegundos a ordem causal aparece nos
  logs, mas não há sincronização de relógio entre processos.
- **Encerramento depende do sistema.** No Windows o encerramento ordenado usa
  `CTRL_BREAK` (o Python do filho converte em `SIGBREAK`); onde o sinal não é
  entregue, o processo é finalizado e a interrupção fica registrada apenas no
  `execucao.json`.

## Trabalho da disciplina

- **Curso:** Engenharia de Software — Redes Móveis, IFG Câmpus Inhumas, 2026/2.
- **Professor:** Rogério Sousa e Silva.
- **Integrantes:** Ana Luiza Maconi e Bruna Borges da Silva.
- **Entrega:** 03/12/2026 — este repositório (a simulação). O relatório técnico é um
  entregável separado, de responsabilidade da Bruna, e não faz parte deste repositório.
- **Documentação de apoio:** [`docs/planejamento.md`](docs/planejamento.md),
  [`docs/prototipo.md`](docs/prototipo.md), [`docs/topologia.md`](docs/topologia.md),
  [`docs/protocolo.md`](docs/protocolo.md) e
  [`docs/roteiro_apresentacao.md`](docs/roteiro_apresentacao.md).

## Licença

GPL-2.0 (veja [`LICENSE`](LICENSE)), a mesma do projeto de referência do grupo.
