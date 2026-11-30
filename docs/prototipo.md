# Protótipo: como o sistema foi construído

A seção 7 do enunciado sugere uma ordem de desenvolvimento em cinco passos. Este
documento mostra **onde cada passo está verificável hoje** — o commit que
introduziu a peça, o teste que a prova e a linha de log que a demonstra — para
servir de evidência do desenvolvimento, e não de narrativa.

## Como ler este documento

| Marco (§7) | O que foi entregue | Onde verificar |
|---|---|---|
| 1. Um pacote entre dois processos | montagem, validação e serialização do pacote; envio e recepção por UDP | `src/prn_rede/pacote.py`, `tests/test_pacote.py`, log de `R1` no T1 |
| 2. Caminho de três saltos | vizinhança `S → R1 → R2 → C`, TTL reduzido a cada salto | `src/prn_rede/no.py`, `tests/test_integracao.py`, log de `R1`, `R2` e `C` no T1 |
| 3. Segundo caminho e deduplicação | `R3` e `R4` ativos, identificador `(origem, sequencia)` e descarte de repetição | `src/prn_rede/config.py`, log de `C` no T2 e de `R1` no T7 |
| 4. TTL, remetentes e descartes | TTL inicial, descarte por limite de saltos, validação de remetente e de formato | `src/prn_rede/pacote.py`, `scripts/injetor.py`, logs do T6 e da injeção |
| 5. Testes, números e demonstração | orquestração T1–T7, consolidação, percurso e roteiro da apresentação | `scripts/`, `data/processed/`, `docs/roteiro_apresentacao.md` |

Os trechos de log citados abaixo foram copiados das execuções versionadas em
`data/raw/`; o horário foi omitido para caber na linha.

## Marco 1 — um pacote entre dois processos

**Peça entregue.** O pacote é um objeto JSON com os cinco campos do enunciado; a
montagem, a validação e a serialização estão em `src/prn_rede/pacote.py`
(commit `48591b7`), e o envio/recepção em UDP, com o remetente identificado pela
porta de origem do datagrama, está em `src/prn_rede/no.py` (commit `b6700a3`).

**Prova.** `tests/test_pacote.py` tem 20 casos: ida e volta da serialização,
campo ausente, `ttl` fracionário, `ttl` booleano, `ttl` negativo, destino
diferente de `C`, temperatura não numérica. `tests/test_integracao.py` sobe
processos reais e confere o que chegou.

**Evidência no log.** Primeira recepção de `R1` no T1 — os cinco campos chegaram
íntegros e o TTL já veio reduzido pela cópia do sensor:

```json
{"no": "R1", "acao": "recepcao", "origem": "S", "sequencia": 1,
 "remetente": "S", "ttl": 2, "temperatura_c": 29.1}
```

## Marco 2 — o caminho de três saltos

**Peça entregue.** A vizinhança permitida está em `VIZINHOS`
(`src/prn_rede/config.py`, commit `44329ff`) e `config.proximo()` devolve o
próximo nó. O retransmissor recebe, valida, reduz o TTL em uma unidade e envia
(`_tratar_retransmissor`, commit `b6700a3`); o coletor entrega
(`_tratar_coletor`, mesmo commit).

**Prova.** `tests/test_integracao.py::TestCaminhoUnico` afirma três saltos, uma
linha por leitura em `entregas.csv` e TTL 0 na última recepção;
`tests/test_topologia.py::TestSaltos::test_tres_saltos_ate_o_coletor` prova a
mesma regra sem socket.

**Evidência no log.** A mesma leitura 1 atravessando o caminho superior:

```json
{"no": "R1", "acao": "encaminhamento", "sequencia": 1, "remetente": "S",
 "proximo": "R2", "ttl": 1, "motivo": "ttl_reduzido"}
{"no": "R2", "acao": "encaminhamento", "sequencia": 1, "remetente": "R1",
 "proximo": "C", "ttl": 0, "motivo": "ttl_reduzido"}
{"no": "C", "acao": "entrega", "sequencia": 1, "remetente": "R2",
 "ttl": 0, "motivo": "primeira_copia_valida"}
```

## Marco 3 — o segundo caminho e a deduplicação

**Peça entregue.** `R3` e `R4` entram na mesma tabela de vizinhança (commit
`44329ff`), formando o caminho `S → R3 → R4 → C` sem nenhum nó em comum com o
superior. O controle de duplicatas aparece duas vezes: no retransmissor
(`Identificadores` + `decidir_repassagem`, que marca o identificador só depois de
o socket aceitar o envio — commit `48591b7`) e no coletor, que salva a primeira
cópia válida e registra as demais como duplicata (commit `b6700a3`).

**Prova.** `tests/test_topologia.py::TestDoisCaminhos` simula os dois caminhos com
um conjunto de identificadores por nó e exige uma entrega e uma duplicata;
`test_pacote_repetido_no_mesmo_caminho_e_descartado` cobre o T7.

**Evidência no log.** T2 — a segunda cópia chega pelo caminho inferior:

```json
{"no": "C", "acao": "duplicata", "sequencia": 1, "remetente": "R4",
 "ttl": 0, "motivo": "identificador_ja_entregue"}
```

T7 — duas cópias idênticas no mesmo caminho, e o retransmissor descarta a
repetição:

```json
{"no": "R1", "acao": "descarte_duplicata", "sequencia": 1, "remetente": "S",
 "ttl": 2, "motivo": "identificador_ja_encaminhado"}
```

## Marco 4 — TTL, validação de remetentes e registros de descarte

**Peça entregue.** TTL inicial 3 e cópia de saída com 2 (`config.TTL_INICIAL`,
`pacote.copia_com_ttl`); TTL zero é descarte por limite de saltos e TTL negativo é
pacote inválido (`pacote.validar_pacote` e `decidir_repassagem`, commit
`48591b7`). A lista de remetentes aceitos é derivada de `VIZINHOS`
(`config.REMETENTES`, commit `44329ff`) e é checada antes do formato no
retransmissor e depois do formato no coletor. Todos os descartes têm ação e motivo
próprios (`config.ACOES_DESCARTE`). O `scripts/injetor.py` (commit `a861d81`)
fecha a lacuna de evidência, porque os cenários T1–T7 só usam tráfego legítimo.

**Prova.** `tests/test_pacote.py::TestRepassagem` (TTL zero, duplicata com
prioridade sobre o TTL) e `TestValidacao` (motivo por motivo);
`tests/test_integracao.py::TestTtlInsuficiente` reproduz o T6.

**Evidência no log.** T6 — a cópia morre em `R2`:

```json
{"no": "R2", "acao": "descarte_ttl", "sequencia": 1, "remetente": "R1",
 "ttl": 0, "motivo": "limite_de_saltos"}
```

Injeção — formato e remetente:

```json
{"no": "R1", "acao": "descarte_formato", "remetente": "S", "motivo": "json_invalido"}
{"no": "R1", "acao": "descarte_remetente", "sequencia": 6, "ttl": 2,
 "motivo": "remetente_fora_da_tabela"}
```

## Marco 5 — testes, números e demonstração

**Peça entregue.** Orquestração dos sete cenários com pausa, falha e espera do
trânsito (`scripts/executar_teste.py`, commits `49ecf08` e `847e39e`;
`scripts/executar_todos.py`); consolidação com tabela esperado × observado,
envios por nó, descartes por motivo e reconstrução de percurso
(`scripts/consolidar.py` e `scripts/percurso.py`, commit `5c170c6`); suíte de 35
testes com `scripts/verificar.py` (commit `3089918`); execuções versionadas
(commit `6e64cc7`) e o roteiro da apresentação (commit `03db62e`).

**Prova.** `data/processed/resumo_testes.csv` traz uma linha por teste com a
coluna `situacao`; as sete estão em `confere`. `data/processed/resultados.md`
traz a conferência do T2 com os 60 envios decompostos em 20 do sensor e 40 dos
retransmissores.

**Evidência no log.** O resumo que o próprio lote imprime ao final do T2:

```
    S  leitura_gerada=10 envio_aceito=20
    R1 encaminhamento=10 ...  R2 encaminhamento=10 ...
    R3 encaminhamento=10 ...  R4 encaminhamento=10 ...
    C  entrega=10 duplicata=10
```

## Como refazer cada marco em dois minutos

Os comandos abaixo escrevem em `data/raw/prototipo/`, para não misturar com as
execuções que estão versionadas:

```bash
# marcos 1, 2 e 3: caminho único, dois caminhos e duplicata
python scripts/executar_teste.py T1 --raw data/raw/prototipo --intervalo 0.5
python scripts/executar_teste.py T2 --raw data/raw/prototipo --intervalo 0.5
python scripts/executar_teste.py T7 --raw data/raw/prototipo

# marco 4: TTL insuficiente e descartes de validação
python scripts/executar_teste.py T6 --raw data/raw/prototipo --intervalo 0.5
python scripts/injetor.py --raw data/raw/prototipo

# marco 5: bateria completa, consolidação e testes
python scripts/executar_todos.py
python scripts/consolidar.py
python scripts/verificar.py
```

Para seguir uma leitura salto a salto:

```bash
python scripts/percurso.py --raw data/raw/prototipo --teste T1 --sequencia 1
```

## Nota sobre a ordem dos commits

Os commits estão agrupados **por módulo** (configuração → pacote → nó →
orquestração → consolidação → testes → dados → documentação), e não na ordem dos
cinco passos da seção 7: as peças foram escritas e validadas em conjunto, e a
ordem que ficou no histórico é a de leitura do código. O que garante a
equivalência com a sequência sugerida é o cruzamento acima: cada passo tem o
commit que o introduziu, o teste que o prova e a linha de log que o demonstra.

A primeira versão funcional produziu cerca de 3 mil linhas entre código, scripts e
testes, e o repositório fechou com 781 linhas de documentação (README e os cinco
documentos de `docs/`) e 104 arquivos de dados (logs, CSVs e metadados de
execução); a bateria completa roda em 4,1 min e a suíte de testes em cerca de 5 s.
