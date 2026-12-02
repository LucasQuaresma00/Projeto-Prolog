# 24 — Estudo guiado do motor Prolog: calculando à mão e comparando com o motor

> **Objetivo:** pegar aparelhos reais do projeto, aplicar **as mesmas fórmulas do Prolog** com os dados definidos, calcular **à mão**, comparar com o resultado do motor e ver **o que muda quando cada parâmetro muda**.
> **Como usar:** leia na ordem; a cada passo, **faça a conta no papel antes de olhar o resultado**. Todos os números abaixo foram gerados rodando o motor e conferidos por um cálculo independente.

**Arquivos de apoio (pasta `estudo/`):**

| Arquivo | Para quê |
|---|---|
| `estudo/cenario_demo.json` | o cenário deste estudo (copie e altere para experimentar) |
| `estudo/estudo.pl` | roteiro que **mostra cada etapa interna** do motor, passo a passo |

```bash
cd energia
swipl -q -s estudo/estudo.pl
?- carregar('estudo/cenario_demo.json').
?- passo(1).   ?- passo(2).   ...   ?- passo(8).      % um passo de cada vez
?- tudo.                                              % os 8 passos
?- custos(ar_condicionado).                           % custo em cada horário de início
?- quanto(ar_condicionado, 30, R).                    % R$ de UM horário (slot 30 = 15:00)
```

---

## 0. O cenário do estudo

Dados **reais** do projeto (residência de demonstração, Equatorial PA, **Tarifa Branca**, dia útil, **bandeira verde**, novembro/2026):

### 0.1 Tarifas (ANEEL, REH 3.608/2026) e horários

| Posto | R$/kWh (TE+TUSD) | Horário (relógio da Equatorial PA, aproximado) |
|---|---|---|
| Fora ponta | **0,84514** | todo o resto do dia |
| Intermediário | **1,41108** | 14:00 – 15:30 |
| Ponta | **2,18303** | 15:30 – 18:00 |

Bandeira verde: adicional **0**. Limite de potência da casa: **8000 W**.

### 0.2 Aparelhos

| Aparelho | Categoria | Potência | Duração | Janela permitida | Horário habitual |
|---|---|---|---|---|---|
| Geladeira | fixo | **61 W** (44 kWh/mês ÷ 720 h = 61,1 W, arredondado) | 24 h | — | — |
| Máquina de lavar | flexível | **207 W** | 90 min | 08:00 – 22:00 | 16:00 |
| Ar-condicionado | limitado | **1065 W** | 240 min | 15:00 – 23:00 | 16:00 |
| Chuveiro | limitado | **5500 W** | 30 min | 16:00 – 21:00 | 17:00 |

**Pergunta do estudo:** *em que horário ligar cada aparelho para pagar o mínimo, sem passar de 8000 W?* E, depois: *o que acontece se eu mudar bandeira, limite, janela, duração, potência, tarifa ou o dia?*

---

## 1. Passo 1 — Converter tudo para a "linguagem" do motor (inteiros)

O motor só usa **números inteiros**. Quatro conversões (arquivo `fatos.pl` e `regras.pl`):

| Grandeza | Fórmula | Exemplo |
|---|---|---|
| **Preço interno** | `round(R$/kWh × 1.000.000)` | 0,84514 → **845 140** |
| **Slot** (30 min) | `minutos ÷ 30` | 16:00 = 960 min → slot **32** |
| **Duração em slots** | `⌈duração ÷ 30⌉` (arredonda **para cima**) | 90 min → **3**; 240 min → **8**; 30 min → **1** |
| **Janela [Lo, Hi)** | `Lo = ⌈ini ÷ 30⌉`, `Hi = ⌊fim ÷ 30⌋` | 15:00–23:00 → **[30, 46)** |

**Último início possível** = `Hi − D` (a tarefa tem de terminar dentro da janela).

### Aplicando

| Tarefa | D (slots) | Janela [Lo, Hi) | Último início | Nº de opções |
|---|---|---|---|---|
| Ar-condicionado | 240 ÷ 30 = **8** | [30, 46) | 46 − 8 = **38** (19:00) | 38 − 30 + 1 = **9** |
| Chuveiro | 30 ÷ 30 = **1** | [32, 42) | 42 − 1 = **41** (20:30) | **10** |
| Máquina de lavar | 90 ÷ 30 = **3** | [16, 44) | 44 − 3 = **41** (20:30) | **26** |

**Faixas de posto em slots:** intermediário 14:00–15:30 = slots **28..30** (`faixa(intermediario, 28, 31)`), ponta 15:30–18:00 = slots **31..35** (`faixa(ponta, 31, 36)`). O **fim é exclusivo**: o slot 31 (15:30) já é ponta; o slot 36 (18:00) já é fora ponta.

**Resultado do motor** (`passo(2)`):

```
tarefa              P(W)  D(slots)  janela[Lo,Hi)   inicios possiveis
ar_condicionado     1065  8         [30,46)       30..38  (9 opcoes)
chuveiro            5500  1         [32,42)       32..41  (10 opcoes)
maquina_lavar       207   3         [16,44)       16..41  (26 opcoes)
```

✔ Igual à conta à mão.

> **O que muda com o parâmetro?** Duração de 100 min → ⌈100÷30⌉ = **4** slots (= 120 min): o sistema **cobra 120 min**. Por isso "ar 100 min" e "ar 120 min" dão exatamente o mesmo custo (ver §11).

---

## 2. Passo 2 — Preço de cada slot

### 2.1 Fórmula (`posto_slot/2` e `preco_slot/2`)

```
posto(slot) = o posto da faixa que contém o slot; se nenhuma → fora_ponta
              (só vale em Tarifa Branca e dia útil; senão sempre fora_ponta)

preço(slot) = tarifa_base(posto) + adicional_da_bandeira
```

### 2.2 Mapa do dia (48 slots)

```
slot:   0 ................ 27 | 28 29 30 | 31 32 33 34 35 | 36 ................ 47
hora: 00:00 ........... 13:30 |14:00-15:30|  15:30-18:00  | 18:00 ........... 23:30
posto:     FORA PONTA         |INTERMEDIÁR.|     PONTA     |      FORA PONTA
preço:     845.140            | 1.411.080  |   2.183.030   |      845.140
```

Resultado de `passo(3)` (trecho):

```
 27  13:30  fora_ponta        845140   0.8451
 28  14:00  intermediario     1411080  1.4111
 30  15:00  intermediario     1411080  1.4111
 31  15:30  ponta             2183030  2.1830
 35  17:30  ponta             2183030  2.1830
 36  18:00  fora_ponta        845140   0.8451
```

### 2.3 O que muda?

| Mudança | Efeito no preço dos slots |
|---|---|
| **Bandeira amarela** (+0,01885) | **todos** os slots sobem 18 850 (inclusive fora ponta): 845 140 → 863 990 |
| **Tarifa convencional** | **todos** os slots passam a custar 1 043 220 (não há postos) |
| **Fim de semana** | todos os slots viram 845 140 (sem ponta nem intermediário) |
| **Mudar as faixas** | só muda quais slots são caros |

---

## 3. Passo 3 — Custo de uma tarefa começando em um slot

### 3.1 Fórmula (`custo_inicio/3`)

```
custo_interno(tarefa, S) = Σ  P × preço_interno(slot)      para cada slot ocupado S, S+1, …, S+D−1

R$ = custo_interno ÷ 2.000.000.000
```

Por que **2·10⁹**? Um slot dura 0,5 h; 1 W durante 1 slot = 0,0005 kWh; o preço está ×10⁶ → ÷ (10⁶ × 2000).

**Forma "de gente" (equivalente):**

```
energia por slot (kWh) = P ÷ 2000          (P em W, slot de meia hora)
custo (R$) = Σ  (P ÷ 2000) × preço(slot)  [R$/kWh]
```

### 3.2 Exemplo A — Chuveiro (5500 W, 1 slot)

| Início | Slot | Posto | Conta | Resultado |
|---|---|---|---|---|
| 16:00 | 32 | ponta | 5500 × 2 183 030 = 12 006 665 000 → ÷ 2·10⁹ | **R$ 6,0033** |
| 18:00 | 36 | fora ponta | 5500 × 845 140 = 4 648 270 000 → ÷ 2·10⁹ | **R$ 2,3241** |

Em R$/kWh: energia = 5500 ÷ 2000 = **2,75 kWh**; 2,75 × 2,18303 = **6,0033** ✔; 2,75 × 0,84514 = **2,3241** ✔.

**Leitura:** o **mesmo banho** custa **2,6 vezes mais** na ponta (2,18303 ÷ 0,84514 ≈ 2,58).

### 3.3 Exemplo B — Ar-condicionado (1065 W, 8 slots) em **18:00** (tudo fora ponta)

```
energia por slot = 1065 ÷ 2000 = 0,5325 kWh
slots 36..43 são fora ponta  →  8 × 0,5325 = 4,26 kWh
custo = 4,26 × 0,84514 = R$ 3,6003
(interno: 1065 × 8 × 845 140 = 7 200 592 800 → ÷ 2·10⁹ = 3,6003)
```

### 3.4 Exemplo C — Ar-condicionado em **15:00** (atravessa 3 postos)

Slots ocupados: 30 … 37.

| Slots | Posto | Qtd | Preço R$/kWh |
|---|---|---|---|
| 30 | intermediário | 1 | 1,41108 |
| 31–35 | ponta | 5 | 2,18303 |
| 36–37 | fora ponta | 2 | 0,84514 |

```
soma dos preços = 1,41108 + 5 × 2,18303 + 2 × 0,84514
                = 1,41108 + 10,91515 + 1,69028 = 14,01651
custo = 0,5325 × 14,01651 = R$ 7,4638
```

Motor: `quanto(ar_condicionado, 30, R)` → **7,463791575** ✔.

**Leitura:** começar o ar-condicionado às 15:00 em vez de 18:00 custa **R$ 3,86 a mais** (7,46 − 3,60) por dia — por causa de 5 slots na ponta.

### 3.4b Exemplo D — Máquina de lavar (207 W, 3 slots)

```
energia por slot = 207 ÷ 2000 = 0,1035 kWh → 3 slots = 0,3105 kWh
08:00 (tudo fora ponta): 0,3105 × 0,84514 = R$ 0,2624
13:00 (slots 26,27 fora + 28 interm.): 0,1035 × (0,84514×2 + 1,41108) = 0,1035 × 3,10136 = R$ 0,3210
14:30 (slots 29,30 interm. + 31 ponta): 0,1035 × (1,41108×2 + 2,18303) = 0,1035 × 5,00519 = R$ 0,5180
```

Tabela completa gerada pelo motor (`custos(maquina_lavar)`), trecho:

```
 inicio hora     custo interno       R$
  16  08:00       524 831 940    0.2624  <== menor
  25  12:30       524 831 940    0.2624  <== menor
  26  13:00       641 981 520    0.3210       ← conta acima ✔
  29  14:30     1 036 074 330    0.5180       ← conta acima ✔
  31  15:30     1 355 661 630    0.6778       (3 slots de ponta: máximo)
  34  17:00     1 078 718 400    0.5394
  36  18:00       524 831 940    0.2624  <== menor
```

> **Repare:** muitos horários têm **o mesmo custo mínimo** (08:00 … 12:30 e 18:00 … 20:30). Veremos como o motor desempata (§5).

### 3.5 Tabelas de custo (resultado do `passo(4)`)

**Ar-condicionado** (9 opções):

| Início | Custo R$ | | Início | Custo R$ |
|---|---|---|---|---|
| 15:00 | 7,4638 | | 17:30 | 4,3127 |
| 15:30 | 7,1624 | | **18:00** | **3,6003** |
| 16:00 | 6,4500 | | **18:30** | **3,6003** |
| 16:30 | 5,7376 | | **19:00** | **3,6003** |
| 17:00 | 5,0251 | | | |

O custo **cai** quando o início se afasta da ponta (cada slot que sai da ponta troca 2,18 por 0,85) e **estabiliza** quando toda a tarefa está em fora ponta (18:00 em diante).

**Chuveiro** (10 opções): 6,0033 de 16:00 a 17:30 (ponta); **2,3241** de 18:00 a 20:30 (fora ponta).

---

## 4. Passo 4 — Restrições e limite de potência

### 4.1 O modelo (arquivo `restricoes.pl`)

Para cada tarefa *i*: variável `S_i` com domínio `[Lo_i , Hi_i − D_i]` (a **janela**) e:

```
Σ P_i (das tarefas ligadas no slot) + cargas fixas ≤ limite da casa     (em CADA slot)
```

O motor transforma isso em **limite efetivo** para as tarefas:

```
limite efetivo = limite da casa − cargas fixas = 8000 − 61 = 7939 W
```

`passo(5)`:

```
limite da casa = 8000 W   |   cargas fixas = 61 W   |   limite efetivo = 7939 W
ar_condicionado (1065 W) cabe sozinho   chuveiro (5500 W) cabe sozinho   maquina_lavar (207 W) cabe sozinho
```

### 4.2 Verificando um caso crítico: ar e chuveiro às 18:00

```
1065 (ar) + 5500 (chuveiro) = 6565 W ≤ 7939 W   ✔   (pico total com a geladeira: 6626 W ≤ 8000 W)
```

No cenário base **o limite não atrapalha** — o pico é 6626 W. Ele passa a pesar quando o limite fica **abaixo de 6626 W** (veja §11.2).

### 4.3 Como o `cumulative` "enxerga" isso

Imagine cada tarefa como um **retângulo**: largura = duração, altura = potência. O `cumulative` garante que, empilhando os retângulos de qualquer coluna (slot), a altura total não passe do limite efetivo.

```
potência
  7939 ┤- - - - - - - - - - - - - - - - -   ← limite efetivo
  6565 ┤        ┌─────┐  chuveiro (5500) + ar (1065)
  1065 ┤        │░░░░░░░░░░░░░░░░░░░░┐      ar-condicionado
       └────────┴─────┴──────────────┴──► slot
              36 37    ...          43
```

---

## 5. Passo 5 — Otimização: escolher o menor custo (e desempatar)

### 5.1 O problema

Escolher `S_ar ∈ [30,38]`, `S_chuveiro ∈ [32,41]`, `S_lavar ∈ [16,41]` que **minimize**

```
Custo = custo(ar, S_ar) + custo(chuveiro, S_chuveiro) + custo(lavar, S_lavar)
```

sujeito ao limite de potência. Como (neste cenário) as tarefas **não interferem** entre si, o mínimo é a **soma dos mínimos individuais**:

| Tarefa | Mínimo individual | Horários que dão o mínimo |
|---|---|---|
| Ar-condicionado | R$ 3,6003 | 18:00, 18:30, 19:00 |
| Chuveiro | R$ 2,3241 | 18:00 … 20:30 |
| Máquina de lavar | R$ 0,2624 | 08:00 … 12:30 e 18:00 … 20:30 |
| **Total programável** | **R$ 6,1868** | |

```
3,6003 + 2,3241 + 0,2624 = 6,1868
```

### 5.2 Desempate: a solução lexicográfica

Há **vários planos com o mesmo custo mínimo** (3 × 6 × 16 combinações). O motor escolhe sempre **o menor início para cada tarefa, na ordem alfabética dos ids** (`ar_condicionado`, `chuveiro`, `maquina_lavar`):

| Tarefa | Opções ótimas (slots) | Escolhida (menor) |
|---|---|---|
| ar_condicionado | 36, 37, 38 | **36 = 18:00** |
| chuveiro | 36 … 41 | **36 = 18:00** |
| maquina_lavar | 16 … 25, 36 … 41 | **16 = 08:00** |

**Por que isso importa?** Reprodutibilidade: o mesmo cenário **sempre** dá o mesmo plano. (O motor faz isso em duas fases: acha o custo ótimo e depois fixa esse custo e rotula em ordem crescente — ver `06_PROLOG_otimizacao.md`.)

### 5.3 Resultado do motor (`passo(6)`)

```
ar_condicionado   18:00 - 22:00  (1065 W, 8 slots)  custo 3.6003
chuveiro          18:00 - 18:30  (5500 W, 1 slots)  custo 2.3241
maquina_lavar     08:00 - 09:30  (207 W, 3 slots)   custo 0.2624
custo programavel total = 12 373 694 740 (interno) = R$ 6.1868
```

✔ Confere com a soma à mão (6,1868). Em unidade interna: 7 200 592 800 + 4 648 270 000 + 524 831 940 = **12 373 694 740** ✔.

---

## 6. Passo 6 — A carga fixa (geladeira)

A geladeira **não escolhe horário**: fica ligada nos 48 slots.

```
custo_fixo = Σ (P_fixa × preço_interno do slot)   sobre os 48 slots
Soma dos preços = 3 × 1 411 080 (interm.) + 5 × 2 183 030 (ponta) + 40 × 845 140 (fora)
                = 4 233 240 + 10 915 150 + 33 805 600 = 48 953 990
custo interno   = 61 × 48 953 990 = 2 986 193 390  →  ÷ 2·10⁹ = R$ 1,4931
energia fixa    = 61 W × 24 h ÷ 1000 = 1,464 kWh
```

`passo(7)`: `custo fixo ... = 2986193390 (interno) = R$ 1.4931` e `1.464 kWh` ✔.

**Detalhe que explica "ponta 0,1525 kWh":** a geladeira usa 5 slots na ponta: 5 × (61 ÷ 2000) = 5 × 0,0305 = **0,1525 kWh** — mesmo sem nenhum aparelho programável na ponta.

---

## 7. Passo 7 — Totais e consumo por posto

```
Total do dia = programável + fixo = 6,1868 + 1,4931 = R$ 7,6799
```

**kWh por posto** (fórmula: `Σ kWh de cada slot ocupado no posto`, programável + fixo):

| Posto | Programável | Fixo (geladeira) | Total |
|---|---|---|---|
| Ponta | 0 | 5 × 0,0305 = 0,1525 | **0,1525** |
| Intermediário | 0 | 3 × 0,0305 = 0,0915 | **0,0915** |
| Fora ponta | 4,26 + 2,75 + 0,3105 = 7,3205 | 40 × 0,0305 = 1,2200 | **8,5405** |
| **Total** | 7,3205 | 1,4640 | **8,8045** |

`passo(8)`:

```
programavel R$ 6.1868 + fixo R$ 1.4931 = TOTAL R$ 7.6799
kWh em ponta: 0.1525  |  intermediario: 0.0915  |  fora_ponta: 8.5405
```

✔ Tudo confere.

---

## 8. Passo 8 — Programação habitual e economia

O usuário costuma ligar: lavadora 16:00 (slot 32), ar 16:00 (slot 32), chuveiro 17:00 (slot 34). **Quanto isso custaria?** (as tabelas do passo 4 já têm os valores)

| Aparelho | Início habitual | Custo |
|---|---|---|
| Ar-condicionado | 16:00 (slot 32) | 6,4500 |
| Chuveiro | 17:00 (slot 34) | 6,0033 |
| Máquina de lavar | 16:00 (slot 32) | 0,6778 |
| **Habitual** | | **13,1312** |

**Economia** (`economia/4`):

```
Dif      = custo habitual − custo otimizado = 13,1312 − 6,1868 = R$ 6,9443 por dia
percentual = Dif ÷ custo habitual × 100 = 6,9443 ÷ 13,1312 = 52,9 %
```

Motor: `economia.rs = 6.944318045`, `percentual = 52.88 %` ✔.

> **Importante:** a carga fixa é **igual** nas duas situações, por isso entra só no total, não na economia.

### 8.1 Quando a economia **não** é calculada?

O motor só calcula se o horário habitual for **válido** (`viola/2` não acha nenhuma violação):

1. toda tarefa tem horário habitual;
2. cada habitual cabe na sua **janela**;
3. a **potência simultânea** do habitual não passa do limite;
4. não há incompatíveis ao mesmo tempo.

Checando a potência do habitual (pico no slot 34, 17:00):

```
ar (1065) + lavadora (207) + chuveiro (5500) + geladeira (61) = 6833 W
```

- Com limite **8000 W**: 6833 ≤ 8000 → **válido** → economia calculada.
- Com limite **6700 W**: 6833 > 6700 → **inválido** → `economia.rs = null` (mensagem real: "Economia nao calculada: a programacao habitual viola restricoes ou esta incompleta."). O plano ótimo continua o mesmo.

---

## 9. Verificação independente (oráculo)

Para ter certeza de que o motor está certo, repetimos o problema **sem Prolog**, testando **todas** as 9 × 10 × 26 = 2 340 combinações com frações exatas (`fractions.Fraction`):

```
ORÁCULO: custo programável = 6,18684737  | início (36, 36, 16) = (18:00, 18:00, 08:00)
         custo fixo        = 1,493096695
         habitual          = 13,131165415
MOTOR  : prog = 6,1868 | fixo = 1,4931 | habitual = 13,1312  | 18:00, 18:00, 08:00
```

✔ Mesmos horários e mesmos custos. (No projeto isso roda automaticamente em `test_motor_confere_com_oraculo_independente`, 48 cenários.)

---

## 10. Resumo das fórmulas

| # | Fórmula | Onde no código |
|---|---|---|
| 1 | `D = ⌈dur ÷ 30⌉` | `duracao_slots/2` (`regras.pl`) |
| 2 | `Lo = ⌈ini ÷ 30⌉`, `Hi = ⌊fim ÷ 30⌋` | `janela_slots/4` |
| 3 | `último início = Hi − D` | `restricoes.pl` (`cria_vars`) |
| 4 | `preço interno = round(R$/kWh × 10⁶)` | `preco_int/2` (`main.pl`) |
| 5 | `preço(slot) = tarifa(posto) + bandeira` | `preco_slot/2` |
| 6 | `custo_interno = Σ P × preço(slot)` | `custo_inicio/3` |
| 7 | `R$ = custo_interno ÷ 2·10⁹` | `rs/2` |
| 8 | `kWh = P × D ÷ 2000` | `programa_json/3` |
| 9 | `limite efetivo = limite − Σ fixas` | `limite_efetivo/1` |
| 10 | `Σ P simultânea ≤ limite efetivo` | `cumulative/2` |
| 11 | `economia = habitual − ótimo` (se habitual válido) | `economia/4` |
| 12 | `kWh_posto = Σ kWh programável + P_fixa × nº slots do posto ÷ 2000` | `kwh_posto/4` |

---

## 11. Estudo de sensibilidade: o que muda com cada parâmetro

**Base** (para comparar): `ar 18:00 · chuveiro 18:00 · lavadora 08:00` · programável **6,1868** · fixo **1,4931** · total **7,6799** · ponta **0,1525 kWh** · habitual 13,1312 · economia 6,9443.

Cada linha foi obtida **alterando um único parâmetro** em `cenario_demo.json` e rodando o motor.

### 11.1 Bandeira tarifária

| Bandeira | Adicional | Plano | Programável | Fixo | **Total** |
|---|---|---|---|---|---|
| Verde | 0 | igual | 6,1868 | 1,4931 | **7,6799** |
| Amarela | +0,01885 | **igual** | 6,3248 | 1,5207 | **7,8455** |
| Vermelha P2 | +0,07877 | **igual** | 6,7635 | 1,6084 | **8,3719** |

**Por quê?** A bandeira soma o **mesmo valor a todos os slots**; logo não muda **qual** horário é mais barato — só o valor final.
Conferência: kWh total = 7,3205 + 1,464 = 8,7845; × 0,01885 = **0,1656**; 7,6799 + 0,1656 = **7,8455** ✔.

> **Lição:** a bandeira nunca muda o horário recomendado, mas muda o quanto a economia "vale" em reais (o habitual também sobe: 13,1312 → 13,2692).

### 11.2 Limite de potência

Efetivo = limite − 61 W. O pico "natural" (ar + chuveiro às 18:00) é 6565 W (+61 = 6626 W).

| Limite da casa | Efetivo | Plano | Custo total | Habitual válido? |
|---|---|---|---|---|
| 8000 W | 7939 | ar 18:00 · chuv 18:00 | 7,6799 | sim (6833 W) |
| **6700 W** | 6639 | igual (6565 ≤ 6639) | 7,6799 | **não** (6833 > 6700) → sem economia |
| **6600 W** | 6539 | **ar vira 18:30** (6565 > 6539) | 7,6799 | não |
| 5600 W | 5539 | ar 18:30 | 7,6799 | não |
| **5500 W** | 5439 | **INFACTÍVEL** | — | — |
| sem limite | — | igual | 7,6799 | sim |

**Leituras:**

- **6600 W:** ar (1065) + chuveiro (5500) = 6565 > 6539 ⇒ **não podem ficar ligados ao mesmo tempo**. O chuveiro ocupa só o slot 36; o ar passa a começar no slot **37 (18:30)**. **O custo não muda** porque 18:30 também é fora ponta. *Restrição ativa, custo igual.*
- **5500 W:** o chuveiro sozinho (5500 W) **não cabe** em 5500 − 61 = 5439 W ⇒ `potencia_individual_excede_limite` — texto real do motor (sem acentos, com rótulo): "Chuveiro eletrico (chuveiro) consome 5500 W, acima dos 5439 W disponiveis (limite menos cargas fixas)." A geladeira "rouba" 61 W do limite!
- Um limite mais apertado **só aumenta custo** quando força alguém a sair do horário barato. Aqui havia folga de horários fora ponta, então o custo não muda.

### 11.3 Modalidade e tipo de dia

| Caso | Plano | Programável | Fixo | Total | Ponta (kWh) |
|---|---|---|---|---|---|
| **Branca, dia útil** (base) | 18:00 · 18:00 · 08:00 | 6,1868 | 1,4931 | 7,6799 | 0,1525 |
| **Convencional** (1,04322) | **15:00 · 16:00 · 08:00** | 7,6369 | 1,5273 | 9,1642 | 0 |
| **Fim de semana** (branca) | **15:00 · 16:00 · 08:00** | 6,1868 | 1,2373 | 7,4241 | 0 |

**Por quê?**

- **Convencional:** todos os slots custam igual (1,04322). **Qualquer** horário válido dá o mesmo custo (kWh × preço = 7,3205 × 1,04322 = **7,6369**) e o motor devolve a **menor combinação lexicográfica** (início mais cedo da janela: ar 15:00, chuveiro 16:00, lavadora 08:00). A economia é **0** (o horário não importa) — o motor devolve `economia.rs = 0.0` com a mensagem real "Sem economia: a programacao habitual ja tem o menor custo possivel nesta tarifa (ou a tarifa nao diferencia horarios)."
- **Fim de semana:** sem ponta/intermediário, tudo é fora ponta; mesma ideia (início mais cedo). O custo programável é o mesmo da base (**6,1868** = 7,3205 kWh × 0,84514) porque, na base, o motor já tinha achado tudo no fora ponta.
- **Comparação importante:** Convencional (9,1642) **vs** Branca (7,6799) — com este perfil, a Branca é **16 % mais barata** no dia porque o sistema desloca o consumo para fora da ponta.

### 11.4 Janela de horário (preferências do usuário)

| Janela alterada | Plano | Programável | Leitura |
|---|---|---|---|
| (base) chuveiro 16:00–21:00 | chuv 18:00 | 6,1868 | tem opções fora ponta |
| **chuveiro 16:00–18:00** | **chuv 16:00** | **9,8660** | janela só tem ponta ⇒ paga 6,0033 (+3,68) |
| ar 15:00–19:00 | ar **15:00** (único) | 10,0503 | janela só comporta 1 início (8 slots em 8 slots) ⇒ 7,4638 |
| **ar 15:00–18:00** | **INFACTÍVEL** | — | janela de 6 slots < duração de 8 |

**Lição principal:** **janela mais larga = mais chances de economizar**. Um chuveiro com janela só na ponta custa 2,6× mais.

Mensagem do motor no último caso (o motor escreve **sem acentos**; `R` é o rótulo `Nome (id)`): *"Ar-condicionado (ar_condicionado) precisa de 8 intervalos de 30 min, mas a janela permitida tem apenas 6."*

No caso "ar 15:00–19:00", o **habitual** (16:00) deixa de caber: 32 + 8 = 40 > Hi = 38 ⇒ habitual **inválido** ⇒ economia não calculada.

### 11.5 Duração e potência

| Mudança | Plano | Programável | Conta |
|---|---|---|---|
| (base) ar 240 min / 1065 W | 18:00 | 6,1868 | |
| **ar 120 min** | 18:00 | **4,3867** | 1065 × 4 slots: 2,13 kWh × 0,84514 = 1,8002 (era 3,6003) |
| **ar 100 min** | 18:00 | **4,3867** | ⌈100 ÷ 30⌉ = 4 slots ⇒ **igual a 120 min** |
| **ar 360 min (6 h)** | **17:00** | **9,4118** | 12 slots: janela [30,46) ⇒ inícios 30..34; **não cabe todo em fora ponta**: 17:00 tem 2 slots de ponta |
| **ar 1500 W** | 18:00 | 7,6574 | 1500 ÷ 2000 × 8 × 0,84514 = 5,0708 (+2,3241 + 0,2624) |

**Leituras:**

- **Custo é linear na potência e na duração** quando o horário não muda (dobrar a potência dobra o custo do aparelho).
- **Arredondamento da duração:** 100 min vira 120 min. (Se você quiser exatidão, use múltiplos de 30 min.)
- **Duração maior reduz a flexibilidade:** com 6 h o ar **tem** de invadir a ponta (17:00 → 2 slots de ponta), e a economia cai de R$ 6,94 para R$ 5,52.

### 11.6 Horários de ponta (faixas)

| Faixas | Plano | Programável | Ponta (kWh) |
|---|---|---|---|
| Equatorial PA (base): 15:30–18:00 | 18:00 · 18:00 · 08:00 | 6,1868 | 0,1525 |
| **Ponta ampliada 15:30–21:00** | **ar 19:00 · chuv 16:00** · lavar 08:00 | **12,7158** | 5,2155 |
| **Sem faixas** (tudo fora ponta) | 15:00 · 16:00 · 08:00 | 6,1868 | 0 |

**Ponta ampliada:** a janela do chuveiro (16:00–21:00) agora fica **toda** na ponta ⇒ ele paga 6,0033 em qualquer horário; o ar (janela até 23:00, 4 h) só consegue ligar às 19:00 (2 h de ponta + 2 h fora): 0,5325 × (4 × 2,18303 + 4 × 0,84514) = **6,4500**. Total programável: 6,4500 + 6,0033 + 0,2624 = **12,7157** ✔.

> **Lição:** **os horários da ponta mudam bastante o resultado.** Por isso o sistema avisa que os horários da Equatorial são aproximados.

---

## 12. Exercícios para você prever e depois conferir

Altere o JSON, **preveja** o resultado à mão e depois rode `swipl -q -s estudo/estudo.pl` → `carregar(...)`, `passo(6)`.

| # | Pergunta | Dica |
|---|---|---|
| 1 | Qual o custo do chuveiro às 15:30 (slot 31)? | 5500 ÷ 2000 × 2,18303 |
| 2 | Quanto custa a lavadora iniciando às 17:30 (slot 35)? | slots 35 (ponta), 36, 37 (fora) |
| 3 | Com bandeira vermelha P1 (+0,04463), qual o novo custo do chuveiro às 18:00? | 2,75 × (0,84514 + 0,04463) |
| 4 | Qual o menor limite da casa que ainda deixa o sistema factível? | chuveiro 5500 + geladeira 61 |
| 5 | Se o chuveiro tiver 40 min de duração, quantos slots? E o custo às 18:00? | ⌈40 ÷ 30⌉ = 2 slots |
| 6 | Se a geladeira fosse 150 W, o que muda no total? | Σ preços × 150 |
| 7 | Troque o ar para janela 15:00–23:00 e potência 2000 W com limite 6000 W. É factível? | 2000 + 5500 + 61 |

**Respostas:**

1. 2,75 × 2,18303 = **R$ 6,0033**.
2. 0,1035 × (2,18303 + 2 × 0,84514) = 0,1035 × 3,87331 = **R$ 0,4009** (confere a linha 17:30 da tabela do motor).
3. 2,75 × 0,88977 = **R$ 2,4469**.
4. Limite mínimo = **5561 W** (5500 + 61) **se** ninguém mais ligar junto com o chuveiro (com limites menores o chuveiro não cabe).
5. **2 slots**; 2 × 2,75 = 5,5 kWh × 0,84514 = **R$ 4,6483** (uma hora inteira cobrada).
6. fixo = 150 ÷ 2000 × 48,95399 = **R$ 3,6715** (era 1,4931): +2,1784 no total.
7. Ar (2000) + chuveiro (5500) = 7500 > 6000 − 61 = 5939 ⇒ **não podem ficar ligados juntos**; mas, como as janelas são largas, há horários separados ⇒ **factível**. O motor devolve ar **18:30**, chuveiro **18:00**, lavadora 08:00, programável **R$ 9,3477** (ar: 2000 ÷ 2000 × 8 × 0,84514 = 6,7611; + 2,3241 + 0,2624). O ar sai das 18:00 para as 18:30 **sem custo extra**, porque 18:30 também é fora ponta.

---

## 13. Como reproduzir qualquer experimento

```bash
cp estudo/cenario_demo.json estudo/meu_teste.json     # edite o que quiser
swipl -q -s estudo/estudo.pl
?- carregar('estudo/meu_teste.json').
?- passo(6).        % ver o plano
?- passo(8).        % totais
```

Ou, sem o roteiro, direto no motor:

```bash
swipl -q -s prolog/main.pl -g main -t halt < estudo/meu_teste.json | python -m json.tool
```

**Campos que você pode alterar no JSON:** `bandeira_adicional`, `limite_potencia_w` (número ou `null`), `modalidade` (`branca`/`convencional` + `tarifa.convencional`), `dia` (`util`/`fim_semana`), `tarifa.faixas`, e em cada aparelho `potencia_w`, `duracao_min`, `janela_ini_min`, `janela_fim_min`, `habitual_inicio_min`.

---

## 14. O que esse estudo mostra (resumo para levar)

1. O motor é só **soma de potência × preço do slot** + **busca do mínimo** + **verificação de limite**. Cada número pode ser reproduzido à mão.
2. O **horário só importa** quando há **diferença de preço** (Tarifa Branca em dia útil). Em convencional/fim de semana, qualquer horário válido custa o mesmo.
3. **Bandeira muda o valor, não o horário.**
4. **Janela larga** = mais economia; **limite apertado** só custa mais quando força saída do horário barato — ou **inviabiliza** o plano.
5. **Duração** é cobrada em múltiplos de 30 min (arredondada para cima).
6. A **geladeira** consome parte do limite o dia todo e ainda aparece na ponta.
7. **Desempate determinístico:** entre horários de mesmo custo, vence o mais cedo (ordem alfabética dos aparelhos).
