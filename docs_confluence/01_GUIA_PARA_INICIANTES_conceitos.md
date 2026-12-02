# 01 — Guia para iniciantes: conceitos

> Leia esta página antes das outras. Ela explica, sem pressupor conhecimento prévio, o vocabulário usado em todo o projeto.

---

## 1. Conceitos de energia elétrica

### 1.1 Watt (W), quilowatt (kW) e quilowatt-hora (kWh)

- **Potência (W):** o quanto um aparelho "puxa" da rede **enquanto está ligado**. Um chuveiro de 5500 W puxa 5,5 kW.
- **Energia (kWh):** potência × tempo. É o que a distribuidora cobra.

```
kWh = potência (W) × tempo (h) ÷ 1000
```

Exemplo: chuveiro de 5500 W ligado 30 min (0,5 h) → 5500 × 0,5 ÷ 1000 = **2,75 kWh**.

### 1.2 Tarifa, TE e TUSD

A tarifa (R$/kWh) é a soma de duas partes:

- **TE** — Tarifa de Energia (o custo da energia em si);
- **TUSD** — Tarifa de Uso do Sistema de Distribuição (o custo de levar a energia até você).

No projeto, **preço do kWh = TE + TUSD** (sem impostos). Por isso toda estimativa do sistema é "custo de energia", **não a fatura completa** (impostos como ICMS, PIS/COFINS e taxas de iluminação não entram).

### 1.3 Modalidades tarifárias (residencial B1)

| Modalidade | Como cobra |
|---|---|
| **Convencional** | Um preço único por kWh, o dia todo. |
| **Branca** | Três preços por kWh conforme o horário (postos tarifários). |

### 1.4 Postos tarifários (só na Tarifa Branca)

| Posto | Quando | Preço |
|---|---|---|
| **Ponta** | poucas horas no fim da tarde/noite (depende da distribuidora) | o mais caro |
| **Intermediário** | faixas ao redor da ponta | médio |
| **Fora ponta** | todo o resto do dia | o mais barato |

Em **fins de semana e feriados nacionais** não existe ponta nem intermediário: tudo é fora ponta.

> **Valores reais usados (R$/kWh, TE+TUSD, ANEEL):**
> | Distribuidora | Convencional | Fora ponta | Intermediário | Ponta |
> |---|---|---|---|---|
> | EQUATORIAL PA | 1,04322 | 0,84514 | 1,41108 | 2,18303 |
> | CEEE-D | 1,00431 | 0,84037 | 1,29645 | 1,97025 |

### 1.5 Bandeira tarifária

Um **adicional** em R$/kWh somado ao preço, definido mensalmente pela ANEEL conforme a situação da geração de energia:

| Bandeira | Adicional (R$/kWh) |
|---|---|
| Verde | 0,00000 |
| Amarela | 0,01885 |
| Vermelha patamar 1 | 0,04463 |
| Vermelha patamar 2 | 0,07877 |

A bandeira **não muda os horários escolhidos** (soma o mesmo valor em todos os horários); ela só muda o valor final do custo. Há um teste para isso (`bandeira_nao_muda_horarios`).

### 1.6 Limite de potência

O quanto a residência pode usar **ao mesmo tempo** (ex.: 8000 W). Se ar-condicionado, chuveiro e geladeira ligassem juntos e somassem mais que o limite, o disjuntor desarmaria. O sistema garante que, em **nenhum** intervalo de 30 min, a soma passe do limite.

### 1.7 Carga fixa x programável

| Categoria | Significado | Exemplo | O sistema... |
|---|---|---|---|
| `fixo` | fica ligado o dia todo; não dá para escolher horário | geladeira | apenas **soma** o consumo e **reserva** potência |
| `flexivel` | janela de horário ampla | máquina de lavar | **escolhe** o melhor horário |
| `limitado` | janela de horário restrita | ar-condicionado, chuveiro | **escolhe** o melhor horário dentro da janela curta |

Para equipamentos `fixo` que só têm consumo mensal (geladeira PBE: 44 kWh/mês), usa-se a **potência média**: `kWh/mês × 1000 ÷ (30 × 24)` → 44 × 1000 ÷ 720 = **61,11 W**.

### 1.8 Eficiência (PBE/INMETRO)

O Programa Brasileiro de Etiquetagem classifica aparelhos de **A (mais eficiente) a G**. Geladeiras vão a A+++. Alguns aparelhos (ventilador) não têm classe literal → o sistema mostra **"Sem classe no PBE"** e **nunca inventa** uma classe.

---

## 2. Conceitos de modelagem (como o sistema vê o dia)

### 2.1 Slot de 30 minutos

O dia é dividido em **48 slots** de 30 min:

```
slot  0 = 00:00–00:30
slot  1 = 00:30–01:00
...
slot 16 = 08:00–08:30
slot 38 = 19:00–19:30
slot 47 = 23:30–24:00
```

Conversões úteis:

```
slot = minutos ÷ 30        (ex.: 19:00 = 1140 min → slot 38)
minutos = slot × 30
```

### 2.2 Regras de arredondamento (importantes e conservadoras)

| Situação | Regra | Exemplo |
|---|---|---|
| **Duração** do aparelho | arredonda **para cima** ao múltiplo de 30 min | 31 min → 2 slots (60 min) |
| **Início** da janela | arredonda **para cima** | 08:10 → slot 17 (08:30) |
| **Fim** da janela | arredonda **para baixo** | 22:15 → slot 44 (22:00) |

Ou seja: a janela só pode **encolher**, nunca crescer; e a duração só pode **aumentar**. Assim o plano nunca "invade" horário não permitido nem subestima o consumo.

### 2.3 Inteiros em tudo

O CLP(FD) só trabalha com números **inteiros**. Por isso o motor usa:

| Grandeza | Unidade interna |
|---|---|
| tempo | slot (0–47) |
| potência | W inteiro |
| preço | **micro-reais por kWh** (R$/kWh × 1.000.000) |
| custo | W × preço-interno por slot |

Para voltar a reais: `R$ = custo_interno ÷ 2.000.000.000`.

Prova: 1 W por 1 slot = 0,0005 kWh; × 1e-6 R$/kWh por unidade = 5e-10 R$ → dividir por 2×10⁹.

---

## 3. Conceitos de Prolog e CLP(FD)

### 3.1 Prolog em 5 minutos

Prolog é uma linguagem **declarativa**: você descreve **fatos** e **regras**, e faz **perguntas** (consultas). O interpretador encontra respostas por **busca com retrocesso** (*backtracking*).

```prolog
% FATO: lavadora tem 1000 W
potencia(lavadora, 1000).

% REGRA: é "pesado" quem consome mais de 5000 W
pesado(X) :- potencia(X, P), P > 5000.

% CONSULTA
?- potencia(lavadora, W).     % W = 1000
```

Elementos que aparecem no código:

| Símbolo | Significa |
|---|---|
| `:-` | "se" (a regra vale se o que vem depois for verdade) |
| `,` | "e" |
| `;` | "ou" |
| `\+` | negação por falha ("não é possível provar") |
| `->` | "se … então …" (usado em `( cond -> então ; senão )`) |
| `_` | variável anônima (valor ignorado) |
| `Letra Maiúscula` | variável (ex.: `Id`, `Slot`) |
| `minúscula` | átomo/constante (ex.: `ponta`, `util`) |
| `findall(X, Meta, L)` | coleta em `L` todos os `X` que satisfazem `Meta` |
| `between(A, B, X)` | `X` varia de `A` a `B` (gera por backtracking) |
| `assertz/retractall` | adiciona/remove fatos em tempo de execução |
| `:- dynamic f/N.` | declara que o fato `f` com `N` argumentos pode mudar |

> A notação `nome/N` (ex.: `equipamento/4`) é o **predicado nome com N argumentos**.

### 3.2 O que é CLP(FD)

CLP(FD) = *Constraint Logic Programming over Finite Domains*: em vez de testar valores um a um, você **declara restrições** sobre variáveis inteiras com domínio finito e o solver **poda** valores impossíveis.

```prolog
:- use_module(library(clpfd)).

?- S in 16..40, S + 4 #=< 44.     % S ainda pode ser 16..40
?- X in 1..10, X #> 7, indomain(X). % X = 8 ; 9 ; 10
```

Operadores `#=`, `#=<`, `#\/` (ou) são as versões "de restrição" de `=`, `=<`, `\/`.

Predicados CLP(FD) usados:

| Predicado | O que faz no projeto |
|---|---|
| `S in Lo..Hi` | domínio do início de cada tarefa |
| `cumulative(Tarefas, [limit(L)])` | garante que a soma das potências simultâneas nunca passe de `L` |
| `element(I, Lista, V)` | `V` é o `I`-ésimo da lista (tabela de custos por horário de início) |
| `sum(Lista, #=, Total)` | soma de custos |
| `labeling([...], Vars)` | escolhe valores concretos para as variáveis (a busca em si) |

### 3.3 Escalonamento = o problema que resolvemos

Cada aparelho programável é uma **tarefa** com:
- **início** `S` (variável a descobrir);
- **duração** `D` (slots, fixa);
- **potência** `P` (W, fixa);
- **janela** `[Lo, Hi)` onde precisa caber.

Objetivo: escolher todos os `S` minimizando o **custo total**, com:
1. cada tarefa dentro da sua janela;
2. soma de potências simultâneas ≤ limite − cargas fixas (`cumulative`);
3. pares incompatíveis não podem se sobrepor.

### 3.4 Desempate determinístico

Quando duas soluções têm o **mesmo custo mínimo**, o sistema escolhe a **lexicograficamente menor** `(início da tarefa 1, início da tarefa 2, …)`, com tarefas ordenadas por `Id`. Isso garante **reprodutibilidade**: o mesmo cenário sempre dá o mesmo plano (teste `test_reprodutibilidade`).

---

## 4. JSON, subprocesso e Streamlit

- **JSON** — formato de texto para trocar dados (`{"chave": valor}`). O Python escreve o cenário em JSON, o Prolog lê e devolve outro JSON.
- **Subprocesso** — o Python executa o programa `swipl` como um processo separado e conversa com ele por *stdin/stdout*. Vantagem: se o Prolog falhar, não derruba o Python.
- **Streamlit** — biblioteca Python que transforma um script em página web interativa. Cada vez que o usuário interage, o script reexecuta de cima a baixo (por isso o estado fica em `st.session_state`).
- **plunit / pytest** — frameworks de teste do Prolog e do Python.

---

## 5. Glossário rápido

| Termo | Definição |
|---|---|
| **Cenário** | Conjunto completo de entrada (tarifas, limite, equipamentos, incompatibilidades). |
| **Tarefa** | Equipamento programável traduzido para o modelo (`tarefa(Id, P, D, Lo, Hi)`). |
| **Slot** | Intervalo de 30 min. |
| **Janela** | Faixa de horário em que o aparelho pode funcionar. |
| **Habitual** | Horário em que o usuário costuma ligar (base da comparação de economia). |
| **Economia** | `custo habitual − custo otimizado` (só se o habitual for válido). |
| **Infactível** | Não existe nenhum plano que cumpra todas as restrições. |
| **Conflito minimal** | Menor conjunto (por inclusão) de aparelhos que, juntos, tornam o problema impossível. |
| **Motor `clpfd`** | Solver com restrições (padrão, rápido). |
| **Motor `puro`** | Busca exaustiva com poda (lento; usado para conferir o `clpfd`). |
| **Oráculo** | Implementação independente (nos testes) usada para conferir resultados. |
| **PBE** | Programa Brasileiro de Etiquetagem (INMETRO). |
| **ANEEL** | Agência Nacional de Energia Elétrica. |
| **REH** | Resolução Homologatória (documento que fixa as tarifas). |
