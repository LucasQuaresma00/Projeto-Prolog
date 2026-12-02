# 03 — `prolog/fatos.pl` — Base de conhecimento e unidades

## 1. Objetivo

Define **o vocabulário do motor**: as constantes do modelo (30 min por slot, 48 slots por dia, escalas inteiras) e os **fatos dinâmicos** que guardam o cenário atual (equipamentos, limite, tarifas, faixas, bandeira…). Todo o resto do Prolog lê esses fatos.

**Onde fica:** `prolog/fatos.pl` (61 linhas).

## 2. Conceitos necessários

- **Fato dinâmico:** em Prolog normal, fatos são fixos. Declarando `:- dynamic nome/N.`, podemos `assertz` (adicionar) e `retractall` (remover) em tempo de execução. É assim que o JSON de cada requisição vira "conhecimento" do motor.
- **Escalas inteiras:** ver `01_GUIA_PARA_INICIANTES_conceitos.md`, seção 2.3.

## 3. Código comentado

### 3.1 Constantes do modelo

```prolog
minutos_por_slot(30).
slots_por_dia(48).
escala_preco(1000000).        % R$/kWh * 1e6 -> preco inteiro
escala_custo(2000000000).     % custo_interno / escala_custo = R$
```

| Constante | Valor | Uso |
|---|---|---|
| `minutos_por_slot/1` | 30 | converte minutos ⇄ slots (`regras.pl`) |
| `slots_por_dia/1` | 48 | tamanho do dia (24 h ÷ 30 min) |
| `escala_preco/1` | 1.000.000 | `0,8765 R$/kWh` → `876500` |
| `escala_custo/1` | 2.000.000.000 | `custo_interno ÷ 2e9 = R$` |

**Por que 2.000.000.000?** Um slot dura 0,5 h. Então 1 W por 1 slot = 1 × 0,5 ÷ 1000 = 0,0005 kWh. O preço interno já está multiplicado por 1e6. Logo `R$ = W × preco_interno ÷ (1e6 × 2000) = ÷ 2·10⁹`.

### 3.2 Categorias válidas

```prolog
categoria_valida(flexivel).   % janela ampla (ex.: maquina de lavar)
categoria_valida(limitado).   % janela restrita (ex.: ar-condicionado)
categoria_valida(fixo).       % carga continua, nao programavel (ex.: geladeira)
```

`carrega_equip/1` (em `main.pl`) rejeita qualquer categoria fora desta lista com `erro_entrada`.

> **No motor, só `fixo` é diferente.** `flexivel` e `limitado` se comportam de forma idêntica (a diferença é só de leitura/semântica: a janela concreta vem de `janela_ini_min`/`janela_fim_min`). Qualquer categoria nova incluída em `categoria_valida/1` já vira tarefa programável (`regras.pl`: `Cat \== fixo`).

### 3.3 Fatos dinâmicos (o "estado" do cenário)

```prolog
:- dynamic equipamento/4.       % equipamento(Id, Nome, PotenciaW, Categoria)
:- dynamic uso/5.               % uso(Id, DuracaoMin, JanelaIniMin, JanelaFimMin, Dias)
:- dynamic carga_fixa/2.        % carga_fixa(Id, PotenciaMediaW)
:- dynamic limite_potencia/1.   % limite_potencia(W)
:- dynamic incompativel/2.      % incompativel(IdA, IdB)
:- dynamic modalidade/1.        % convencional | branca
:- dynamic tipo_dia/1.          % util | fim_semana
:- dynamic tarifa_convencional/1.
:- dynamic tarifa_branca/2.     % tarifa_branca(Posto, PrecoInterno)
:- dynamic faixa/3.             % faixa(Posto, SlotIni, SlotFimExclusivo)
:- dynamic bandeira_adicional/1.
:- dynamic habitual/2.          % habitual(Id, Slot)
:- dynamic preco_c/2.           % cache: preco_c(Slot, PrecoInterno)
```

| Fato | Exemplo | Quem cria |
|---|---|---|
| `equipamento/4` | `equipamento(chuveiro, 'Chuveiro', 5500, limitado)` | `carrega_equip/1` |
| `uso/5` | `uso(chuveiro, 30, 1140, 1260, [util,fim_semana])` | `carrega_uso/2` |
| `carga_fixa/2` | `carga_fixa(geladeira, 150)` | `carrega_equip/1` (só `fixo`) |
| `limite_potencia/1` | `limite_potencia(7000)` | `carrega/1` |
| `incompativel/2` | `incompativel(maquina_lavar, ar_condicionado)` | `carrega_incompativel/1` |
| `modalidade/1` | `modalidade(branca)` | `carrega/1` |
| `tipo_dia/1` | `tipo_dia(util)` | `carrega/1` |
| `tarifa_convencional/1` | `tarifa_convencional(800000)` | `carrega_tarifa/2` |
| `tarifa_branca/2` | `tarifa_branca(ponta, 1400000)` | `carrega_tarifa/2` |
| `faixa/3` | `faixa(ponta, 36, 42)` | `carrega_tarifa/2` / `carrega_faixa/1` |
| `bandeira_adicional/1` | `bandeira_adicional(18850)` | `carrega/1` |
| `habitual/2` | `habitual(maquina_lavar, 38)` | `carrega_uso/2` |
| `preco_c/2` | `preco_c(38, 1400000)` | `prepara_precos/0` |

> **Atenção às unidades:** `PotenciaW` é inteiro (W); `Preco…` é inteiro (R$/kWh × 10⁶); `Slot…` de **início** é inteiro **0–47** (o 48 só aparece como fim exclusivo de janela/tarefa, por exemplo `Hi = 48` ou `fim = "24:00"`; `preco_c/2` só existe para 0..47).

### 3.4 `limpa_fatos/0`

```prolog
limpa_fatos :-
    retractall(equipamento(_,_,_,_)),
    retractall(uso(_,_,_,_,_)),
    ... % um retractall para cada fato dinâmico
    retractall(preco_c(_,_)).
```

Chamado no início de **toda** requisição (`carrega/1`) para que um cenário não "vaze" no seguinte. Os testes plunit também o usam em `setup`/`cleanup`.

## 4. `faixa/3` — por que é dado e não código

Antes, o horário de ponta estava fixo no código. Agora:

```prolog
faixa(ponta, 36, 42).           % slots 36..41  = 18:00–21:00
faixa(intermediario, 34, 36).   % slots 34..35  = 17:00–18:00
faixa(intermediario, 42, 44).   % slots 42..43  = 21:00–22:00
```

O **fim é exclusivo**. O que não está em nenhuma faixa é **fora ponta**. Ao ler o JSON, `ini_min` e `fim_min` viram slot por **piso** nos dois extremos (`09_PROLOG_main.md`, seção 3.4). Assim cada distribuidora define seus horários (ex.: Equatorial PA: intermediário 14:00–15:30, ponta 15:30–18:00).

## 5. Comportamentos e casos de borda

- Declarar `:- dynamic` evita erro "procedure does not exist" quando a consulta roda sem nenhum fato (ex.: cenário sem incompatibilidades — `incompativel/2` existe, só está vazio).
- `limite_potencia/1` **ausente** significa "sem limite" (`limite_efetivo(sem_limite)` em `regras.pl`).
- `habitual/2` só existe para equipamentos que informaram `habitual_inicio_min` **inteiro** (valor não inteiro é ignorado sem erro).

### 5.1 Limitação conhecida: duração arredondada para cima (granularidade de 30 min)

`duracao_slots/2` arredonda a duração **para cima** ao múltiplo de 30 min (`regras.pl`), e o custo e a energia são calculados sobre os slots inteiros. Logo, um aparelho que roda menos de 30 min é **modelado como 30 min**. Exemplo verificado: **chuveiro de 5500 W por 15 min** → `D = 1` slot → `energia_kwh = 5500 × 1 / 2000 = 2,75 kWh` (o consumo real seria 5500 W × 0,25 h = **1,375 kWh**), ou seja, **custo 2× o real** (na tarifa convencional de 0,80 R$/kWh: R$ 2,20 em vez de R$ 1,10). O mesmo vale para 31–59 min (viram 60 min). Não é bug: é a regra conservadora para o limite de potência; só é exata para múltiplos de 30 min (para granularidade menor, ver a seção 7).

## 6. Testes que cobrem

- Indiretamente, todos os testes plunit (`tests/prolog/test_motor.pl`) chamam `limpa_fatos` no `setup`.
- `valor_em_reais_confere`: `rs(18220000000, X)` → `X ≈ 9.11` valida `escala_custo/1`.

## 7. Como alterar

- **Mudar a granularidade (ex.: 15 min):** além de `minutos_por_slot/1` (15) e `slots_por_dia/1` (96), há **literais** que não derivam dessas constantes e precisam ser revistos (lista completa):
  - `fatos.pl`: `escala_custo/1` (`1e6 × 4000 = 4.000.000.000` para 15 min), e o comentário de unidades;
  - `main.pl`, linhas 192 e 199: `P * D / 2000.0` (kWh por slot: `P ÷ (60 ÷ minutos_por_slot × 1000)`);
  - `main.pl`, linha 211: `P / 2000.0` em `kwh_posto/4`, e linha 215: `WF * N / 2000.0`;
  - `main.pl`, linha 214: `between(0, 47, Sl)` (deveria ser `slots_por_dia - 1`);
  - `main.pl`, linha 252: `S + D =< 48` em `habitual_json/4` (deveria ser `slots_por_dia`);
  - `main.pl`, linhas 100–107 (modo de compatibilidade): `SI >= 2`, `SF =< 46`, `A is SI - 2`, `B is SF + 2` (o "2" é 1 h em slots de 30 min) e o padrão `1080`/`1260`;
  - `explicacao.pl`, linha 24: o texto "intervalos de 30 min" (literal na frase);
  - `python/services/explicar.py`, linha 35: `potencia_w * n / 2000.0`;
  - os testes e os exemplos dos docs (todos os números de slot e de R$).
  `main.pl` linha 222 (`WF * 24 / 1000.0`) **não** muda: é 24 h, não slots.
- **Nova categoria de equipamento:** inclua `categoria_valida(nova).` e trate-a em `tarefa_programavel/1` (`regras.pl`).
