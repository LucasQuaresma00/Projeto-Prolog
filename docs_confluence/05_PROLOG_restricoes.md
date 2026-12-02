# 05 — `prolog/restricoes.pl` — Restrições CLP(FD)

## 1. Objetivo

Traduz o problema para **variáveis e restrições** do CLP(FD). Não escolhe horários (isso é `otimizacao.pl`); apenas diz **o que é permitido**. Depois de postas as restrições, o solver já eliminou muitos valores impossíveis.

**Onde fica:** `prolog/restricoes.pl` (40 linhas).

## 2. Modelo matemático

Para cada tarefa *i*:

- Variável: **S_i** = slot de início.
- Domínio: **S_i ∈ [Lo_i , Hi_i − D_i]** (assim a tarefa inteira cabe na janela).
- Fim: **E_i = S_i + D_i** (exclusivo).

Restrições globais:

1. **Janela** — já embutida no domínio de `S_i` (valores fora da janela são removidos).
2. **Duração contínua** — a tarefa ocupa `[S_i, S_i + D_i)` sem interrupção (por construção).
3. **Potência simultânea** — em qualquer slot, `Σ P_i (tarefas ativas) ≤ Limite` (`cumulative`).
4. **Incompatibilidade** — para pares `(A, B)`: `S_A + D_A ≤ S_B` **ou** `S_B + D_B ≤ S_A` (um termina antes de o outro começar).

## 3. Código comentado

### 3.1 Ponto de entrada

```prolog
restricoes(Ts, Limite, Pares, Vs, Ss) :-
    cria_vars(Ts, Vs, Ss, Tasks),
    posta_potencia(Limite, Tasks),
    posta_incompativeis(Pares, Vs).
```

- Entrada: tarefas `Ts`, limite efetivo `Limite`, pares incompatíveis `Pares`.
- Saída: `Vs` (lista `t(Id, S, D)`), `Ss` (só as variáveis `S`, para rotular).
- **Falha** se a instância for trivialmente impossível (ex.: janela menor que a duração).

### 3.2 Criação das variáveis

```prolog
cria_vars([], [], [], []).
cria_vars([tarefa(Id, P, D, Lo, Hi)|Ts], [t(Id,S,D)|Vs], [S|Ss], [task(S,D,E,P,Id)|Tk]) :-
    Max is Hi - D,
    Lo =< Max,                          % a janela comporta a duração
    S in Lo..Max,
    E #= S + D,
    cria_vars(Ts, Vs, Ss, Tk).
```

Linha a linha:

| Linha | O que faz |
|---|---|
| `Max is Hi - D` | último início possível para a tarefa terminar dentro da janela |
| `Lo =< Max` | se falso, **a cláusula falha** → problema infactível (janela menor que a duração) |
| `S in Lo..Max` | declara o domínio (a "janela" como restrição) |
| `E #= S + D` | fim da tarefa, ligado a `S` |
| `task(S,D,E,P,Id)` | formato exigido por `cumulative/2`: início, duração, fim, "altura" (potência) e identificador |

### 3.3 Potência

```prolog
posta_potencia(sem_limite, _) :- !.
posta_potencia(L, Tasks) :-
    L >= 0,
    forall(member(task(_,_,_,P,_), Tasks), P =< L),
    cumulative(Tasks, [limit(L)]).
```

- Sem limite → nada a postar.
- `L >= 0`: se o limite efetivo for negativo, falha (carga fixa já estoura).
- `forall(... P =< L)`: nenhuma tarefa sozinha pode passar do limite.
- `cumulative(Tasks, [limit(L)])`: restrição global. Imagine um gráfico de barras onde cada tarefa é um retângulo de largura `D` e altura `P`; a **pilha** de retângulos em qualquer coluna nunca pode passar de `L`.

### 3.4 Incompatibilidades

```prolog
posta_incompativeis([A-B|Ps], Vs) :-
    (   memberchk(t(A,SA,DA), Vs), memberchk(t(B,SB,DB), Vs)
    ->  SA + DA #=< SB #\/ SB + DB #=< SA
    ;   true ),
    posta_incompativeis(Ps, Vs).
```

Para cada par, uma **disjunção**: ou A termina antes de B começar, ou B termina antes de A começar. Se um dos dois não existe no dia, ignora (`true`).

### 3.5 Como a falha vira "infactível"

Nem `restricoes/5` nem `otimiza_clp/5` **lançam erro** quando não há solução: elas simplesmente **falham** (um `Lo =< Max` falso em `cria_vars/4`, `L >= 0` ou `P =< L` em `posta_potencia/2`, ou o `labeling` sem solução). Quem trata a falha é `resolve/5` em `main.pl`:

```prolog
resolve(clpfd, Ts, L, Pares, R) :-
    (   otimiza_clp(Ts, L, Pares, Prog, Custo) -> R = ok(Prog, Custo, 0) ; R = infactivel ).
resolve(puro, ...) :- ( melhor_puro(...) -> R = ok(...) ; R = infactivel ).
```

Em `executa/2`, `R = infactivel` leva a `resposta_infactivel/5`, que chama `diagnostico/4` (`otimizacao.pl`) para explicar o porquê. Ou seja: **falhou ⇒ infactível ⇒ diagnóstico**; só exceções (`erro_entrada` ou erro interno) viram `status: "erro"`.

## 4. Exemplo ilustrado

Cenário de referência com limite 7000 W (efetivo 6850 W com a geladeira de 150 W):

```
chuveiro        5500 W, 1 slot,  janela 19:00–21:00 → início possível: slots 38..41
ar-condicionado  900 W, 8 slots, janela 18:00–23:00 → início possível: slots 36..38
maq. lavar      1000 W, 4 slots, janela 08:00–22:00 → início possível: slots 16..40

chuveiro + ar        = 6400 W  ≤ 6850  ✔  podem coexistir
chuveiro + ar + lavar = 7400 W  > 6850  ✘  não podem os três juntos
```

Esse tipo de verificação é feito automaticamente pelo `cumulative`.

## 5. Comportamentos e casos de borda

| Situação | Efeito |
|---|---|
| `Lo > Hi - D` | `cria_vars` falha → resposta infactível (`janela_menor_que_duracao`) |
| Limite efetivo < potência de uma tarefa | `posta_potencia` falha → infactível (`potencia_individual_excede_limite`) |
| Limite efetivo negativo | falha → `carga_fixa_excede_limite` |
| Sem limite | tarefas podem sobrepor totalmente (teste `sem_limite_permite_sobreposicao_total`) |
| Incompatibilidade entre aparelhos | nunca sobrepõem (`incompatibilidade_forcada`, `equivalencia_com_incompatibilidade`) |

## 6. Testes que cobrem

`infactibilidade` (5 testes), `sem_limite_permite_sobreposicao_total`, `equivalencia_com_incompatibilidade`, e a comparação com o oráculo em `test_motor_confere_com_oraculo_independente` (48 execuções: 24 sementes × 2 motores).

## 7. Como alterar

- **Nova restrição (ex.: "máquina de lavar não pode ser depois das 20h")**: basta reduzir a janela (`janela_fim_min`) — não precisa tocar neste arquivo.
- **Nova restrição entre aparelhos (ex.: "A deve terminar antes de B começar")**: acrescente um predicado `posta_precedencia/2` e chame-o em `restricoes/5`.
