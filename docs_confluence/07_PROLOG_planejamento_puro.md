# 07 — `prolog/planejamento.pl` — Busca "pura" (generate-and-test com poda)

## 1. Objetivo

Segunda implementação do mesmo problema, **sem CLP(FD)**: usa só recursão, `between/3`, backtracking e negação. Existe por dois motivos:

1. **Didático:** mostra backtracking, recursão e negação por falha em Prolog puro.
2. **Verificação cruzada:** o resultado do motor `clpfd` deve ser **idêntico** ao do `puro` (mesmo plano e mesmo custo) — veja o teste `pura_e_clpfd_equivalentes`. Há **uma divergência conhecida** (ver seção 5).

> É **exponencial** no número de tarefas. Use só com poucos aparelhos. Não há opção na interface Streamlit: o motor `puro` só é escolhido pela CLI (`--motor puro`, em `python/cli.py`) ou pelo campo `"motor": "puro"` do JSON de entrada.
>
> **Nota sobre o nome:** o documento se chama "planejamento_puro", mas o arquivo é `prolog/planejamento.pl` (predicados `programa_puro/4` e `melhor_puro/6`).

**Onde fica:** `prolog/planejamento.pl` (61 linhas).

## 2. Ideia

"Gerar e testar com poda": para cada tarefa, tentar cada início possível; só seguir adiante se o início escolhido **não viola** o que já foi decidido (potência e incompatibilidade). Quando todas as tarefas têm início, temos uma programação válida; o `melhor_puro` enumera todas e guarda a mais barata.

## 3. Código comentado

### 3.1 Geração

```prolog
gera([], _, _, Acc, Acc).
gera([tarefa(Id, P, D, Lo, Hi)|Ts], L, Pares, Acc, Out) :-
    Max is Hi - D,
    between(Lo, Max, S),                       % backtracking sobre horários
    cabe_potencia(L, P, S, D, Acc),
    \+ conflito_par(Id, S, D, Pares, Acc),     % negação: não há conflito
    gera(Ts, L, Pares, [a(Id,S,D,P)|Acc], Out).
```

- `Acc` é o **acumulador** das tarefas já posicionadas (`a(Id,S,D,P)`).
- `between(Lo, Max, S)` gera `S` em ordem crescente. Se mais adiante algo falhar, o Prolog **volta** e tenta o próximo `S` (backtracking).
- A **poda** acontece cedo: se o `S` escolhido já estoura potência ou conflita, a ramificação nem continua.

### 3.2 Checagem de potência

```prolog
cabe_potencia(L, P, S, D, Acc) :-
    L >= 0, P =< L,
    Fim is S + D - 1,
    \+ ( between(S, Fim, Sl), potencia_acc(Acc, Sl, W0), W0 + P > L ).
```

Para cada slot que a nova tarefa ocuparia, soma a potência das já posicionadas (`potencia_acc/3`) e verifica `W0 + P ≤ L`. A negação `\+` lê: *"não existe slot onde estoure"*.

### 3.3 Conflito de incompatíveis

```prolog
conflito_par(Id, S, D, Pares, Acc) :-
    member(a(Id2,S2,D2,_), Acc),
    ( memberchk(Id-Id2, Pares) ; memberchk(Id2-Id, Pares) ),
    sobrepoe(S, D, S2, D2).
```

### 3.4 Melhor solução

```prolog
melhor_puro(Ts, L, Pares, Prog, Custo, N) :-
    Estado = melhor(inf, none, 0),
    (   programa_puro(Ts, L, Pares, P),
        custo_programacao(Ts, P, C),
        arg(3, Estado, N0), N1 is N0 + 1, nb_setarg(3, Estado, N1),   % conta soluções
        arg(1, Estado, B),
        (   B == inf -> true ; C < B ),                               % só atualiza se MELHOR
        nb_setarg(1, Estado, C),
        nb_setarg(2, Estado, P),
        fail                                                          % força backtracking: próxima solução
    ;   true
    ),
    Estado = melhor(Custo, Prog, N),
    Custo \== inf.
```

Pontos-chave:

- `nb_setarg/3` altera um argumento de um termo **de forma não-backtrackable** (sobrevive ao `fail`). É o "acumulador global" da melhor solução.
- `fail` no fim do bloco força o Prolog a gerar **todas** as programações.
- A comparação é `C < B` (**estrito**): em empate, **mantém a primeira**. Como as tarefas estão ordenadas por `Id` e `between` é crescente, a primeira encontrada é a **lexicograficamente menor** — o mesmo desempate do `clpfd`.
- `N` = número de soluções válidas (aparece em `estatisticas.solucoes_validas` quando o motor é `puro`).
- `Custo \== inf`: se nenhuma solução foi encontrada, a regra falha → infactível.

## 4. Exemplo: mesmo resultado nos dois motores

Teste `pura_e_clpfd_equivalentes` roda os dois motores com os limites `null, 8000, 7000, 6900, 6600` e exige:
- mesmo `Prog`, mesmo `Custo` quando factível;
- ambos `infactivel` quando não há solução.

## 5. Comportamentos e casos de borda

| Situação | Comportamento |
|---|---|
| Muitas tarefas | tempo explode; o Python aplica `timeout` (teste `test_timeout_do_motor_puro_em_instancia_grande`) e lança `ErroMotor` |
| Lista vazia de tarefas | `gera([], …)` devolve `Acc=[]`; custo 0 (resposta `ok`, `solucoes_validas: 1`) |
| **Divergência conhecida:** 0 tarefas programáveis **e** carga fixa maior que o limite (limite efetivo negativo) | `clpfd` devolve **`infactivel`** (`posta_potencia` falha em `L >= 0`, `restricoes.pl`), mas `puro` devolve **`ok`** com custo 0, porque `gera([], …)` nunca confere o limite (`cabe_potencia` só roda por tarefa). Reproduzido com geladeira 150 W, limite 100 W e nenhum aparelho programável. Com ao menos uma tarefa, os dois motores concordam (`infactivel`). |
| Limite efetivo `sem_limite` | `cabe_potencia(sem_limite, …)` aceita sempre |

## 6. Testes que cobrem

`pura_e_clpfd_equivalentes`, `equivalencia_com_incompatibilidade`, `tarifa_convencional_nao_gera_economia` (usa `programa_puro` para provar que todas as soluções têm o mesmo custo), `test_motor_confere_com_oraculo_independente[puro]`, `test_timeout_do_motor_puro_em_instancia_grande`.

## 7. Quando usar

- Para **ensinar** ou **auditar** o resultado do `clpfd` em cenários pequenos.
- **Não** usar em produção com muitos aparelhos.
