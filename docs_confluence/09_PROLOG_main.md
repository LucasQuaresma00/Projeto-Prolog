# 09 — `prolog/main.pl` — Porta de entrada do motor

## 1. Objetivo

É o **orquestrador** do Prolog. Faz três coisas e **nenhuma decisão de planejamento**:

1. **Entrada:** lê o JSON do *stdin*, valida e transforma em **fatos** (`carrega/1`).
2. **Execução:** chama o motor (`executa/2` → `resolve/5`).
3. **Saída:** serializa o resultado em JSON no *stdout* (`resposta_ok/5`, `resposta_infactivel/5`, `resposta_erro/2`).

**Onde fica:** `prolog/main.pl` (283 linhas).

**Como executar à mão (ótimo para depurar):**

```bash
swipl -q -s prolog/main.pl -g main -t halt < cenario.json
```

- `-q` silencioso; `-s` carrega o arquivo; `-g main` executa `main/0`; `-t halt` encerra ao terminar.

## 2. Estrutura do arquivo

```
bibliotecas e ensure_loaded       (linhas 24–35)
main/0 e tratamento de erros      (linhas 38–60)
carrega/1 (JSON → fatos)          (linhas 63–154)
executa/2 e resolve/5             (linhas 157–179)
saída JSON                        (linhas 182–283)
```

## 3. Código comentado

### 3.1 Ponto de entrada

```prolog
main :-
    set_stream(user_input,  encoding(utf8)),
    set_stream(user_output, encoding(utf8)),
    catch(( json_read_dict(user_input, Req, [value_string_as(atom)]),
            executa(Req, Resp) ),
          E, resposta_erro(E, Resp)),
    json_write_dict(user_output, Resp, [width(0)]),
    nl.
```

- Força UTF-8 (acentos).
- `json_read_dict` lê o JSON como um **dict** do SWI-Prolog; strings viram **átomos** (`value_string_as(atom)`), por isso `"util"` vira `util`.
- `catch/3` captura **qualquer** exceção e a converte em JSON de erro; **o programa nunca imprime stack trace** para o Python.
- `width(0)` escreve o JSON em **uma linha** (o Python faz `json.loads` da saída inteira).

### 3.2 Erros

```prolog
erro(Fmt, Args) :- format(atom(M), Fmt, Args), throw(erro_entrada(M)).

resposta_erro(erro_entrada(Msg), _{status: erro, tipo: entrada, mensagem: M}) :- !, ...
resposta_erro(E,               _{status: erro, tipo: interno, mensagem: M}) :- ...
```

| `tipo` | Origem | Exceção Python |
|---|---|---|
| `entrada` | dado inválido (ex.: modalidade desconhecida) | `ErroEntrada` |
| `interno` | falha inesperada do Prolog | `ErroMotor` |

### 3.3 Helper `opt/4`

```prolog
opt(Dict, Key, Def, V) :- ( get_dict(Key, Dict, V0), V0 \== null -> V = V0 ; V = Def ).
```

Lê um campo do dict; se **ausente ou `null`**, usa o valor padrão `Def`.

### 3.4 `carrega/1` — JSON → fatos

Ordem e validações:

| Passo | Código | Validação |
|---|---|---|
| 1 | `limpa_fatos` | zera o cenário anterior |
| 2 | `dia` | só `util` ou `fim_semana` |
| 3 | `modalidade` | só `convencional` ou `branca` |
| 4 | `carrega_tarifa/2` | exige os preços necessários |
| 5 | `bandeira_adicional` | número ≥ 0 |
| 6 | `limite_potencia_w` | número > 0 (se informado) |
| 7 | `equipamentos` | `carrega_equip/1` para cada um |
| 8 | `incompativeis` | cada item deve ser `[A, B]` |

**Esquema de entrada consolidado** (campos opcionais com o padrão usado quando ausentes ou `null`; o mesmo resumo está no comentário de `main.pl`, linhas 10–21):

| Campo | Padrão | Observação |
|---|---|---|
| `motor` | `clpfd` | `clpfd` ou `puro` (validado em `executa/2`, não em `carrega/1`) |
| `dia` | `util` | `util` ou `fim_semana` |
| `modalidade` | `convencional` | `convencional` ou `branca` |
| `tarifa.convencional` | — | obrigatório se a modalidade é convencional (R$/kWh) |
| `tarifa.branca.{fora_ponta, intermediario, ponta}` | — | os três são obrigatórios se a modalidade é branca |
| `tarifa.faixas` | ponta 18–21 h + intermediário 1 h antes/depois | lista `[{posto, ini_min, fim_min}]`; `[]` é aceito (tudo fora ponta) |
| `tarifa.ponta_ini_min` / `ponta_fim_min` | 1080 / 1260 | só no modo de compatibilidade (sem `faixas`) |
| `bandeira_adicional` | 0 | R$/kWh, ≥ 0 |
| `limite_potencia_w` | sem limite | número > 0 ou `null`; arredondado com `round` |
| `equipamentos[].id` | — | obrigatório e único |
| `equipamentos[].nome` | o próprio `id` | usado em `rotulo/2` ("Nome (id)") |
| `equipamentos[].potencia_w` | — | número > 0; arredondado com `round` |
| `equipamentos[].categoria` | `flexivel` | `flexivel`, `limitado` ou `fixo` (no motor só `fixo` é tratado de forma diferente) |
| `equipamentos[].duracao_min` | — | inteiro > 0; obrigatório se a categoria não é `fixo` |
| `equipamentos[].janela_ini_min` / `janela_fim_min` | 0 / 1440 | inteiros, `0 ≤ ini < fim ≤ 1440` |
| `equipamentos[].dias` | `[util, fim_semana]` | subconjunto desses dois |
| `equipamentos[].habitual_inicio_min` | — | só vale se for **inteiro**; valor não inteiro (ex.: `1140.5`) é ignorado **sem erro** e a resposta sai com `habitual: null` |
| `incompativeis` | `[]` | lista de pares `[idA, idB]`; id inexistente ou par com o mesmo id **não gera erro** (o par é descartado em `pares_incompativeis/2`) |

**Regra de piso das faixas:** `carrega_faixa/1` converte `ini_min` e `fim_min` para slots com `slot_de_minuto/2`, isto é, **piso nos dois extremos** (diferente da janela de um aparelho, que arredonda o início para cima). Minutos que não são múltiplos de 30 encolhem a faixa ou a deixam vazia sem aviso (ex.: `1090..1095` vira `faixa(ponta, 36, 36)`, vazia). Prefira múltiplos de 30.

**Conversão de preço:**

```prolog
preco_int(V, I) :- ( number(V), V >= 0 -> true ; erro('preco invalido: ~w', [V]) ),
                   escala_preco(E), I is round(V * E).
```

`0.01885` → `18850`.

**Tarifa branca e faixas:**

```prolog
carrega_tarifa(branca, Req) :-
    ... exige tarifa.branca.{fora_ponta, intermediario, ponta} ...
    (   get_dict(faixas, T, Fx), is_list(Fx)
    ->  maplist(carrega_faixa, Fx)
    ;   % compatibilidade: só ponta informada; intermediário = 1 h antes/depois
        opt(T, ponta_ini_min, 1080, PI), opt(T, ponta_fim_min, 1260, PF), ...
        assertz(faixa(ponta, SI, SF)),
        assertz(faixa(intermediario, A, SI)),
        assertz(faixa(intermediario, SF, B)) ),
    faixas_sem_sobreposicao.
```

- Se o JSON traz `faixas`, usa-as (**caminho normal** do sistema).
- Se não traz, assume ponta **18:00–21:00** e intermediário 1 h antes e depois (padrão ANEEL).
- `faixas_sem_sobreposicao` rejeita faixas que se sobreponham (`faixas de posto se sobrepoem`).

**Equipamento:**

```prolog
carrega_equip(E) :-
    id obrigatório e único,
    potencia_w número > 0  -> P is round(PotW),     % ARREDONDA para inteiro
    categoria válida (padrão flexivel),
    assertz(equipamento(Id, Nome, P, Cat)),
    ( Cat == fixo -> assertz(carga_fixa(Id, P)) ; carrega_uso(Id, E) ).
```

`round/1` do Prolog arredonda **meio-ponto para cima** (61,5 → 62). O Python replica esse comportamento (`int(x + 0.5)`) para avisar o usuário.

```prolog
carrega_uso(Id, E) :-
    duracao_min inteiro > 0,
    janela_ini_min / janela_fim_min inteiros, 0 <= ini < fim <= 1440,
    dias subconjunto de [util, fim_semana]  (padrão: ambos),
    assertz(uso(Id, Dur, Ini, Fim, Dias)),
    ( habitual_inicio_min informado -> assertz(habitual(Id, Slot)) ; true ).
```

### 3.5 `executa/2` — orquestração

```prolog
executa(Req, Resp) :-
    carrega(Req),
    prepara_precos,
    tarefas(Ts), length(Ts, NT),
    pares_incompativeis(Ts, Pares),
    limite_efetivo(L),
    opt(Req, motor, clpfd, Motor),
    ... mede inferências e tempo ...
    resolve(Motor, Ts, L, Pares, R),
    (   R = ok(Prog, Custo, N) -> resposta_ok(...)
    ;   resposta_infactivel(...) ).
```

`statistics(inferences, …)` e `statistics(cputime, …)` alimentam `estatisticas` (inferências lógicas e tempo em ms).

### 3.6 Saídas

| Predicado | O que faz |
|---|---|
| `rs/2` | converte custo interno em R$ (`÷ 2·10⁹`) |
| `descartada_json/2` | converte `d(Id, Slot, Custo, Motivos)` em `{equipamento, inicio, custo_rs, motivos}` |
| `programa_json/3` | para cada `inicio(Id,S)`: nome, horário `hh:mm`, potência, kWh (`P×D/2000`), custo R$ |
| `consumo_kwh/2` | soma dos kWh das tarefas programáveis |
| `consumo_por_posto/3` | kWh do dia em cada posto: **programável + fixo** |
| `habitual_json/4` | custo/validade da programação habitual e economia |
| `economia/4` | calcula R$ e % economizados ou explica por que não dá |
| `resposta_ok/5` | monta o JSON de sucesso |
| `resposta_infactivel/5` | monta o JSON de infactibilidade (usa `diagnostico/4`) |

**`consumo_por_posto`** (usado pelo mês e pelo gráfico de rosca):

```prolog
kwh_posto(Ts, Prog, Po, K) :-
    % programável: cada slot ocupado em posto Po contribui P/2000 kWh
    % fixo: carga_fixa_total (W) × nº de slots do dia em Po / 2000
    K is KP + WF * N / 2000.0.
```

**`habitual_json`:** só calcula se **todas** as tarefas têm `habitual_inicio_min` (inteiro) e há ao menos uma tarefa. Caso contrário `habitual: null` e `economia: null`.

**Esquema de saída `ok`** (montado por `resposta_ok/5`; todos os campos sempre presentes):

| Campo | Conteúdo |
|---|---|
| `status` | `"ok"` |
| `programacao` | lista (ordem de `Prog`, por `Id`) de `{id, nome, inicio_slot, inicio, fim, potencia_w, duracao_slots, energia_kwh, custo_rs}` (`programa_json/3`) |
| `custo_programavel_rs`, `custo_fixo_rs`, `custo_total_rs` | R$ (`rs/2`) |
| `custo_interno` | custo programável em unidade interna (inteiro) |
| `consumo_programavel_kwh`, `consumo_fixo_kwh` | kWh do dia |
| `consumo_por_posto_kwh` | `{ponta, intermediario, fora_ponta}` |
| `habitual` | `null` ou objeto (ver abaixo) |
| `economia` | `null` ou objeto (ver abaixo) |
| `alternativas_descartadas` | lista de `{equipamento, inicio, custo_rs, motivos}` (`descartada_json/2`): `equipamento` é o **id** (não o rótulo), `inicio` é `"hh:mm"` (não slot), `motivos` são frases |
| `estatisticas` | `{motor, inferencias, tempo_ms, tarefas}` e, **só no motor `puro`**, `solucoes_validas` |
| `observacao` | texto fixo: *"Estimativa de custo de energia (TE+TUSD+bandeira); nao inclui tributos nem outras cobrancas."* |

`habitual` (quando todas as tarefas têm `habitual_inicio_min` inteiro e há ao menos uma tarefa) é `{valida, custo_programavel_rs, violacoes, programacao}`:
- `valida`: `true` se `viola/2` não acha nenhuma violação;
- `violacoes`: frases de `motivo_texto/2`, **uma por violação** (aqui não há `primeiros_por_tipo`, então vários slots acima do limite geram várias linhas);
- `programacao`: mesmo formato de `programacao`, calculado sobre os horários habituais;
- `custo_programavel_rs`: **`null` se algum início habitual sai do dia** (`S < 0` ou `S + D > 48`).

> **Habitual que ultrapassa 24:00:** é sempre **inválido** (`fora_da_janela`), `custo_programavel_rs` fica `null` e `economia.rs` fica `null`. Atenção: `habitual.programacao` ainda é montada, e nela o fim aparece como, por exemplo, `"27:00"` e o `custo_rs` do aparelho sai **subestimado** (só os slots até 47 têm preço em `preco_c/2`). Ex.: ar-condicionado habitual às 23:00 com 8 slots → `fim "27:00"`, `custo_rs 0.585`. Não use esse custo; o campo confiável é `custo_programavel_rs` (null).

`economia` é `{rs, percentual_sobre_custo_programavel, mensagem}`:

| Situação | `rs` | `percentual…` | `mensagem` (texto real do motor) |
|---|---|---|---|
| habitual válido e mais caro | R$ economizados | % | `Economia estimada em relacao a programacao habitual (um dia).` |
| habitual válido, igual ou mais barato | `0.0` | `0.0` | `Sem economia: a programacao habitual ja tem o menor custo possivel nesta tarifa (ou a tarifa nao diferencia horarios).` |
| habitual inválido ou incompleto | `null` | `null` | `Economia nao calculada: a programacao habitual viola restricoes ou esta incompleta.` |

**Esquema de saída `infactivel`** (montado por `resposta_infactivel/5` com `diagnostico/4`):

```json
{ "status": "infactivel",
  "mensagem": "Nao existe programacao que satisfaca todas as restricoes.",
  "causas_diretas": [ "..." ],
  "relaxamentos_que_resolvem": [ "..." ],
  "conflito_minimal": [ "Nome (id)", "..." ],
  "estatisticas": { "motor": "clpfd", "inferencias": 61915, "tempo_ms": 5, "tarefas": 3 } }
```

- `causas_diretas`: frases de `causa_direta/3` (`carga_fixa_excede_limite`, `janela_menor_que_duracao`, `potencia_individual_excede_limite`); pode ser `[]`.
- `relaxamentos_que_resolvem`: frases de `relaxar(limite_potencia)`, `relaxar(incompatibilidades)` e `remover(Id)`; pode ser `[]`.
- `conflito_minimal`: rótulos `"Nome (id)"` do núcleo de `nucleo_minimo/4`, na ordem inversa da construção de `reduz/5`; é **minimal por inclusão**, não necessariamente o menor.
- **`conflito_minimal` vem `[]` quando a causa é carga fixa > limite** (limite efetivo negativo): com L < 0 `factivel/3` falha para qualquer subconjunto (inclusive o vazio), então `reduz/5` nunca marca uma tarefa como necessária. Nesse caso a explicação está só em `causas_diretas` (e, no máximo, em `relaxar(limite_potencia)`).
- Não há `programacao`, `habitual` nem `economia` na resposta `infactivel`.

**Esquema de erro:** `{status: "erro", tipo: "entrada" | "interno", mensagem}` (seção 3.2).

**Regras da economia (`economia/4`):** (resumo; a tabela completa está acima)

| Situação | `economia` |
|---|---|
| habitual válido e mais caro | `{rs, percentual_sobre_custo_programavel, mensagem}` |
| habitual válido mas igual/mais barato | `rs = 0.0` e mensagem "Sem economia…" |
| habitual violou restrições / incompleto | `rs = null` e mensagem "Economia nao calculada…" |

## 4. Exemplo real completo

### 4.1 Entrada (`cenario.json`)

```json
{
  "dia": "util",
  "modalidade": "branca",
  "tarifa": {
    "branca": { "fora_ponta": 0.65, "intermediario": 0.95, "ponta": 1.40 },
    "faixas": [
      { "posto": "intermediario", "ini_min": 1020, "fim_min": 1080 },
      { "posto": "ponta",         "ini_min": 1080, "fim_min": 1260 },
      { "posto": "intermediario", "ini_min": 1260, "fim_min": 1320 }
    ]
  },
  "limite_potencia_w": 7000,
  "equipamentos": [
    { "id": "geladeira", "potencia_w": 150, "categoria": "fixo" },
    { "id": "maquina_lavar",   "nome": "Maquina de lavar", "potencia_w": 1000, "categoria": "flexivel",
      "duracao_min": 120, "janela_ini_min": 480,  "janela_fim_min": 1320 },
    { "id": "ar_condicionado", "nome": "Ar-condicionado",  "potencia_w": 900,  "categoria": "limitado",
      "duracao_min": 240, "janela_ini_min": 1080, "janela_fim_min": 1380 },
    { "id": "chuveiro",        "nome": "Chuveiro",         "potencia_w": 5500, "categoria": "limitado",
      "duracao_min": 30,  "janela_ini_min": 1140, "janela_fim_min": 1260 }
  ]
}
```

### 4.2 Saída (resumida; valores reais — omite só o campo `observacao`, ver o esquema na seção 3.6)

```json
{
  "status": "ok",
  "programacao": [
    {"id":"ar_condicionado","nome":"Ar-condicionado","inicio":"19:00","fim":"23:00","inicio_slot":38,
     "duracao_slots":8,"potencia_w":900,"energia_kwh":3.6,"custo_rs":3.96},
    {"id":"chuveiro","nome":"Chuveiro","inicio":"19:00","fim":"19:30","inicio_slot":38,
     "duracao_slots":1,"potencia_w":5500,"energia_kwh":2.75,"custo_rs":3.85},
    {"id":"maquina_lavar","nome":"Maquina de lavar","inicio":"08:00","fim":"10:00","inicio_slot":16,
     "duracao_slots":4,"potencia_w":1000,"energia_kwh":2.0,"custo_rs":1.3}
  ],
  "custo_programavel_rs": 9.11,
  "custo_fixo_rs": 2.7675,
  "custo_total_rs": 11.8775,
  "custo_interno": 18220000000,
  "consumo_programavel_kwh": 8.35,
  "consumo_fixo_kwh": 3.6,
  "consumo_por_posto_kwh": { "fora_ponta": 5.75, "intermediario": 1.2, "ponta": 5.0 },
  "habitual": null, "economia": null,
  "alternativas_descartadas": [],
  "estatisticas": { "motor": "clpfd", "tarefas": 3, "inferencias": 290043, "tempo_ms": 18 }
}
```

**Conferindo à mão:**
- Chuveiro 19:00 (ponta): 5500 ÷ 2000 × 1,40 = **3,85** ✔
- Ar-condicionado 19:00–23:00: 4 slots de ponta (19–21) + 2 de intermediário (21–22) + 2 de fora ponta (22–23) → 0,45×(4×1,40 + 2×0,95 + 2×0,65) = 0,45 × 8,80 = **3,96** ✔
- Máquina de lavar 08:00–10:00, tudo fora ponta: 4 × 0,5 kWh × 0,65 = **1,30** ✔
- Total programável 3,96 + 3,85 + 1,30 = **9,11** ✔ (e `custo_interno` 18.220.000.000 ÷ 2·10⁹ = 9,11)
- Carga fixa: 150 W × 24 h = 3,6 kWh; custo = 0,075 kWh × soma dos 48 preços = **2,7675** ✔

### 4.3 Exemplo com habitual e economia

Mesma entrada com limite 8000 W e `habitual_inicio_min`: lavadora 19:00 (1140), ar 19:00 (1140), chuveiro 19:30 (1170):

```json
"habitual": { "valida": true, "custo_programavel_rs": 10.61, "violacoes": [], "programacao": [ ... ] },
"economia": { "rs": 1.5, "percentual_sobre_custo_programavel": 14.14,
              "mensagem": "Economia estimada em relacao a programacao habitual (um dia)." }
```

### 4.4 Exemplo de erro

Entrada `{"modalidade":"xpto"}` → saída:

```json
{"status":"erro","tipo":"entrada","mensagem":"modalidade invalida: xpto"}
```

No Python vira `ErroEntrada: modalidade invalida: xpto`.

## 5. Mensagens de erro de entrada que existem

| Mensagem | Causa |
|---|---|
| `dia invalido: …` | `dia` ≠ `util`/`fim_semana` |
| `modalidade invalida: …` | `modalidade` ≠ `convencional`/`branca` |
| `tarifa.convencional ausente` | falta o preço (convencional) |
| `tarifa.branca ausente` / `tarifa.branca.<posto> ausente` | falta preço de posto |
| `preco invalido: …` | preço negativo ou não numérico |
| `limite_potencia_w deve ser positivo` | limite ≤ 0 |
| `equipamento sem id` / `id duplicado: …` | id ausente/repetido |
| `<id>: potencia_w deve ser positiva` | potência ≤ 0 |
| `<id>: categoria invalida …` | categoria fora da lista |
| `<id>: duracao_min deve ser inteiro positivo` | duração inválida |
| `<id>: janela invalida (ini a fim min)` | `ini ≥ fim`, negativo ou > 1440 |
| `<id>: dias invalidos` | dias fora de `util`/`fim_semana` |
| `faixa: posto deve ser ponta ou intermediario` | posto inválido |
| `faixa de <posto> invalida` | `ini ≥ fim` etc. |
| `faixas de posto se sobrepoem` | sobreposição |
| `janela de ponta invalida …` | só no modo de compatibilidade |
| `incompatibilidade invalida: …` | item que não é `[A,B]` |

Não geram erro (e não são descritas acima): `incompativeis` com id inexistente ou par `[a, a]`; `habitual_inicio_min` não inteiro (ignorado); `faixas: []`; faixas cujos minutos não são múltiplos de 30 (piso). Um item de `equipamentos` que não é objeto cai em `tipo: interno`.
| `motor invalido: …` | motor ≠ `clpfd`/`puro` |

## 6. Testes que cobrem

- plunit `entrada`: `modalidade_invalida`, `duracao_invalida`, `janela_invertida`, `id_duplicado`, `tarifa_branca_incompleta`.
- `test_erro_de_entrada` (Python): confirma que o erro do Prolog vira `ErroEntrada`.
- `test_postos_vem_das_faixas_e_consumo_por_posto_fecha`: a soma dos kWh por posto = consumo programável + fixo.
- `test_faixas_sobrepostas_sao_rejeitadas`.
- plunit `otimizacao:economia_so_quando_habitual_valido`: habitual de 7000 W inválido (`economia.rs == null`); com 8000 W válido, `economia.rs ≈ 1.5`.

## 7. Como alterar

- **Novo campo de entrada:** leia-o com `opt/4` em `carrega/1` (ou `carrega_equip`), guarde-o em um fato dinâmico (declare em `fatos.pl` e zere em `limpa_fatos`).
- **Novo campo de saída:** acrescente em `resposta_ok/5` (e no Python, onde for exibido).
