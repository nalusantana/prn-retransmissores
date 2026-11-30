# Resultados dos testes T1 a T7

Números extraídos diretamente dos logs JSONL e do `entregas.csv` de cada execução em `data/raw/`, pelo script `scripts/consolidar.py`. Taxa de entrega = 100 × leituras únicas entregues ÷ leituras geradas.

## Tabela 1 — Esperado × observado

| Teste | Cenário | Leituras (esp.) | Leituras (obs.) | Únicas (esp.) | Únicas (obs.) | Duplicatas (esp.) | Duplicatas (obs.) | Taxa de entrega | Situação |
|---|---|---|---|---|---|---|---|---|---|
| T1 | Um caminho | 10 | 10 | 10 | 10 | 0 | 0 | 100,0 % | confere |
| T2 | Dois caminhos | 10 | 10 | 10 | 10 | 10 | 10 | 100,0 % | confere |
| T3 | Falha de R1 | 20 | 20 | 20 | 20 | 10 | 10 | 100,0 % | confere |
| T4 | Falha de R2 | 20 | 20 | 20 | 20 | 10 | 10 | 100,0 % | confere |
| T5 | Dois caminhos interrompidos | 20 | 20 | 10 | 10 | 10 | 10 | 50,0 % | confere |
| T6 | TTL insuficiente | 10 | 10 | 0 | 0 | 0 | 0 | 0,0 % | confere |
| T7 | Pacote repetido | 1 | 1 | 1 | 1 | 0 | 0 | 100,0 % | confere |

## Tabela 2 — Conferência do T2 (seção 10 do enunciado)

| Grandeza | Esperado | Observado |
|---|---|---|
| Leituras geradas pelo sensor | 10 | 10 |
| Leituras únicas salvas em C | 10 | 10 |
| Duplicatas registradas em C | 10 | 10 |
| Encaminhamentos nos quatro retransmissores | 40 | 40 |
| Envios realizados pelo sensor | 20 | 20 |
| Envios aceitos na rede (total) | 60 | 60 |

Os 60 envios da rede se decompõem em 20 do sensor (duas cópias por leitura), 40 dos retransmissores (um por cópia recebida) e nenhum do coletor, que só recebe.

## Tabela 3 — Envios por nó e por teste

| Teste | Nó | Tentativas | Envios aceitos | Encaminhamentos | Entregas | Duplicatas |
|---|---|---|---|---|---|---|
| T1 | S | 20 | 20 | 0 | 0 | 0 |
| T1 | R1 | 10 | 10 | 10 | 0 | 0 |
| T1 | R2 | 10 | 10 | 10 | 0 | 0 |
| T1 | C | 0 | 0 | 0 | 10 | 0 |
| T2 | S | 20 | 20 | 0 | 0 | 0 |
| T2 | R1 | 10 | 10 | 10 | 0 | 0 |
| T2 | R2 | 10 | 10 | 10 | 0 | 0 |
| T2 | R3 | 10 | 10 | 10 | 0 | 0 |
| T2 | R4 | 10 | 10 | 10 | 0 | 0 |
| T2 | C | 0 | 0 | 0 | 10 | 10 |
| T3 | S | 40 | 40 | 0 | 0 | 0 |
| T3 | R1 | 10 | 10 | 10 | 0 | 0 |
| T3 | R2 | 10 | 10 | 10 | 0 | 0 |
| T3 | R3 | 20 | 20 | 20 | 0 | 0 |
| T3 | R4 | 20 | 20 | 20 | 0 | 0 |
| T3 | C | 0 | 0 | 0 | 20 | 10 |
| T4 | S | 40 | 40 | 0 | 0 | 0 |
| T4 | R1 | 20 | 20 | 20 | 0 | 0 |
| T4 | R2 | 10 | 10 | 10 | 0 | 0 |
| T4 | R3 | 20 | 20 | 20 | 0 | 0 |
| T4 | R4 | 20 | 20 | 20 | 0 | 0 |
| T4 | C | 0 | 0 | 0 | 20 | 10 |
| T5 | S | 40 | 40 | 0 | 0 | 0 |
| T5 | R1 | 20 | 20 | 20 | 0 | 0 |
| T5 | R2 | 10 | 10 | 10 | 0 | 0 |
| T5 | R3 | 20 | 20 | 20 | 0 | 0 |
| T5 | R4 | 10 | 10 | 10 | 0 | 0 |
| T5 | C | 0 | 0 | 0 | 10 | 10 |
| T6 | S | 20 | 20 | 0 | 0 | 0 |
| T6 | R1 | 10 | 10 | 10 | 0 | 0 |
| T6 | R2 | 0 | 0 | 0 | 0 | 0 |
| T6 | R3 | 10 | 10 | 10 | 0 | 0 |
| T6 | R4 | 0 | 0 | 0 | 0 | 0 |
| T6 | C | 0 | 0 | 0 | 0 | 0 |
| T7 | S | 2 | 2 | 0 | 0 | 0 |
| T7 | R1 | 1 | 1 | 1 | 0 | 0 |
| T7 | R2 | 1 | 1 | 1 | 0 | 0 |
| T7 | C | 0 | 0 | 0 | 1 | 0 |

## Tabela 4 — Descartes por nó, ação e motivo

| Teste | Nó | Ação | Motivo | Total |
|---|---|---|---|---|
| T6 | R2 | descarte_ttl | limite_de_saltos | 10 |
| T6 | R4 | descarte_ttl | limite_de_saltos | 10 |
| T7 | R1 | descarte_duplicata | identificador_ja_encaminhado | 1 |

## Tabela 5 — Erros de socket na recepção

| Teste | Nó | Motivo | Total |
|---|---|---|---|
| T4 | R1 | destino_inalcancavel | 10 |
| T5 | R1 | destino_inalcancavel | 10 |
| T5 | R3 | destino_inalcancavel | 10 |

O motivo `destino_inalcancavel` é o ICMP "porta inalcançável" que o sistema entrega ao socket quando o próximo nó foi desligado. Ele é a prova de que o envio continuou sendo aceito depois da falha: o que muda é a ausência de `recepcao` no log do destino.

## Percurso da leitura 6 no T2

Reconstrução a partir dos logs dos seis nós: **S -> R1 -> R2 -> C  |  S -> R3 -> R4 -> C**.

| Etapa | Horário | Nó | Ação | Remetente | Próximo | TTL | Temp. (°C) |
|---|---|---|---|---|---|---|---|
| 1 | 19:14:54.702 | S | leitura_gerada | — | — | 3 | 29,4 |
| 2 | 19:14:54.702 | R1 | recepcao | S | — | 2 | 29,4 |
| 3 | 19:14:54.702 | R3 | recepcao | S | — | 2 | 29,4 |
| 4 | 19:14:54.702 | R1 | encaminhamento | S | R2 | 1 | 29,4 |
| 5 | 19:14:54.702 | R2 | recepcao | R1 | — | 1 | 29,4 |
| 6 | 19:14:54.702 | R3 | encaminhamento | S | R4 | 1 | 29,4 |
| 7 | 19:14:54.702 | R4 | recepcao | R3 | — | 1 | 29,4 |
| 8 | 19:14:54.702 | R2 | encaminhamento | R1 | C | 0 | 29,4 |
| 9 | 19:14:54.702 | R4 | encaminhamento | R3 | C | 0 | 29,4 |
| 10 | 19:14:54.703 | C | recepcao | R2 | — | 0 | 29,4 |
| 11 | 19:14:54.703 | C | entrega | R2 | — | 0 | 29,4 |
| 12 | 19:14:54.703 | C | recepcao | R4 | — | 0 | 29,4 |
| 13 | 19:14:54.703 | C | duplicata | R4 | — | 0 | 29,4 |

## Observações

- Um envio aceito pelo socket não comprova a chegada ao próximo nó: nos testes com falha, os envios continuam sendo aceitos para o nó desligado e o que muda é a ausência de `recepcao` no log do destino.
- Nos testes T3, T4 e T5 a pausa do sensor e a interrupção dos nós são registradas no `execucao.json` e no log de cada nó (`interrupcao`).
- A taxa de entrega cai apenas quando os dois caminhos são interrompidos (T5) ou quando o TTL é insuficiente (T6); uma falha isolada é absorvida pelo caminho que permanece.
- Vários eventos de nós diferentes podem cair no mesmo tique do relógio do sistema. Na tabela de percurso o empate é desempatado pelo TTL decrescente (primeiro salto antes do segundo) e pela ordem de registro em cada nó, o que preserva a ordem causal.
- Em T3, T4 e T5 a interrupção é aplicada 1 s depois do início da pausa (espera do trânsito registrada em `execucao.json`), para que as mensagens já enviadas terminem de ser processadas antes da falha.
- Nenhum dos sete cenários gera `descarte_formato` nem `descarte_remetente`: essa evidência vem de `python scripts/injetor.py`, que grava a execução em `data/raw/injecao/` com o motivo de cada descarte conferido no log do nó.
