# 13 — `python/services/explicar.py` — Explicações legíveis para a tela

## 1. Objetivo

Reconstrói, a partir do **cenário enviado** e da **resposta do motor**, *de onde vem cada número*. Alimenta o resumo textual, a decomposição de custo, a curva de potência simultânea e o painel "Por que esse plano" da interface atual e, na interface antiga, também o gráfico de consumo por posto. **Não decide nada** e **não altera** o resultado; apenas explica.

**Onde fica:** `python/services/explicar.py` (151 linhas).

> Há dois "explicadores" no projeto: `prolog/explicacao.pl` (justificativas **do motor**: infactibilidade e alternativas descartadas) e este (apresentação: resumo e conta passo a passo).

## 2. Funções

| Função | Para quê |
|---|---|
| `posto_do_slot(req, slot)` | posto tarifário de um slot (mesma regra do Prolog) |
| `preco_do_posto(req, posto)` | tarifa do posto **+ bandeira** (R$/kWh) |
| `decompor_custo(req, ini_slot, dur_slots, potencia_w)` | uma linha por posto atravessado: intervalos, kWh, preço, R$ |
| `kwh_programavel_na_ponta(resp, req)` | quantos kWh programáveis ficaram na ponta |
| `resumo_em_texto(resp, req)` | frases curtas para quem não conhece o assunto |
| `kwh_programavel_por_posto(programacao, req)` | kWh por posto de **uma** programação (ótima ou habitual) |
| `curva_potencia(programacao, n_slots=48)` | potência simultânea (W) em cada intervalo de 30 min: soma dos equipamentos ligados |
| `_hhmm(slot)` | slot → `"HH:MM"` |
| `picos(curva)` | `(potência máxima, texto dos intervalos em que ocorre)` |
| `explicar_resultado(resp, req)` | lista de `{tipo, texto}` (`ok`, `info`, `alerta`) com observações objetivas sobre o resultado |

## 3. Código comentado

### 3.1 Posto de um slot

```python
def posto_do_slot(req, slot):
    if req["modalidade"] == "convencional" or req["dia"] != "util":
        return "fora_ponta"
    for f in req["tarifa"].get("faixas", []):
        if f["ini_min"] // 30 <= slot < f["fim_min"] // 30:
            return f["posto"]
    return "fora_ponta"
```

É a **mesma regra** de `posto_slot/2` do Prolog, escrita em Python **só para exibição** (assim a tela consegue mostrar o posto sem pedir nada ao motor). O teste `test_decomposicao_explicada_soma_o_custo_do_motor` garante que as duas versões concordam.

### 3.2 Decomposição do custo

```python
def decompor_custo(req, ini_slot, dur_slots, potencia_w):
    por_posto = {}
    for s in range(ini_slot, ini_slot + dur_slots):
        p = posto_do_slot(req, s)
        por_posto[p] = por_posto.get(p, 0) + 1
    for posto, n in por_posto.items():
        kwh   = potencia_w * n / 2000.0       # 1 slot = 0,5 h ; ÷ 1000 para kWh
        preco = preco_do_posto(req, posto)
        linhas.append({"posto": posto, "intervalos": n, "kwh": kwh, "preco_kwh": preco, "rs": kwh * preco})
```

**Exemplo real** (demo, bandeira amarela). Ar-condicionado 18:00–22:00 (8 slots):

```python
[{'posto': 'fora_ponta', 'intervalos': 8, 'kwh': 4.26, 'preco_kwh': 0.86399, 'rs': 3.6805974}]
```

Conferência: 1065 W × 4 h = 4,26 kWh; preço = 0,84514 + 0,01885 = **0,86399**; custo = 4,26 × 0,86399 = **R$ 3,68** ✔ (o CLI mostra `R$ 3,68`).

Se a tarefa atravessasse postos, haveria **mais de uma linha** (ex.: 4 slots em ponta + 2 em intermediário + 2 em fora ponta).

### 3.3 Resumo em frases

```python
def resumo_em_texto(resp, req):
    for p in resp["programacao"]:
        postos = [POSTO_NOME[l["posto"]] for l in decompor_custo(...)]
        onde = "preço único" if convencional else " e ".join(postos)
        out.append(f"Ligar **{p['nome']}** das {p['inicio']} às {p['fim']} ({onde}).")
    # linha sobre a ponta (só branca + dia útil)
    # linha de economia (só se economia > 0)
    # linha "Na tarifa convencional o preço é o mesmo o dia todo..." (convencional)
```

**Exemplo real:**

```
- Ligar **Ar-condicionado** das 18:00 às 22:00 (fora ponta).
- Ligar **Chuveiro eletrico** das 18:00 às 18:30 (fora ponta).
- Ligar **Maquina de lavar** das 08:00 às 09:30 (fora ponta).
- Nenhum aparelho programável fica no horário de ponta.
- No horário habitual o custo seria R$ 13,27; neste plano é R$ 6,32.
```

Regras do texto:

| Linha | Aparece quando |
|---|---|
| "Ligar X das A às B (posto)" | sempre, uma por aparelho |
| "Nenhum aparelho programável fica no horário de ponta." | branca + dia útil e kWh na ponta ≈ 0 |
| "N kWh dos aparelhos programáveis ainda ficam na ponta (por causa de janela ou limite)" | branca + dia útil e há kWh na ponta |
| "No horário habitual o custo seria R$ X; neste plano é R$ Y." | há habitual **válido** com economia > 0 |
| "Na tarifa convencional o preço é o mesmo o dia todo; o horário não muda o custo." | modalidade convencional |

### 3.4 Formatação brasileira

```python
def _br(x): return f"{x:.2f}".replace(".", ",")      # 13.27 -> '13,27'
```

### 3.5 kWh programável por posto

```python
kwh_programavel_por_posto(resp["habitual"]["programacao"], req)
# {'ponta': 5.1905, 'intermediario': 0.0, 'fora_ponta': 2.13}      ← habitual
kwh_programavel_por_posto(resp["programacao"], req)
# {'ponta': 0.0,    'intermediario': 0.0, 'fora_ponta': 7.3205}    ← otimizado
```

Serve para comparar o consumo por posto do horário habitual com o do plano otimizado (o gráfico "habitual × otimizado" da interface antiga foi removido; hoje a função é usada em `mensal`/CLI e testes).

### 3.6 Curva de potência e picos

```python
def curva_potencia(programacao, n_slots=48):
    curva = [0] * n_slots
    for p in programacao:
        for s in range(p["inicio_slot"], min(p["inicio_slot"] + p["duracao_slots"], n_slots)):
            curva[s] += int(round(p["potencia_w"]))
    return curva
```

Somente apresentação: a programação já veio decidida do motor. Alimenta `graficos.grafico_potencia` e o texto "Pico recomendado". `picos(curva)` devolve o pico e os trechos contíguos em que ele ocorre; curva toda zero → `(0, "—")`; `picos([5,5,3,5])` → `(5, "00:00–01:00, 01:30–02:00")`.

### 3.7 `explicar_resultado`

Só **lê** o que o Prolog devolveu (não cria regras). Itens gerados, nesta ordem:

| Item | Tipo | Quando |
|---|---|---|
| "Nenhum comparativo com o horário habitual: informe o horário habitual de todos os equipamentos…" | `info` | `resp["habitual"]` é `None` |
| "X permanece às HH:MM: o horário habitual já é o de menor custo possível." | `info` | início habitual = recomendado |
| "X muda de A para B (de Ponta para Fora ponta | mesmo posto tarifário); custo do aparelho cai R$ N." | `ok` (ou `info` e "varia" se não houver queda) | horário diferente do habitual |
| "O horário habitual viola restrições: …" | `alerta` | habitual inválido |
| "Limite de potência respeitado: pico de P W (intervalos) para um limite de L W (N% do limite)." | `ok` | há limite |
| "X às HH:MM sairia por R$ Y, mas foi descartado: motivos…" | `info` | cada `alternativas_descartadas` |

**Exemplo real** (cenário de planejamento de demonstração, limite 6000 W, tarifa ilustrativa; custo otimizado R$ 6,57, habitual R$ 12,41, economia R$ 5,84, 47,1%):

```
ok   Ar-condicionado muda de 18:30 para 20:00 (mesmo posto tarifário); custo do aparelho cai R$ 1,21.
ok   Chuveiro elétrico muda de 18:00 para 16:00 (de ponta para fora ponta); custo do aparelho cai R$ 2,34.
ok   Ferro de passar muda de 19:30 para 09:00 (de ponta para fora ponta); custo do aparelho cai R$ 1,02.
ok   Máquina de lavar muda de 19:00 para 08:00 (de ponta para fora ponta); custo do aparelho cai R$ 1,27.
ok   Limite de potência respeitado: pico de 5500 W (16:00–16:30) para um limite de 6000 W (92% do limite).
info ar_condicionado às 15:00 sairia por R$ 2,37, mas foi descartado: Potencia simultanea de 6.60 kW as 16:00 excede o limite de 6.00 kW.
```

> As frases de alternativas descartadas vêm do Prolog e não têm acentos.

## 4. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| Convencional | todos os slots `fora_ponta`; preço = convencional + bandeira |
| Fim de semana | idem (sem faixas) |
| Programação vazia | `resumo_em_texto` só traz a linha de modalidade/ponta |
| Sem habitual | não aparece a frase de comparação |

## 5. Testes que cobrem

- `test_decomposicao_explicada_soma_o_custo_do_motor`: para cada aparelho, `Σ rs` = `custo_rs` do motor e `Σ kwh` = `energia_kwh`; e `Σ kwh_programavel_por_posto` = `consumo_programavel_kwh`.
- `test_resumo_em_texto_cita_cada_aparelho`: cada nome aparece no texto.
- `test_curva_e_picos` (`test_planejamento.py`): `curva_potencia` e `picos`.
- `test_habitual_invalido_nao_gera_economia_e_aparece_nas_explicacoes`, `test_sem_habitual_completo_nao_inventa_economia`: itens de `explicar_resultado`.

## 6. Como alterar

- **Mudar a redação das frases:** edite `resumo_em_texto` (somente apresentação).
- **Mudar o intervalo de 30 min:** ajuste `// 30` e `/ 2000.0` (ver `03_PROLOG_fatos.md`, seção 7).
