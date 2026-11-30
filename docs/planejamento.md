# Planejamento

Registro da etapa **Planejamento** da seção 12 do enunciado: definir portas,
vizinhos, campos e divisão de tarefas — antes de escrever código. O que está
aqui foi a decisão tomada; o efeito no código aparece em
[`src/prn_rede/config.py`](../src/prn_rede/config.py), e as regras em detalhe
estão em [`protocolo.md`](protocolo.md) e [`topologia.md`](topologia.md).

## 1 Escopo

Transportar leituras fictícias de temperatura de um sensor `S` até um coletor
`C`, passando por dois retransmissores em cada caminho, com dois caminhos ativos,
controle de duplicatas e limite de saltos. Emulação de Packet Radio Network em
Python com sockets UDP: seis processos na mesma máquina, uma porta por nó, e a
conectividade permitida definida por uma tabela de vizinhos.

## 2 Portas

| Nó | Porta | Papel |
|---|---|---|
| `S` | 9101 | sensor: gera e envia uma cópia por caminho |
| `R1` | 9102 | retransmissor do caminho superior |
| `R2` | 9103 | retransmissor do caminho superior (último salto) |
| `R3` | 9104 | retransmissor do caminho inferior |
| `R4` | 9105 | retransmissor do caminho inferior (último salto) |
| `C` | 9106 | coletor |

Decisões:

- faixa contígua de seis portas, na mesma ordem em que os nós aparecem na
  topologia, para conferir rapidamente com `netstat` durante a demonstração;
- a **mesma porta** serve para envio e recepção, como pede o enunciado — é o que
  permite identificar o remetente do salto pelo endereço e porta de origem;
- endereço `127.0.0.1`: a emulação não usa rádio, todos os processos ficam na
  mesma máquina;
- `PRN_PORTA_BASE` desloca a faixa inteira, o que permite rodar a bateria e a
  suíte de testes ao mesmo tempo (os testes usam 19101–19106).

## 3 Vizinhança

| Nó | Recebe de | Envia para |
|---|---|---|
| `S` | — | `R1`, `R3` |
| `R1` | `S` | `R2` |
| `R2` | `R1` | `C` |
| `R3` | `S` | `R4` |
| `R4` | `R3` | `C` |
| `C` | `R2`, `R4` | — |

Decisões:

- a vizinhança é **fixa** e vive em um único dicionário (`VIZINHOS`); não há
  descoberta de rotas nem reconfiguração quando um nó cai — a tolerância a falhas
  vem da redundância de caminhos;
- a lista de **remetentes aceitos** é derivada da vizinhança por compreensão de
  dicionário (`REMETENTES`), nunca digitada à mão: as duas tabelas não podem
  divergir;
- os caminhos são disjuntos (nenhum retransmissor pertence aos dois), o que
  garante que as duas cópias de uma leitura sempre percorram nós diferentes;
- o coletor não envia para ninguém, mas mantém a porta aberta e recebe de dois
  nós distintos.

## 4 Campos do pacote

| Campo | Tipo | Regra |
|---|---|---|
| `origem` | texto | sempre `S` |
| `destino` | texto | sempre `C` |
| `sequencia` | inteiro | ≥ 1, começa em 1 e cresce a cada leitura |
| `ttl` | inteiro | ≥ 0; 3 no sensor, 2 na cópia enviada |
| `temperatura_c` | número | uma casa decimal, entre 24,0 °C e 32,0 °C |

Decisões:

- **JSON** como formato: legível no log e na demonstração, e serialização da
  biblioteca padrão (o projeto não tem dependência externa);
- **sem campo de caminho nem de salto**: o caminho é reconstruído depois, a
  partir dos logs de cada nó (ver `scripts/percurso.py`);
- **`(origem, sequencia)` como identidade** da leitura: é o que permite ao
  coletor reconhecer a segunda cópia como duplicata e ao retransmissor descartar
  repetição;
- a temperatura é gerada com semente fixa, para que a mesma sequência de leituras
  se repita em qualquer máquina.

## 5 Parâmetros de execução

| Parâmetro | Valor | Origem |
|---|---|---|
| intervalo entre leituras | 2 s | enunciado |
| TTL inicial no sensor | 3 | enunciado |
| TTL da cópia enviada | 2 | enunciado |
| tempo máximo para as duas cópias | 1 s de espera do trânsito | decisão da equipe |
| pausa durante o teste | 12 s depois da leitura 10 | decisão da equipe |
| dreno antes de encerrar os receptores | 5 s | enunciado ("pelo menos cinco segundos") |
| duração de segurança dos receptores | 900 s | decisão da equipe (evita processo órfão) |
| semente da temperatura | 42 | decisão da equipe (reprodutibilidade) |

## 6 Estrutura de arquivos de uma execução

```
data/raw/<TESTE>/<AAAAmmdd-HHMMSS>/
├── logs/<no>.jsonl     # um evento JSON por linha, por nó
├── console/<no>.out    # o que cada processo imprimiu no terminal
├── entregas.csv        # só o coletor: uma linha por leitura única
└── execucao.json       # parâmetros, portas, vizinhança, interrupções, versões
```

Cada teste começa com processos e conjuntos de identificadores reiniciados, em
pasta própria, e a sequência recomeça em 1.

## 7 Divisão de tarefas

| Integrante | Frente | Entregas |
|---|---|---|
| Ana Luiza Maconi | simulação | programa dos seis papéis, TTL e validação, controle de duplicatas, orquestração dos testes, consolidação dos resultados, repositório e demonstração ao vivo |
| Bruna Borges da Silva | documentação | relatório técnico (usando os números de `data/processed/`), apoio na apresentação |

Os dois integram a mesma rede na apresentação: o enunciado pede que cada
integrante saiba executar os testes e explicar o código, então a divisão acima é
de responsabilidade principal, não de exclusividade.

## 8 Etapas

| Etapa | O que foi definido | Situação |
|---|---|---|
| Planejamento | portas, vizinhos, campos, parâmetros e divisão de tarefas (este documento) | concluído |
| Protótipo | caminho de três saltos `S → R1 → R2 → C`, conferido nos logs (T1 e teste de integração) | concluído |
| Validação | segundo caminho, deduplicação, TTL, validação de remetente e bateria T1–T7 | concluído |
| Entrega | repositório publicado e demonstração em 03/12/2026 | pendente |

## 9 Decisões técnicas e justificativa

| Decisão | Por quê |
|---|---|
| UDP sem ACK nem retransmissão automática | o cenário básico do enunciado não exige confirmação; a confiabilidade vem dos dois caminhos |
| Registrar tentativa, aceite e erro de envio separadamente | um envio aceito pelo socket não comprova a chegada ao próximo nó |
| Marcar o identificador como encaminhado só após o aceite do socket | uma falha de envio não pode consumir a única chance de encaminhar a leitura |
| Checar duplicata antes do TTL | uma repetição do mesmo pacote nunca deve gerar um segundo encaminhamento |
| Um programa só, com `--no` escolhendo o papel | atende ao "único programa configurável" e evita seis códigos parecidos |
| Horário com microssegundos e desempate por TTL | em loopback um salto leva menos de um milissegundo; sem isso a reconstrução do percurso perde a ordem causal |
| Pacote Python chamado `prn_rede` | `PRN` é nome de dispositivo reservado no Windows e o Git não abre arquivos nessa pasta |

## 10 Riscos e mitigação

| Risco | Mitigação |
|---|---|
| porta ocupada por outro processo | `PRN_PORTA_BASE` desloca a faixa; o nó falha com mensagem clara |
| nó que não sobe durante um teste | o orquestrador espera o evento `pronto` e aborta o cenário com mensagem explícita |
| processo órfão ao fim do teste | duração de segurança de 900 s nos receptores e encerramento explícito no orquestrador |
| envio aceito interpretado como entrega | logs separam `envio_aceito` de `recepcao`; o relatório e a apresentação usam essa distinção |
| resultado diferente entre execuções | semente fixa e comparação esperado × observado na consolidação |
| perda de evidência do desenvolvimento | logs, CSVs e `execucao.json` de cada teste versionados no repositório |
