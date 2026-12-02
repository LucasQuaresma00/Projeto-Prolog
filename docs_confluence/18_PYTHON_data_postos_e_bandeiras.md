# 18 — `python/data/postos.py` e `python/data/bandeiras.py`

Dois módulos pequenos, mas **centrais para a conta**: dizem **quando** é ponta/intermediário e **quanto** cada bandeira acrescenta.

---

## Parte A — `python/data/postos.py` (horários de ponta)

### A.1 Objetivo

Guarda os **horários de ponta e intermediário por distribuidora** como **dados** (não como código do motor). O motor recebe-os como `faixa/3`.

### A.2 Código completo

```python
FAIXAS = {
    "EQUATORIAL PA": [("intermediario", 14 * 60, 15 * 60 + 30),
                      ("ponta",         15 * 60 + 30, 18 * 60)],
}

PADRAO = [("intermediario", 17 * 60, 18 * 60),
          ("ponta",         18 * 60, 21 * 60),
          ("intermediario", 21 * 60, 22 * 60)]

def faixas_de(distribuidora, personalizadas=None):
    """Retorna (lista de dicts para o motor, origem textual)."""
    if personalizadas:      # aceita tuplas (posto, ini, fim) ou dicts {posto, ini_min, fim_min}
        fx = [(f["posto"], f["ini_min"], f["fim_min"]) if isinstance(f, dict) else tuple(f) for f in personalizadas]
        origem = "definidas na residencia"
    elif distribuidora in FAIXAS:
        fx, origem = FAIXAS[distribuidora], f"relogio da {distribuidora} (aproximado)"
    else:
        fx, origem = PADRAO, "padrao ANEEL (18-21h) - confirme com a distribuidora"
    return [{"posto": p, "ini_min": i, "fim_min": f} for p, i, f in fx], origem
```

Cada faixa é `(posto, inicio_em_minutos, fim_em_minutos)`; o que não está em nenhuma faixa é **fora ponta**.

### A.3 Ordem de prioridade

| Prioridade | Fonte | `origem` mostrada ao usuário |
|---|---|---|
| 1 | Campo `faixas` **da residência** (tuplas ou dicts; é o que a tela Configurações grava) | "definidas na residencia" |
| 2 | Tabela `FAIXAS` da distribuidora | "relogio da EQUATORIAL PA (aproximado)" |
| 3 | `PADRAO` ANEEL (18–21 h, intermediário 1 h antes e depois) | "padrao ANEEL (18-21h) - confirme com a distribuidora" |

### A.4 Resultado para a Equatorial PA

```
14:00 ─────── 15:30 ─────── 18:00 ───────── 24:00
 fora ponta │ INTERMEDIÁRIO │   PONTA   │  fora ponta
```

Enviado ao motor:

```json
[{"posto":"intermediario","ini_min":840,"fim_min":930},
 {"posto":"ponta","ini_min":930,"fim_min":1080}]
```

> **Atenção — dado aproximado:** esses horários foram **medidos em pixels** no relógio de postos da página da Equatorial (imagem enviada), com precisão ≈ 15 min. O sistema **avisa o usuário** ("relogio da EQUATORIAL PA (aproximado)"). Confirme na página ou na fatura e, se necessário, ajuste `FAIXAS` ou grave `faixas` na residência.
>
> Os horários reais podem ser ligeiramente diferentes; quando confirmados, altere **só este dicionário** — nada mais no sistema precisa mudar.

### A.5 Como adicionar outra distribuidora

```python
FAIXAS["MINHA DISTRIBUIDORA"] = [("intermediario", 17*60, 18*60),
                                 ("ponta",         18*60, 21*60),
                                 ("intermediario", 21*60, 22*60)]
```

(nome e horários acima são **apenas um modelo de formato**; use os valores reais da sua distribuidora, que devem coincidir com o nome em `SigAgente` das tarifas). Faixas **não podem se sobrepor** — o motor rejeita com "faixas de posto se sobrepoem". Os minutos são arredondados ao slot de 30 min (`// 30`).

### A.6 Fim de semana e feriados

Não há tratamento aqui: **o motor** ignora as faixas quando `dia = fim_semana` (tudo fora ponta).

### A.7 Testes

`test_cenario_a_partir_do_banco_reproduz_o_exemplo` (faixas esperadas da Equatorial), `test_postos_vem_das_faixas_e_consumo_por_posto_fecha`, `test_faixas_sobrepostas_sao_rejeitadas`, `test_oraculo_com_faixas_concorda_com_os_dois_motores`.

---

## Parte B — `python/data/bandeiras.py` (adicional por bandeira)

### B.1 Objetivo

Tabela dos **adicionais em R$/kWh** de cada bandeira tarifária. Vale para todo o país (é definida pela ANEEL; a distribuidora apenas aplica).

### B.2 Código completo

```python
ADICIONAL_KWH = {"verde": 0.0, "amarela": 0.01885, "vermelha_p1": 0.04463, "vermelha_p2": 0.07877}
FONTE = "Valores de bandeira do site da distribuidora (REH 3.619/2026); confira na ANEEL"
```

### B.3 Por que a cor não é automática?

A **cor de cada mês** é decidida pela ANEEL no fim do mês anterior e **muda todo mês**; o CSV de tarifas não a contém. Por isso:

- o usuário **escolhe a bandeira** com `--bandeira` na CLI (e no cabeçalho da interface legada). A **interface atual não tem seletor de bandeira**: o cenário de planejamento sempre usa adicional 0 (`bandeira_adicional = 0.0`, `montar_requisicao_cenario`);
- ou o sistema calcula as **quatro** de uma vez (tabela "Custo do mês por bandeira").

Se nenhuma for informada e não houver bandeira no banco, o adicional é **0 (verde)** e o sistema **avisa**.

### B.4 Como a bandeira entra no cálculo

```
preço do slot = tarifa-base (convencional ou do posto) + adicional da bandeira
custo = kWh × preço do slot
```

Ela **não altera o horário escolhido** (soma o mesmo valor a todos os slots). Teste: `bandeira_nao_muda_horarios` e a verificação em `test_cenario_a_partir_do_banco_reproduz_o_exemplo` (a diferença de custo = kWh programável × 0,01885).

### B.5 Atualizando valores

Os adicionais são reajustados periodicamente pela ANEEL. Atualize `ADICIONAL_KWH` e `FONTE` e confirme em *gov.br/aneel → Bandeiras Tarifárias*. Ao usar o mês em que a vigência mudou, o resultado muda automaticamente.

### B.6 Testes

`test_estimar_mes_e_bandeiras` (as 4 bandeiras, ordem crescente de custo), `test_mes_confere_com_calculo_independente[...]` (uma execução por bandeira), `test_sem_bandeira_informada_gera_aviso`.
