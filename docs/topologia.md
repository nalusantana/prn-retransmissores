# Topologia da PRN

Documento de apoio: desenho da rede, tabela de vizinhança, os dois caminhos e o
que acontece quando cada nó cai. A fonte de verdade é
[`src/prn_rede/config.py`](../src/prn_rede/config.py).

## Desenho

```
                    caminho superior (3 saltos)
                ┌──────────────────────────────────┐
                │                                  │
   ┌────────┐   1    ┌────────┐   2    ┌────────┐  3   ┌────────┐
   │   S    │───────►│   R1   │───────►│   R2   │─────►│        │
   │ sensor │        │ 9102   │        │ 9103   │      │        │
   │ 9101   │        └────────┘        └────────┘      │   C    │
   │        │                                          │coletor │
   │        │        ┌────────┐        ┌────────┐      │ 9106   │
   │        │───────►│   R3   │───────►│   R4   │─────►│        │
   └────────┘   1    │ 9104   │   2    │ 9105   │  3   └────────┘
                │    └────────┘        └────────┘      │
                └──────────────────────────────────────┘
                    caminho inferior (3 saltos)
```

Um **salto** é o envio de um nó para o próximo. Cada caminho completo tem três
saltos: sensor → primeiro retransmissor → segundo retransmissor → coletor.

## Vizinhança e portas

| Nó | Porta | Recebe de | Envia para | Responsabilidade |
|---|---|---|---|---|
| `S` | 9101 | — | `R1`, `R3` | criar um pacote e enviar uma cópia por caminho |
| `R1` | 9102 | `S` | `R2` | encaminhar a primeira cópia válida |
| `R2` | 9103 | `R1` | `C` | entregar a cópia do caminho superior |
| `R3` | 9104 | `S` | `R4` | encaminhar a primeira cópia válida |
| `R4` | 9105 | `R3` | `C` | entregar a cópia do caminho inferior |
| `C` | 9106 | `R2`, `R4` | — | salvar cada leitura uma vez e registrar duplicatas |

- Uma porta UDP fixa por nó, usada tanto para envio quanto para recepção.
- Origem e destino do pacote permanecem `S` e `C` em todos os saltos; o
  remetente de cada salto é identificado pelo **endereço e porta de origem** do
  datagrama.
- Cada nó envia somente aos destinatários da tabela e aceita pacotes somente dos
  remetentes previstos. A lista de remetentes aceitos é derivada da vizinhança,
  o que impede as duas tabelas de divergirem.

## Os dois caminhos

| Caminho | Saltos | Nós |
|---|---|---|
| superior | 3 | `S → R1 → R2 → C` |
| inferior | 3 | `S → R3 → R4 → C` |

Os caminhos não compartilham nenhum retransmissor: uma cópia de cada leitura
percorre o caminho superior e a outra percorre o caminho inferior. É isso que
permite ao coletor reconhecer a segunda cópia como duplicata — mesmo
`(origem, sequencia)`, mesmo valor de temperatura, caminho diferente.

## Exemplo de três saltos

Leitura 42, temperatura 27,4 °C:

| Etapa | Caminho superior | Caminho inferior | TTL recebido |
|---|---|---|---|
| 1 | `S → R1` | `S → R3` | 2 |
| 2 | `R1 → R2` | `R3 → R4` | 1 |
| 3 | `R2 → C` | `R4 → C` | 0 |

O coletor registra a primeira cópia que chega e, quando a outra chega, registra
uma duplicata. A ordem de chegada depende do escalonamento do sistema
operacional e pode variar entre execuções.

## Falhas e redundância

| Falha | Efeito nos caminhos | O que o coletor recebe |
|---|---|---|
| `R1` desligado | caminho superior interrompido no primeiro salto | todas as leituras, pelo caminho inferior |
| `R2` desligado | caminho superior interrompido no último salto | todas as leituras, pelo caminho inferior |
| `R3` desligado | caminho inferior interrompido no primeiro salto | todas as leituras, pelo caminho superior |
| `R4` desligado | caminho inferior interrompido no último salto | todas as leituras, pelo caminho superior |
| `R2` e `R4` desligados | os dois caminhos interrompidos no último salto | nada a partir da interrupção |
| `S` desligado | nenhuma leitura é gerada | nada |

O sensor continua enviando pelos dois caminhos mesmo quando um retransmissor
está desligado. A continuidade da entrega vem do caminho que permanece
disponível, e não de descoberta de rota: a configuração dos vizinhos é fixa.

Uma falha isolada em qualquer um dos quatro retransmissores preserva a entrega;
só a queda dos dois segundos retransmissores (`R2` e `R4`) interrompe o fluxo
até o coletor, porque ambos são os únicos nós que falam com `C`.

## Tráfego gerado

Cada leitura custa **2 envios do sensor** (uma cópia por caminho) e, sem perdas,
**4 encaminhamentos** (um em cada retransmissor). Para 10 leituras, o total é
20 + 40 = **60 envios** na rede — o valor que a seção 10 do enunciado manda
conferir no teste T2.

A redundância dobra o tráfego na origem (2 cópias por leitura) e o mantém em
crescimento linear no número de caminhos ativos. É o preço de entregar mesmo com
um caminho interrompido.
