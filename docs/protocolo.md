# Protocolo da PRN

Documento de apoio: o pacote, a validação, a regra de TTL, o controle de
duplicatas e o vocabulário dos logs. O código correspondente está em
[`src/prn_rede/pacote.py`](../src/prn_rede/pacote.py) e
[`src/prn_rede/no.py`](../src/prn_rede/no.py).

## O pacote

```json
{"origem": "S", "destino": "C", "sequencia": 42, "ttl": 3, "temperatura_c": 27.4}
```

| Campo | Tipo | Exemplo | Finalidade |
|---|---|---|---|
| `origem` | texto | `"S"` | identificar quem gerou a leitura |
| `destino` | texto | `"C"` | identificar o coletor |
| `sequencia` | inteiro ≥ 1 | `42` | numerar as leituras dentro de uma execução |
| `ttl` | inteiro ≥ 0 | `3` | limitar os saltos disponíveis |
| `temperatura_c` | número | `27.4` | valor fictício em graus Celsius |

O par `(origem, sequencia)` é o **identificador da leitura**. As duas cópias de
uma leitura preservam esse par e a temperatura; o que muda entre elas é apenas o
caminho percorrido.

Escolhas de implementação:

- o pacote é serializado em JSON UTF-8 com chaves ordenadas, o que deixa o
  datagrama pequeno (menos de 100 bytes) e legível no log;
- não há campo de salto nem de caminho: o caminho é deduzido dos logs;
- a sequência começa em 1 e cresce a cada leitura do sensor.

## Validação

A validação é uma função pura (`validar_pacote`), testada isoladamente. Ela
devolve o pacote ou um motivo de descarte, que vai para o log:

| Verificação | Motivo registrado |
|---|---|
| decodifica como JSON | `json_invalido` |
| é um objeto JSON | `nao_e_objeto` |
| os cinco campos existem | `campo_ausente:<campo>` |
| `origem` é `S` | `origem_invalida` |
| `destino` é `C` | `destino_invalido` |
| `sequencia` é inteiro ≥ 1 | `sequencia_invalida` |
| `ttl` é inteiro | `tipo_invalido:ttl` |
| `ttl` não é negativo | `ttl_negativo` |
| `temperatura_c` é numérica | `tipo_invalido:temperatura_c` |

`bool` é rejeitado nos campos inteiros mesmo sendo subclasse de `int` em Python —
sem essa checagem, `"ttl": true` passaria como TTL 1.

A ordem das verificações segue a seção 5 do enunciado:

- **retransmissor:** remetente permitido → formato/validação → duplicata → TTL;
- **coletor:** formato/validação → remetente `R2` ou `R4` → duplicata.

Os cenários T1 a T7 só usam tráfego legítimo e, por isso, não registram
`descarte_formato` nem `descarte_remetente`. Essa evidência vem de
`python scripts/injetor.py`, que envia cada caso inválido — JSON malformado,
objeto de outro tipo, campo ausente, TTL negativo, TTL booleano, destino errado,
remetente fora da vizinhança e remetente de porta desconhecida — e confere no log
de cada nó qual motivo foi registrado, terminando com um controle positivo (uma
leitura válida que ainda percorre `R1 → R2 → C`).

## Regra de TTL

| Evento | TTL recebido | Ação |
|---|---|---|
| sensor monta o pacote | — | TTL inicial **3** |
| sensor envia cada cópia | 3 | cópia sai com TTL **2** |
| retransmissor recebe e encaminha | 2 | cópia de saída com TTL **1** |
| retransmissor recebe e encaminha | 1 | cópia de saída com TTL **0** |
| retransmissor recebe | 0 | `descarte_ttl` (limite de saltos) |
| coletor recebe | 0 | `entrega` ou `duplicata` (aceita TTL 0) |
| qualquer nó recebe | negativo | `descarte_formato` com motivo `ttl_negativo` |

Com TTL inicial 2 (cenário T6), as cópias saem do sensor com TTL 1, `R1` e `R3`
encaminham com TTL 0 e `R2` e `R4` descartam por limite de saltos: nenhuma
leitura chega ao coletor. É o teste que mostra que o TTL limita o alcance
independentemente da topologia.

## Controle de duplicatas

O controle usa a mesma estrutura (`Identificadores`) em dois papéis:

| Nó | O que guarda | Quando guarda | O que faz na repetição |
|---|---|---|---|
| `R1..R4` | identificadores já encaminhados | **depois** de o socket aceitar o envio | `descarte_duplicata` |
| `C` | identificadores já entregues | ao salvar a primeira cópia válida | registra `duplicata` |

Guardar no retransmissor somente após o aceite do socket evita que uma falha de
envio consuma a única chance de encaminhar aquela leitura. A ordem de avaliação
também importa: a duplicata é reconhecida **antes** do TTL, de modo que uma
repetição do mesmo pacote nunca gera um segundo encaminhamento (cenário T7).

O coletor não descarta silenciosamente: a cópia excedente aparece no log como
`duplicata` e entra na contagem do teste, que é o que permite comparar
"10 leituras únicas" com "10 duplicatas" no T2.

## Envios: tentativa, aceite e erro

Cada `sendto` gera até dois eventos:

1. `envio_tentativa` — registrado **antes** do `sendto`;
2. `envio_aceito` — o socket aceitou o envio (com o número de bytes);
3. `envio_erro` — o `sendto` falhou (com a mensagem de erro).

Um envio aceito **não comprova** a chegada ao próximo nó. A prova de chegada é o
evento `recepcao` no log do destino. Nos testes com falha, os envios para o nó
desligado continuam sendo aceitos e o que desaparece é a `recepcao` — é assim
que se distingue "envio tentado a um nó desligado" de "recepção confirmada".

Em Windows, o ICMP "porta inalcançável" chega ao socket como erro em uma
recepção posterior; o nó registra `erro_socket` com motivo `destino_inalcancavel`
e continua ouvindo.

## Ações registradas

| Ação | Quem | Significado |
|---|---|---|
| `pronto` | todos | socket aberto, com porta, vizinhos e remetentes aceitos |
| `leitura_gerada` | `S` | leitura criada (TTL inicial e temperatura) |
| `envio_tentativa` | qualquer | tentativa de envio |
| `envio_aceito` | qualquer | envio aceito pelo socket |
| `envio_erro` | qualquer | envio recusado pelo socket |
| `recepcao` | receptores | datagrama recebido, com remetente e motivo de invalidade |
| `encaminhamento` | `R1..R4` | cópia de saída com TTL reduzido |
| `entrega` | `C` | primeira cópia válida da leitura |
| `duplicata` | `C` | cópia de leitura já entregue |
| `descarte_ttl` | `R1..R4` | TTL recebido igual a zero |
| `descarte_duplicata` | `R1..R4` | identificador já encaminhado |
| `descarte_remetente` | qualquer | remetente fora da tabela |
| `descarte_formato` | qualquer | pacote inválido (com o motivo) |
| `erro_socket` | receptores | erro de socket na recepção |
| `pausa_inicio`/`pausa_fim` | `S` | janela de falha dos testes T3, T4 e T5 |
| `interrupcao` | qualquer | término ordenado por sinal |
| `encerramento` | todos | fim da execução, com o motivo |

## Campos de uma linha de log

```
execucao  horario  no  acao  origem  sequencia  remetente  proximo  ttl
temperatura_c  motivo  destino  erro
```

`horario` é o horário local em ISO 8601 **com microssegundos**. A resolução de
microssegundos não é capricho: em loopback um salto completo leva menos de um
milissegundo e, com precisão de milissegundos, eventos de nós diferentes
empatavam e a reconstrução do percurso perdia a ordem causal.

## Reconstrução do percurso

`python scripts/percurso.py --teste T2 --sequencia 5` filtra o identificador
`(S, 5)` em todos os logs da execução, ordena por horário e imprime a linha do
tempo. O caminho observado é montado a partir das arestas deduzidas dos eventos
`recepcao` (remetente do salto → nó que recebeu) e `encaminhamento` (nó →
próximo), o que mostra os dois ramos quando os dois caminhos estão ativos:
`S → R1 → R2 → C  |  S → R3 → R4 → C`.
