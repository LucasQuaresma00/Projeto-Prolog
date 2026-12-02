# 06 — `prolog/otimizacao.pl` — Minimização de custo e diagnóstico

## 1. Objetivo

Duas responsabilidades:

1. **Otimizar:** achar a programação de **menor custo** respeitando as restrições (`otimiza_clp/5`).
2. **Diagnosticar:** quando **não existe** solução, explicar **por quê** e **o que relaxar** (`diagnostico/4`).

**Onde fica:** `prolog/otimizacao.pl` (90 linhas).

## 2. Conceitos necessários

- **Branch & bound:** técnica de busca que descarta ramos que já não podem superar a melhor solução encontrada.
- **Tabela de custos por início + `element/3`:** para cada tarefa, pré-calculamos `custo(início)` para todos os inícios possíveis e dizemos ao solver "o custo desta tarefa é o `S - Lo + 1`-ésimo elemento da tabela". Assim o custo vira uma **variável CLP(FD)** ligada a `S`.

## 3. Código comentado — Otimização

### 3.1 Custo como variável

```prolog
custo_vars([T|Ts], [t(_,S,_)|Vs], [C|Cs]) :-
    T = tarefa(_, _, D, Lo, Hi),
    Max is Hi - D,
    findall(Ci, ( between(Lo, Max, Sx), custo_inicio(T, Sx, Ci) ), Tab),
    Idx #= S - Lo + 1,
    element(Idx, Tab, C),
    custo_vars(Ts, Vs, Cs).
```

Exemplo (máquina de lavar, janela 16..44, D=4 → inícios 16..40, tabela de 25 custos). Se `S = 16`, então `Idx = 1` e `C` = custo do slot 16.

### 3.2 Modelo completo

```prolog
modelo_custo(Ts, L, Pares, Ss, Custo) :-
    restricoes(Ts, L, Pares, Vs, Ss),
    custo_vars(Ts, Vs, Cs),
    sum(Cs, #=, Custo).
```

`Custo` é a soma dos custos individuais (variável CLP(FD)).

### 3.3 As duas fases

```prolog
otimiza_clp(Ts, L, Pares, Prog, Custo) :-
    modelo_custo(Ts, L, Pares, S1, C1),
    once(labeling([ff, min(C1)], S1)),          % FASE 1: acha o custo ótimo
    Custo = C1,
    modelo_custo(Ts, L, Pares, S2, C2),         % FASE 2: reconstrói o modelo
    C2 #= Custo,                                %         fixa o custo ótimo
    once(labeling([leftmost, up], S2)),         %         menor início lexicográfico
    maplist(prog_item, Ts, S2, Prog).
```

**Fase 1** — `labeling([ff, min(C1)], S1)`:
- `ff` (*first-fail*): rotula primeiro a variável com menor domínio (poda cedo).
- `min(C1)`: procura soluções em ordem de custo crescente (branch & bound). A **primeira** que aparece já é ótima (`once/1`).

**Fase 2** — por que repetir?
Pode haver várias soluções com o mesmo custo mínimo. Para o resultado ser **reprodutível**, reconstruímos o modelo, **fixamos** `C2 = Custo` e rotulamos com `[leftmost, up]`: variáveis na ordem da lista (que é a ordem por `Id`) e valores crescentes. O resultado é a solução **lexicograficamente menor** entre as ótimas.

> Sem a fase 2, o `ff` poderia escolher outra solução de mesmo custo conforme a ordem interna do solver.

> **Falha, não erro:** `otimiza_clp/5` **falha** quando o problema é infactível (as falhas vêm de `restricoes/5`, ver `05_PROLOG_restricoes.md`, seção 3.5). É `resolve/5` em `main.pl` que captura a falha (`-> R = ok(...) ; R = infactivel`) e aciona `resposta_infactivel/5` → `diagnostico/4`.

### 3.4 Factibilidade

```prolog
factivel(Ts, L, Pares) :-
    \+ \+ ( restricoes(Ts, L, Pares, _, Ss), once(labeling([ff], Ss)) ).
```

`\+ \+` (dupla negação) é um truque: testa se existe solução **sem deixar efeitos colaterais** (bindings). Usado pelo diagnóstico.

## 4. Código comentado — Diagnóstico de infactibilidade

```prolog
diagnostico(Ts, L, Pares, diag(Diretas, Relax, Nucleo)) :-
    findall(M, causa_direta(Ts, L, M), Diretas),
    findall(R, relaxamento(Ts, L, Pares, R), Relax),
    nucleo_minimo(Ts, L, Pares, Nucleo).
```

### 4.1 Causas diretas (verificações simples)

| Termo | Quando |
|---|---|
| `carga_fixa_excede_limite(L)` | limite efetivo `L < 0` |
| `janela_menor_que_duracao(Id, D, J)` | `Hi − Lo < D` |
| `potencia_individual_excede_limite(Id, P, L)` | `P > L` |

### 4.2 Relaxamentos ("o que mudaria o resultado")

```prolog
relaxamento(Ts, L, Pares, relaxar(limite_potencia))      :- L \== sem_limite, factivel(Ts, sem_limite, Pares).
relaxamento(Ts, L, Pares, relaxar(incompatibilidades))   :- Pares \== [], factivel(Ts, L, []).
relaxamento(Ts, L, Pares, remover(Id))                   :- member(tarefa(Id,...), Ts),
                                                            exclude(mesmo_id(Id), Ts, Resto),
                                                            factivel(Resto, L, Pares).
```

Cada um **testa de verdade** (re-roda a busca) se o problema se tornaria factível:
- sem o limite de potência?
- sem as incompatibilidades?
- retirando este aparelho?

### 4.3 Núcleo mínimo (conflito minimal)

```prolog
reduz([], Core, _, _, Core).
reduz([T|Ts], Core, L, Pares, Out) :-
    append(Core, Ts, Resto),
    (   factivel(Resto, L, Pares)
    ->  reduz(Ts, [T|Core], L, Pares, Out)   % sem T fica factível: T é NECESSÁRIO no conflito
    ;   reduz(Ts, Core, L, Pares, Out)       % T é dispensável
    ).
```

**Filtro por deleção:** para cada tarefa `T`, tira-se `T` e testa-se de novo. Se o problema vira factível, `T` **faz parte** do conflito; senão `T` é descartável. O invariante é: `Core ∪ Pendentes` continua infactível.

> **Importante (honestidade técnica):** o resultado é **minimal por inclusão** (nenhum subconjunto próprio é infactível), **não necessariamente o menor** conjunto possível. O CLI e a interface antiga (`app_legado.py`) dizem isso explicitamente ("minimal por inclusão"); a interface atual (`app.py`) mostra o conjunto sem esse aviso.

> **O núcleo pode vir vazio:** quando a causa é **carga fixa > limite** (limite efetivo negativo), `factivel/3` falha para qualquer subconjunto de tarefas (inclusive `[]`, pois `posta_potencia/2` exige `L >= 0`). Então `reduz/5` nunca marca ninguém como necessário e `conflito_minimal` sai `[]`; a explicação está só em `causas_diretas` (`carga_fixa_excede_limite`) e em `relaxar(limite_potencia)` (teste `carga_fixa_maior_que_limite`).

> **Ordem do núcleo:** `reduz/5` empilha os necessários à frente (`[T|Core]`), então o núcleo sai na ordem **inversa** da lista de tarefas (por isso `Chuveiro` aparece antes de `Ar-condicionado` no exemplo abaixo).

## 5. Exemplo real de infactibilidade

Cenário: limite 6000 W, geladeira 150 W (efetivo 5850 W), máquina de lavar 1000 W (sem relação com o conflito), **chuveiro 5500 W e ar-condicionado 2000 W**, ambos com janela única 19:00–21:00 (a duração do ar é 2 h = a janela toda, então ele **precisa** rodar 19:00–21:00; o chuveiro também cai dentro dessa janela):

```json
{
  "status": "infactivel",
  "mensagem": "Nao existe programacao que satisfaca todas as restricoes.",
  "causas_diretas": [],
  "conflito_minimal": ["Chuveiro (chuveiro)", "Ar-condicionado (ar_condicionado)"],
  "relaxamentos_que_resolvem": [
    "Aumentar o limite de potencia simultanea tornaria o problema factivel.",
    "Retirar Ar-condicionado (ar_condicionado) do planejamento tornaria o problema factivel.",
    "Retirar Chuveiro (chuveiro) do planejamento tornaria o problema factivel."
  ],
  "estatisticas": { "motor": "clpfd", "inferencias": 61915, "tempo_ms": 5, "tarefas": 3 }
}
```

(Os textos saem **sem acentos**, exatamente como acima. O campo `estatisticas` existe sempre; os valores de inferências e tempo variam. O esquema completo está em `09_PROLOG_main.md`, seção 3.6.)

Leitura: não há causa isolada (`causas_diretas` vazia); o problema é a **combinação** chuveiro + ar (5500 + 2000 = 7500 W > 5850 W). Aumentar o limite ou retirar qualquer um dos dois resolve.

## 6. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| Nenhuma tarefa programável | `otimiza_clp` retorna `Prog = []`, custo 0 (`sem_tarefas_programaveis`) |
| Várias soluções de mesmo custo | escolhe a lexicograficamente menor (`determinismo`) |
| Bandeira aumenta o preço | mesma programação, custo maior (`bandeira_nao_muda_horarios`) |
| Convencional (preço constante) | todas as programações válidas custam o mesmo; escolhe a lexicograficamente menor |

## 7. Testes que cobrem

`caso_minimo_conhecido`, `exemplo_de_referencia`, `pura_e_clpfd_equivalentes` (5 limites), `determinismo`, `infactibilidade` (todos), e os 48 testes do oráculo em Python.

## 8. Como alterar

- **Trocar o objetivo** (ex.: minimizar pico de potência): altere `modelo_custo/5` (a expressão de `Custo`) e/ou as opções do `labeling`.
- **Limitar o tempo de busca:** use `call_with_time_limit/2` em `executa/2` (hoje o limite é aplicado pelo Python: `timeout=60`).
