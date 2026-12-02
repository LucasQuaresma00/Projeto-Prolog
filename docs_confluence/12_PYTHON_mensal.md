# 12 — `python/services/mensal.py` — Estimativa mensal e impacto de novo aparelho

## 1. Objetivo

O Prolog planeja **um dia**. Este módulo transforma isso em **estimativa do mês** e responde: *"quanto um aparelho novo acrescenta à conta?"*. Hoje é usado pela **CLI** (`mes`, `impacto`) e pela interface **legada** (`app_legado.py`); a interface atual de 3 páginas planeja só um dia útil e não o chama. Também é preparo/apresentação — **sem decisão**.

**Onde fica:** `python/services/mensal.py` (122 linhas).

## 2. Premissas (importante para quem apresenta o projeto)

1. Cada dia é programado de forma **ótima** pelo motor.
2. O mês = **dias úteis × resultado do dia útil** + **fins de semana × resultado do fim de semana**.
3. **Feriados** só entram se informados (CLI: `--feriado AAAA-MM-DD`). Na interface legada e na atual não há campo de feriados.
4. É uma soma de dias "típicos": o uso real varia.
5. Sem tributos (TE + TUSD + bandeira).

## 3. Código comentado

### 3.1 `contar_dias`

```python
def contar_dias(mes, feriados=()):
    a, m = map(int, mes.split("-")); fer = set(feriados)
    util = fim = 0
    for d in range(1, calendar.monthrange(a, m)[1] + 1):
        dt = date(a, m, d)
        if dt.weekday() < 5 and dt.isoformat() not in fer: util += 1
        else: fim += 1
    return {"util": util, "fim_semana": fim}
```

`weekday()` devolve 0 (segunda) a 6 (domingo). Seg–sex que **não** sejam feriado → útil; o resto → fim de semana/feriado.

| Entrada | Saída |
|---|---|
| `contar_dias("2026-11")` | `{'util': 21, 'fim_semana': 9}` |
| `contar_dias("2026-11", ("2026-11-20",))` | `{'util': 20, 'fim_semana': 10}` |

### 3.2 `aparelho_extra`

Cria a(s) estrutura(s) de equipamento para **simular** um aparelho novo (sem gravá-lo no banco):

```python
aparelho_extra("tv", "TV", 120, 240, quantidade=1, janela_ini_min=1080, janela_fim_min=1380)
# -> [{"id":"tv","nome":"TV","potencia_w":120,"categoria":"flexivel",
#      "duracao_min":240,"janela_ini_min":1080,"janela_fim_min":1380,"dias":["util","fim_semana"]}]
```

### 3.3 `custo_do_dia`

```python
def custo_do_dia(req, kwh_posto, adicional):
    t = req["tarifa"]; total = 0.0
    for posto, kwh in kwh_posto.items():
        base = t["convencional"] if req["modalidade"] == "convencional" else t["branca"][posto]
        total += kwh * (base + adicional)
    return total
```

Fórmula: **custo do dia = Σ_posto kWh_posto × (tarifa_posto + adicional da bandeira)**.

Por que o Python recalcula em vez de usar o `custo_total_rs` do motor? Porque o motor devolve o custo para **uma** bandeira; aqui queremos o custo para as **4 bandeiras** a partir do mesmo plano (a bandeira não muda o plano). Um teste (`test_custo_recalculado_em_python_bate_com_o_do_motor`) garante que a conta Python é igual à do motor.

### 3.4 `estimar_mes`

```python
dias = contar_dias(mes, feriados)
for tipo, n in dias.items():
    if n == 0: continue
    req, meta = cenario.montar_requisicao(conn, rid, tipo, mes, motor, modalidade, bandeira)
    if extras: req["equipamentos"] = req["equipamentos"] + extras
    resp = prolog_service.executar(req)
    if resp["status"] != "ok":
        problemas.append({...}); continue
    for p in POSTOS:  kwh[p] += resp["consumo_por_posto_kwh"][p] * n
    for b, add in ADICIONAL_KWH.items():
        custo_band[b] += custo_do_dia(req, resp["consumo_por_posto_kwh"], add) * n
```

Retorna:

| Campo | Significado |
|---|---|
| `mes`, `dias` | competência e contagem de dias |
| `kwh_por_posto` | kWh do mês por posto |
| `kwh_total` | soma dos postos |
| `percentual_ponta` | `100 × kWh_ponta / kWh_total` |
| `custo_por_bandeira_rs` | R$ do mês nas 4 bandeiras |
| `custo_rs` | custo da bandeira selecionada (ou `None`) |
| `economia_rs` | economia do mês frente ao horário habitual: Σ `resp["economia"]["rs"]` × nº de dias; `None` se algum dia não tiver economia calculada (habitual ausente/inválido) ou se não houver bandeira |
| `avisos` | avisos sem duplicar |
| `problemas` | dias sem solução (com causas e relaxamentos) |
| `bandeira` | a bandeira usada |

**Execução em paralelo:** `estimar_mes` primeiro monta os pedidos dos tipos de dia com dias > 0 e depois os executa com `ThreadPoolExecutor(max_workers=len(pedidos))` (as chamadas ao motor são independentes); a ordem dos resultados é preservada com `ex.map`. Por isso o trecho acima é uma versão simplificada em sequência.

### 3.5 `impacto_novo_aparelho`

```python
antes  = estimar_mes(..., extras=None)      # as duas estimativas rodam em paralelo (2 threads)
depois = estimar_mes(..., extras=extras)
if antes["problemas"] or depois["problemas"]:
    return {"antes": antes, "depois": depois, "delta": None}   # NÃO inventa diferença
delta = depois − antes   (kWh por posto, kWh total, R$ por bandeira)
```

## 4. Exemplo real

Residência de demonstração, novembro/2026, bandeira verde.

**Mês:**

```
Mes 2026-11: 21 dias uteis + 9 fins de semana/feriados
Consumo: ponta 3.2 kWh, intermediario 1.9 kWh, fora_ponta 258.4 kWh | total 263.5 kWh (1.2% na ponta)
  verde        R$ 228,10   <- selecionada
  amarela      R$ 233,06
  vermelha_p1  R$ 239,86
  vermelha_p2  R$ 248,85
```

> Os 3,2 kWh na ponta e 1,9 no intermediário vêm **da geladeira** (carga fixa, 24 h): ela não pode ser deslocada, então parte do seu consumo cai nesses postos.

**Impacto de uma TV de 120 W, 4 h/dia, janela 18:00–23:00, 30 dias:**

```
Impacto de 'TV' em 2026-11:
  kWh a mais: ponta +0.0, intermediario +0.0, fora_ponta +14.4 | total +14.4 kWh
  verde         R$ 12,17 a mais por mes
  amarela       R$ 12,44 a mais por mes
  vermelha_p1   R$ 12,81 a mais por mes
  vermelha_p2   R$ 13,30 a mais por mes
```

**Conferência à mão:** 120 W × 4 h = 0,48 kWh/dia × 30 dias = **14,4 kWh** ✔. Custo (verde) = 14,4 × 0,84514 = R$ 12,17 ✔ (tudo no fora ponta, pois a Equatorial PA só tem ponta/intermediário entre 14:00 e 18:00 e a TV foi encaixada depois das 18:00).

## 5. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| Um tipo de dia com 0 dias | é pulado |
| Dia sem solução | vai em `problemas`; `delta` fica `None` |
| Tarifa convencional | o consumo por posto continua somado (o preço é igual para todos) |
| `bandeira=None` | `custo_rs` é `None`; os 4 custos continuam disponíveis |
| Fins de semana | motor usa tudo fora ponta |

## 6. Testes que cobrem

`test_contar_dias`, `test_custo_recalculado_em_python_bate_com_o_do_motor`, `test_estimar_mes_e_bandeiras`, `test_impacto_de_novo_aparelho`, `test_impacto_sem_solucao_nao_inventa_diferenca`, e a **auditoria independente** `test_mes_confere_com_calculo_independente[verde|amarela|vermelha_p1|vermelha_p2]` (recalcula o mês por força bruta com frações e compara custo e kWh).

## 7. Como alterar

- **Considerar feriados na interface:** leia uma lista de datas na tela e passe `feriados=` a `estimar_mes`.
- **Mais de uma bandeira por mês (ex.: mudança no meio do mês):** hoje a bandeira é única por estimativa; seria preciso dividir os dias e somar.
