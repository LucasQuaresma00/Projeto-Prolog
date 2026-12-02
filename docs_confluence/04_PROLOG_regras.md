# 04 — `prolog/regras.pl` — Tempo, tarifas, custo e validação

## 1. Objetivo

Contém as **regras de domínio**: conversão de tempo em slots, escolha do posto/preço de cada slot, cálculo do custo e **validação** de uma programação (`viola/2`). Não faz busca nem otimização — ela fornece as "definições" que as outras camadas usam.

**Onde fica:** `prolog/regras.pl` (155 linhas).

## 2. Vocabulário de dados deste arquivo

- **Programação (`Prog`)** = lista de termos `inicio(Id, Slot)`. Ex.: `[inicio(maquina_lavar,16), inicio(chuveiro,38)]`.
- **Tarefa** = `tarefa(Id, PotW, DurSlots, JanelaLo, JanelaHiExclusivo)`. Ex.: `tarefa(chuveiro, 5500, 1, 38, 42)`.

## 3. Código comentado

### 3.1 Tempo

```prolog
duracao_slots(DurMin, N) :-
    minutos_por_slot(M),
    N is (DurMin + M - 1) // M.
```

**Divisão inteira com teto** (`//` é divisão inteira): soma `M-1` antes de dividir, o que arredonda **para cima**.

| `DurMin` | cálculo | `N` |
|---|---|---|
| 30 | (30+29)//30 | 1 |
| 31 | (31+29)//30 | 2 |
| 45 | (45+29)//30 | 2 |
| 120 | (120+29)//30 | 4 |

> **Limitação conhecida:** durações abaixo de 30 min também viram 1 slot (15 min → 30 min), o que dobra o custo de um chuveiro de 5500 W por 15 min (2,75 kWh modelados em vez de 1,375 kWh). Ver `03_PROLOG_fatos.md`, seção 5.1.

```prolog
janela_slots(IniMin, FimMin, Lo, Hi) :-
    minutos_por_slot(M), slots_por_dia(Max),
    Lo is (IniMin + M - 1) // M,     % inicio: para cima
    Hi0 is FimMin // M,              % fim: para baixo
    Hi is min(Hi0, Max).
```

A janela só **encolhe**. Ex.: `490..1320` min (08:10–22:00) → `Lo=17`, `Hi=44`.

```prolog
slot_de_minuto(Min, Slot) :- Slot is Min // 30.     % piso

hhmm(Slot, Atom) :- ... % 17 -> '08:30', 48 -> '24:00'
```

```prolog
sobrepoe(S1, D1, S2, D2) :- S1 < S2 + D2, S2 < S1 + D1.
```

Dois intervalos `[S1, S1+D1)` e `[S2, S2+D2)` se sobrepõem se cada um começa antes do fim do outro.

### 3.2 Tarefas

```prolog
tarefa_programavel(tarefa(Id, P, D, Lo, Hi)) :-
    equipamento(Id, _, P, Cat), Cat \== fixo,
    uso(Id, DurMin, IniMin, FimMin, Dias),
    tipo_dia(Dia), memberchk(Dia, Dias),
    duracao_slots(DurMin, D),
    janela_slots(IniMin, FimMin, Lo, Hi).
```

Lê-se: *"existe uma tarefa programável se há um equipamento não-fixo com um `uso` que vale para o tipo de dia atual"*. Equipamento com `dias: ["util"]` **não gera tarefa** em dia de fim de semana (teste `dia_sem_uso_nao_gera_tarefa`).

```prolog
tarefas(Ts) :- findall(T, tarefa_programavel(T), L), sort(L, Ts).
```

`sort/2` ordena por `Id` (ordem canônica) — **base do desempate determinístico**.

### 3.3 Cargas fixas e limite efetivo

```prolog
carga_fixa_total(W) :- findall(P, carga_fixa(_, P), Ps), sum_list(Ps, W).

limite_efetivo(sem_limite) :- \+ limite_potencia(_), !.
limite_efetivo(L) :- limite_potencia(W), carga_fixa_total(F), L is W - F.
```

**Limite efetivo = limite da casa − cargas fixas.** Ex.: 7000 W − 150 W (geladeira) = **6850 W** para as tarefas. Pode ser **negativo** (carga fixa maior que o limite) → problema infactível com causa `carga_fixa_excede_limite`.

### 3.4 Incompatibilidades

```prolog
pares_incompativeis(Ts, Pares) :-
    findall(A-B, ( member(tarefa(A,...), Ts), member(tarefa(B,...), Ts),
                   A @< B, ( incompativel(A,B) ; incompativel(B,A) ) ), L),
    sort(L, Pares).
```

Normaliza os pares para `A-B` com `A @< B` (ordem alfabética) e remove duplicados. Só considera aparelhos **presentes no dia**.

### 3.5 Tarifas e preço de cada slot

```prolog
posto_slot(Slot, Posto) :-
    tipo_dia(Dia),
    (   modalidade(branca), Dia == util,
        faixa(P, Ini, Fim), Slot >= Ini, Slot < Fim
    ->  Posto = P
    ;   Posto = fora_ponta
    ).
```

- Só há ponta/intermediário na **modalidade branca em dia útil**;
- Fora disso (convencional ou fim de semana) → `fora_ponta`;
- Se o slot não cai em nenhuma `faixa/3` → `fora_ponta`.

```prolog
preco_slot(Slot, Preco) :-
    bandeira_adicional(B),
    (   modalidade(convencional)
    ->  tarifa_convencional(Base)
    ;   posto_slot(Slot, Posto), tarifa_branca(Posto, Base)
    ),
    Preco is Base + B.
```

**Preço do slot = tarifa-base (convencional ou do posto) + adicional da bandeira.** Todos em R$/kWh × 10⁶.

```prolog
prepara_precos :-
    retractall(preco_c(_,_)),
    forall(between(0, 47, S), ( preco_slot(S, P), assertz(preco_c(S, P)) )).
```

Calcula o preço dos 48 slots **uma vez** e guarda em `preco_c/2` (cache), evitando recomputar a cada tentativa de busca.

### 3.6 Custo

```prolog
custo_inicio(tarefa(_, P, D, _, _), S, Custo) :-
    Fim is S + D - 1,
    findall(C, ( between(S, Fim, Sl), preco_c(Sl, Pr), C is P * Pr ), Cs),
    sum_list(Cs, Custo).
```

Custo de uma tarefa começando no slot `S` = soma, nos `D` slots ocupados, de `P × preço_do_slot`.

```prolog
custo_fixo(Custo)  % soma W_fixo × preço de TODOS os 48 slots
custo_programacao(Ts, Prog, Custo)  % soma custo_inicio de cada tarefa
```

### 3.6b Predicados auxiliares

| Predicado | O que faz |
|---|---|
| `soma_custo/4` | passo do `foldl` em `custo_programacao/3`: acha `inicio(Id, S)` em `Prog` e soma `custo_inicio/3` ao acumulador |
| `potencia_no_slot/3` | potência (W) dos aparelhos da programação ligados num slot (usado por `viola/2`) |
| `rotulo/2` | `rotulo(Id, R)` → `'Nome (Id)'` (ex.: `Chuveiro (chuveiro)`); se não houver `equipamento/4`, devolve o próprio `Id`. Usado em todas as frases do `explicacao.pl` e em `conflito_minimal` |
| `pad2/2` | completa com zero à esquerda (`7` → `'07'`); auxiliar de `hhmm/2` |

### 3.7 Validação: `viola/2`

`viola(+Prog, -Motivo)` **enumera por backtracking** cada violação. Quatro regras:

| Motivo | Condição |
|---|---|
| `falta_horario(Id)` | há tarefa programável sem `inicio` na programação |
| `fora_da_janela(Id, S, Lo, Hi)` | `S < Lo` ou `S + D > Hi` |
| `potencia_excedida(Slot, W, L)` | em algum slot a soma (tarefas + fixas) passa do limite |
| `simultaneos_incompativeis(A, B)` | par incompatível com intervalos sobrepostos |

```prolog
valida(Prog) :- \+ viola(Prog, _).
```

**Detalhes importantes de `viola/2`:**
- `potencia_excedida` usa o **limite bruto** do usuário (`limite_potencia(L)`), e **soma** a carga fixa (`W is W0 + F`); já o otimizador trabalha com o **limite efetivo** (`limite − fixas`). Por isso `L` na frase "excede o limite de X kW" é o limite da casa, não o efetivo.
- `potencia_no_slot/3` (`potencia_no_slot(+Prog, +Slot, -W)`): soma a potência dos aparelhos de `Prog` ligados naquele slot (sem a carga fixa); é o auxiliar de `potencia_excedida`.

`valida/1` é verdadeiro quando **não existe** nenhuma violação (negação por falha). É usado para decidir se a **programação habitual** do usuário é válida (e, portanto, se dá para calcular economia).

## 4. Exemplo numérico à mão

Cenário de referência (branca, limite 7000 W, ponta 18–21 h = slots 36–41; intermediário slots 34–35 e 42–43). Preços: fora 0,65; interm. 0,95; ponta 1,40 R$/kWh. Chuveiro 5500 W, 30 min (1 slot), no slot 38 (19:00, ponta):

```
custo_inicio = 5500 W × 1.400.000 = 7.700.000.000
R$ = 7.700.000.000 ÷ 2.000.000.000 = 3,85
```

Confere com o JSON real do motor (`custo_rs: 3.85` para o chuveiro).

## 5. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| Fim de semana, branca | todos os slots `fora_ponta` |
| Convencional | todos `fora_ponta` na lógica de posto, mas o **preço** vem de `tarifa_convencional` (igual em todos os slots) |
| Janela termina em 24:00 (1440 min) | `Hi = 48` (não passa do dia) |
| Tarefa termina no último slot | permitido (`termina_no_ultimo_slot_do_dia`) |
| Duração = janela exata | permitido, 1 única opção de início (`janela_exata_da_duracao`) |

## 6. Testes que cobrem (`tests/prolog/test_motor.pl`)

- **tempo:** `duracao_arredonda_para_cima`, `janela_so_encolhe`, `hhmm`.
- **tarifas:** `postos_dia_util`, `fim_de_semana_sem_ponta`, `bandeira_soma_ao_preco`.
- **bordas:** `janela_exata_da_duracao`, `termina_no_ultimo_slot_do_dia`, `duracao_com_arredondamento`, `dia_sem_uso_nao_gera_tarefa`, `sem_tarefas_programaveis`.
- **validação:** `viola_e_valida`.

## 7. Erros comuns / como alterar

- **"Preço negativo/NaN"**: `preco_int/2` em `main.pl` rejeita preços negativos ou não numéricos.
- **Nova regra de validação:** adicione uma cláusula `viola/2`, e uma frase em `motivo_texto/2` (`explicacao.pl`) — senão a violação aparecerá sem tradução.
