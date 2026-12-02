# 08 — `prolog/explicacao.pl` — Justificativas em português

## 1. Objetivo

Faz o motor **explicar** suas decisões em linguagem natural:

- `motivo_texto/2` traduz termos (`potencia_excedida(...)`, `relaxar(...)`) em frases;
- `descartadas/3` responde: *"por que o aparelho X não foi para aquele horário mais barato?"*.

**Onde fica:** `prolog/explicacao.pl` (75 linhas).

## 2. `motivo_texto/2` — tradução de motivos

Cada cláusula associa um termo a uma frase.

> **Aviso: os textos do motor saem em ASCII, sem acentos** (`nao`, `ja`, `sao`, `incompativeis`, `factivel`, `disponiveis`, `as`) e com ponto decimal. Isso vale para `causas_diretas`, `relaxamentos_que_resolvem`, `alternativas_descartadas[].motivos` e `habitual.violacoes`. A tabela abaixo mostra as **frases reais**; `R` é o rótulo `Nome (id)` de `rotulo/2` (ex.: `Chuveiro (chuveiro)`).

| Termo | Frase gerada |
|---|---|
| `falta_horario(Id)` | "*R nao possui horario na programacao.*" |
| `fora_da_janela(Id,S,Lo,Hi)` | "*R iniciando as 08:00 ultrapassa a janela permitida (09:00 a 22:00).*" |
| `potencia_excedida(Slot,W,L)` | "*Potencia simultanea de 6.55 kW as 22:30 excede o limite de 6.50 kW.*" |
| `simultaneos_incompativeis(A,B)` | "*A e B sao incompativeis e funcionariam ao mesmo tempo.*" |
| `janela_menor_que_duracao(Id,D,J)` | "*R precisa de 4 intervalos de 30 min, mas a janela permitida tem apenas 2.*" |
| `potencia_individual_excede_limite(Id,P,L)` | "*R consome 5500 W, acima dos 4000 W disponiveis (limite menos cargas fixas).*" |
| `carga_fixa_excede_limite(L)` | "*As cargas fixas (ex.: geladeira) ja excedem o limite de potencia informado (sobra -50 W).*" |
| `relaxar(limite_potencia)` | "*Aumentar o limite de potencia simultanea tornaria o problema factivel.*" |
| `relaxar(incompatibilidades)` | "*Remover as incompatibilidades entre equipamentos tornaria o problema factivel.*" |
| `remover(Id)` | "*Retirar R do planejamento tornaria o problema factivel.*" |

Detalhes de código:

```prolog
kw(W, S) :- X is W / 1000.0, format(atom(S), '~2f kW', [X]).      % 7400 -> '7.40 kW'
rotulo(Id, R)  % (em regras.pl) 'Chuveiro (chuveiro)' = Nome (Id)
```

**Onde cada motivo aparece:** `potencia_excedida` e `simultaneos_incompativeis` aparecem em `alternativas_descartadas` e em `habitual.violacoes`; `falta_horario` e `fora_da_janela` só em `habitual.violacoes` (as alternativas descartadas ficam sempre dentro da janela); `janela_menor_que_duracao`, `potencia_individual_excede_limite` e `carga_fixa_excede_limite` em `causas_diretas`; `relaxar(...)` e `remover(...)` em `relaxamentos_que_resolvem`. Em `habitual.violacoes` **não** se aplica `primeiros_por_tipo/2`: cada slot acima do limite gera uma linha.

`format(atom(T), '...~w...', [Args])` monta a frase; `~w` imprime qualquer termo, `~d` um inteiro, `~2f` um decimal com 2 casas.

## 3. `descartadas/3` — alternativas mais baratas que foram rejeitadas

Para cada tarefa, o sistema olha **todos os horários da janela mais baratos que o escolhido** e explica por que cada um foi rejeitado.

```prolog
descartadas_tarefa(T, Prog, Ds) :-
    T = tarefa(Id, _, Dur, Lo, Hi),
    memberchk(inicio(Id, Sesc), Prog),
    custo_inicio(T, Sesc, Cesc),
    Max is Hi - Dur,
    findall(C-S, ( between(Lo, Max, S), S =\= Sesc,
                   custo_inicio(T, S, C), C < Cesc ), Cand0),
    sort(Cand0, Cand),                  % mais barato primeiro
    take(3, Cand, Top),                 % no máximo 3
    findall(d(Id, S, C, Motivos),
            ( member(C-S, Top),
              substitui(Prog, Id, S, Prog2),                 % troca só este aparelho de horário
              findall(M, viola(Prog2, M), Vs0), sort(Vs0, Vs),
              primeiros_por_tipo(Vs, Vs1),
              maplist(motivo_texto, Vs1, Motivos) ),
            Ds).
```

Passo a passo:

1. Pega o horário escolhido `Sesc` e seu custo.
2. Lista **todos os inícios dentro da janela** com custo **menor**.
3. Ordena do mais barato ao mais caro e fica com os **3** primeiros.
4. Para cada um, **substitui** o horário na programação (`substitui/4`) e **reaproveita `viola/2`** (de `regras.pl`) para descobrir qual regra seria violada.
5. `primeiros_por_tipo/2` mantém **uma** violação de cada tipo (evita repetir "potência excedida" em 8 slots seguidos).

Resultado (no JSON): `alternativas_descartadas: [{equipamento, inicio, custo_rs, motivos:[frases]}]`.

### Exemplo real (gerado rodando o motor)

Cenário: o de referência, mas com **limite de 6500 W** e a janela do chuveiro ampliada para 17:00–23:00. O motor escolheu:

| Aparelho | Início | Fim | Custo |
|---|---|---|---|
| Ar-condicionado | 18:30 | 22:30 | R$ 4,2975 |
| Chuveiro | 22:30 | 23:00 | R$ 1,7875 |
| Máquina de lavar | 08:00 | 10:00 | R$ 1,30 |

E explicou por que **não** pôs o ar-condicionado às 19:00, que seria mais barato (R$ 3,96):

```json
"alternativas_descartadas": [
  { "equipamento": "ar_condicionado",
    "inicio": "19:00",
    "custo_rs": 3.96,
    "motivos": ["Potencia simultanea de 6.55 kW as 22:30 excede o limite de 6.50 kW."] }
]
```

Leitura: com o ar às 19:00 ele iria até 23:00 e, entre 22:30 e 23:00, coincidiria com o chuveiro (5500 W): 5500 + 900 (ar) + 150 (geladeira) = 6550 W, acima dos 6500 W. Começando o ar às 18:30, ele termina às 22:30, exatamente quando o chuveiro começa, e os dois nunca ficam ligados juntos.

> Se o plano escolhido já é o mais barato possível dentro da janela, a lista fica **vazia** (como no cenário de referência com 7000 W).

## 4. Funções auxiliares

```prolog
take(N, Lista, Primeiros)     % primeiros N elementos
substitui(Prog, Id, S, Prog2) % troca inicio(Id,_) por inicio(Id,S)
pt/3                          % mantém a 1ª violação de cada "functor"
```

## 5. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| Horário mais barato **válido** | impossível: o otimizador já o teria escolhido; por isso só aparecem **inválidos** |
| Sem alternativas mais baratas | lista vazia |
| Limitações | no máximo 3 alternativas por tarefa; 1 violação de cada tipo por alternativa |

## 6. Testes que cobrem

`explicacao:descartadas_citam_potencia` (confere que a frase cita a potência quando o limite é o motivo) e os testes de infactibilidade que verificam as frases de `causas_diretas`.

## 7. Como alterar

Para **traduzir para outro idioma** ou mudar o texto, edite apenas as cláusulas `motivo_texto/2`. Para novos motivos, crie a regra em `viola/2` (`regras.pl`) e a frase aqui.
