# 11 — `python/services/cenario.py` — Monta o cenário do motor

## 1. Objetivo

Transforma **dados da residência** (armazenados em JSON) em **uma requisição** pronta para o Prolog, e junta **avisos** e **fontes** para exibição. É puro **preparo de dados**: nenhuma decisão de planejamento.

**Onde fica:** `python/services/cenario.py` (247 linhas).

## 2. Funções

| Função | Papel |
|---|---|
| `montar_requisicao(conn, residencia_id, dia, mes_ref, motor, modalidade, bandeira)` | principal: devolve `(requisição, meta)` |
| `data_de_referencia(mes_ref)` | decide a data usada para escolher a tarifa vigente |
| `uso_a_partir_do_catalogo(item, **sobrescritas)` | valores padrão de um item do catálogo para criar um uso |
| `_ids(rotulo, quantidade)` | gera ids únicos quando há mais de uma unidade |
| `_tarifa(...)`, `_preco(t)` | tarifa vigente (ou a mais próxima, com aviso); preço arredondado em 5 casas |
| `_equipamentos(conn, rid, meta)` | extraída de `montar_requisicao`: usos → equipamentos do motor + mapa rótulo → ids + avisos de arredondamento |
| `tarifa_e_faixas_do_cenario(res)` | `(preços da Tarifa Branca, faixas, ilustrativo?)` do cenário, com os padrões ilustrativos de `seed` como reserva |
| `validar_cenario(conn, rid)` | validação de **dados** antes do motor; devolve `[(área, mensagem)]` |
| `horarios_dos_postos(faixas)` / `faixas_dos_horarios(...)` | conversão entre faixas do motor e os 4 horários do formulário |
| `montar_requisicao_cenario(conn, rid)` | requisição do **cenário de planejamento** (usada pela interface atual) |
| `DadosAusentes` | exceção para dados faltantes |

## 3. Código comentado

### 3.1 Data de referência da tarifa

```python
def data_de_referencia(mes_ref: str) -> str:
    hoje = date.today()
    if mes_ref == hoje.strftime("%Y-%m"):
        return hoje.isoformat()                       # mês atual → hoje
    a, m = map(int, mes_ref.split("-"))
    return date(a, m, calendar.monthrange(a, m)[1]).isoformat()   # outro mês → último dia
```

**Por que?** As tarifas têm **vigência** (`2026-09-18` a `2027-08-06`, por exemplo). Para o mês atual usa-se hoje; para outros meses, o último dia do mês.

| `mes_ref` | Hoje | Resultado |
|---|---|---|
| `2026-11` | 2026-11-26 | `2026-11-26` |
| `2026-10` | 2026-11-26 | `2026-10-31` |

### 3.2 IDs para quantidade > 1

```python
def _ids(rotulo, quantidade):
    return [rotulo] if quantidade == 1 else [f"{rotulo}_{i}" for i in range(1, quantidade + 1)]
```

`("tv", 2)` → `["tv_1", "tv_2"]`. Cada unidade vira uma **tarefa independente** no motor (podem ser escalonadas em horários diferentes).

### 3.3 `montar_requisicao` — passo a passo

1. **Residência**: `store.obter_residencia`; se não existe → `DadosAusentes`.
2. **Mês e modalidade**: `mes_ref` padrão = mês atual; `modalidade` pode ser sobrescrita (usado na tela "Comparar tarifas" da interface legada e na CLI).
3. **Distribuidora obrigatória** (senão `DadosAusentes`).
4. **Tarifa vigente**:
   - Convencional → `store.tarifa_vigente(..., "convencional", "unico", data_ref)`.
   - Branca → busca os 3 postos (`fora_ponta`, `intermediario`, `ponta`). Se não há tarifa vigente na data, usa a **mais próxima** (`store.tarifa_proxima`, até 366 dias de distância) e acrescenta o aviso "Mes … fora da vigencia das tarifas … usada a tarifa mais proxima como aproximacao."; só se nem isso existir → `DadosAusentes("sem tarifa branca (...) vigente...")`.
   - O preço de cada posto é arredondado em 5 casas (`_preco`), evitando ruído de ponto flutuante.
   - Branca também chama `pdata.faixas_de(distribuidora, faixas_da_residencia)` para obter os horários de ponta e **a origem** (aproximado, padrão ANEEL…).
5. **Bandeira**:
   - Se o argumento `bandeira` foi informado: valida em `ADICIONAL_KWH` (senão `DadosAusentes`).
   - Senão tenta `store.bandeira_do_mes`; se não há → **adicional 0** + aviso "Bandeira de … nao informada".
6. **Aviso de dados ILUSTRATIVOS**: se alguma fonte contiver "ILUSTRATIVO" → aviso para trocar pelos valores oficiais.
7. **Equipamentos** (`_equipamentos`): para cada `uso` do banco, expande em `quantidade` unidades; campos de janela viram padrão 0..1440 se ausentes; `dias` vira lista.
8. **Avisos de arredondamento**:
   - potência fracionária → "`geladeira: 61.1 W arredondado para 61 W no motor.`" (usa `int(x+0.5)` para ser idêntico ao `round/1` do Prolog);
   - duração não múltipla de 30 → "`... contada como N min`".
9. **Incompatibilidades** entre **rótulos** viram pares entre **ids** (produto cartesiano, caso haja quantidade > 1).
10. Monta e devolve `req` e `meta`.

### 3.4 Estrutura devolvida (exemplo real — residência de demonstração, bandeira amarela)

```json
{
  "motor": "clpfd", "dia": "util", "modalidade": "branca",
  "tarifa": {
    "branca": { "fora_ponta": 0.84514, "intermediario": 1.41108, "ponta": 2.18303 },
    "faixas": [
      { "posto": "intermediario", "ini_min": 840, "fim_min": 930 },
      { "posto": "ponta",         "ini_min": 930, "fim_min": 1080 }
    ]
  },
  "bandeira_adicional": 0.01885,
  "limite_potencia_w": 8000,
  "equipamentos": [
    { "id": "geladeira", "nome": "Geladeira", "potencia_w": 61.1, "categoria": "fixo" },
    { "id": "maquina_lavar", "nome": "Máquina de lavar", "potencia_w": 207.0, "categoria": "flexivel",
      "duracao_min": 90, "janela_ini_min": 480, "janela_fim_min": 1320,
      "dias": ["util","fim_semana"], "habitual_inicio_min": 960 },
    { "id": "ar_condicionado", "nome": "Ar-condicionado", "potencia_w": 1065.0, "categoria": "flexivel",
      "duracao_min": 240, "janela_ini_min": 900, "janela_fim_min": 1380,
      "dias": ["util","fim_semana"], "habitual_inicio_min": 960 },
    { "id": "chuveiro", "nome": "Chuveiro elétrico", "potencia_w": 5500.0, "categoria": "flexivel",
      "duracao_min": 30, "janela_ini_min": 960, "janela_fim_min": 1260,
      "dias": ["util","fim_semana"], "habitual_inicio_min": 1020 }
  ],
  "incompativeis": []
}
```

`meta`:

```json
{
  "avisos": [
    "Horarios de ponta/intermediario: relogio da EQUATORIAL PA (aproximado).",
    "geladeira: 61.1 W arredondado para 61 W no motor."
  ],
  "fontes": [
    "ANEEL Dados Abertos - tarifas homologadas (Tarifa de Aplicacao, B1 residencial) (vigencia 2026-09-18 a 2027-08-06)",
    "Horarios de ponta: relogio da EQUATORIAL PA (aproximado)",
    "Bandeira amarela: Valores de bandeira do site da distribuidora (REH 3.619/2026); confira na ANEEL"
  ]
}
```

> **Curiosidade (ponto flutuante):** o preço da ponta pode aparecer como `2.1830299999999996` em vez de `2.18303` (soma TE+TUSD em ponto flutuante). Não é erro: o Prolog converte com `round(V × 10⁶)` e obtém exatamente `2183030`.

### 3.5 `uso_a_partir_do_catalogo`

```python
def uso_a_partir_do_catalogo(item, **sobrescritas) -> dict:
    base = {"nome": item["modelo"], "categoria": item["categoria"],
            "potencia_w": round(potencia_de_referencia_w(dict(item)), 1),
            "duracao_min": item["duracao_tipica_min"], "catalogo_id": item["id"]}
    base.update(sobrescritas)
    return base
```

Usado pela interface **legada** (`app_legado.py`) no diálogo "Adicionar equipamento" para **preencher** potência/duração a partir do catálogo. Para a geladeira (44 kWh/mês, sem potência), `potencia_de_referencia_w` devolve a **potência média 61,1 W**.

### 3.6 Cenário de planejamento (interface atual)

Funções usadas por `app.py`; só preparam e validam dados (a viabilidade é decidida pelo Prolog).

**`tarifa_e_faixas_do_cenario(res)`**: lê `res["tarifa_branca"]` e `res["faixas"]`; se ausentes, usa `seed.TARIFA_BRANCA_ILUSTRATIVA` e `seed.FAIXAS_ILUSTRATIVAS`. Aceita faixas em tupla ou dict. O terceiro valor é `res["tarifa_ilustrativa"]` (ou `True` se não houver `tarifa_branca`).

**`validar_cenario(conn, rid)`** devolve lista de `(área, mensagem)`, com área `"equipamentos"` ou `"configuracoes"`:

| Área | Mensagem |
|---|---|
| equipamentos | "Cadastre ao menos um equipamento antes de otimizar." (ignora cargas `fixo`) |
| equipamentos | "{nome}: a potência deve ser maior que zero." / "{nome}: informe a duração." |
| equipamentos | "{nome}: a janela permitida é inválida (o início deve ser anterior ao fim)." (exige `0 ≤ ini < fim ≤ 1440`) |
| configuracoes | "Defina o limite máximo de potência em Configurações." |
| configuracoes | "O preço do posto … deve ser maior que zero." (três postos) |
| configuracoes | "Há um horário de posto tarifário inválido." / "Os horários dos postos tarifários não podem se sobrepor." |
| configuracoes | "Cenário N não encontrado." |

**`horarios_dos_postos(faixas)`** → `{inter_ini, ponta_ini, ponta_fim, inter_fim}` em minutos (o intermediário é o trecho antes da ponta mais o trecho depois dela; o restante é fora de ponta); `{}` se não houver ponta. **`faixas_dos_horarios(inter_ini, ponta_ini, ponta_fim, inter_fim)`** é o inverso, exige `0 ≤ inter_ini ≤ ponta_ini < ponta_fim ≤ inter_fim ≤ 1440` (senão `ValueError`) e não gera faixa de tamanho zero.

**`montar_requisicao_cenario(conn, rid)`** monta sempre: `motor="clpfd"`, `dia="util"`, `modalidade="branca"`, `bandeira_adicional=0.0`, `tarifa.branca` com os preços (5 casas) e `tarifa.faixas` do cenário, `limite_potencia_w` da residência e os equipamentos de `_equipamentos`. Se os valores são ilustrativos, `meta["avisos"]` recebe "Tarifas ILUSTRATIVAS (não oficiais): ajuste em Configurações para a sua distribuidora." e `meta["fontes"]` fica vazio. Residência inexistente → `DadosAusentes`.

## 4. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| Residência inexistente | `DadosAusentes("residencia N nao encontrada")` |
| Sem distribuidora | `DadosAusentes("residencia sem distribuidora definida")` |
| Sem tarifa vigente na data | usa a mais próxima (≤ 366 dias) com aviso; se não houver nenhuma → `DadosAusentes("sem tarifa branca (ponta) vigente em 2030-01 para ...")` |
| Bandeira inválida | `DadosAusentes("bandeira invalida: ... (use [...])")` |
| `quantidade = 2` | 2 tarefas `x_1`, `x_2`; nome "Nome (x_1)" |
| Uso não-fixo sem duração | `DadosAusentes("<rotulo>: duracao nao informada")` |
| Convencional | **não** envia `faixas` (não há postos) |

## 5. Testes que cobrem

| Teste | Verifica |
|---|---|
| `test_cenario_a_partir_do_banco_reproduz_o_exemplo` | o cenário montado do banco gera o plano esperado |
| `test_vigencia_usa_hoje_no_mes_atual_e_fim_do_mes_nos_demais` | `data_de_referencia` |
| `test_vigencia_novembro_pega_tarifa_nova_da_ceee` | seleção da vigência correta |
| `test_quantidade_e_incompatibilidade_expandem` | `_ids` e produto de incompatibilidades |
| `test_dados_ausentes` | exceções |
| `test_sem_bandeira_informada_gera_aviso` | aviso de bandeira |
| `test_avisa_duracao_nao_multipla_de_30` | aviso de duração |
| `test_fora_da_vigencia_usa_tarifa_proxima_com_aviso` | tarifa mais próxima e aviso |
| `test_precos_sem_ruido_de_ponto_flutuante` | arredondamento de 5 casas |
| `test_validacao_de_dados_antes_do_motor`, `test_horarios_dos_postos_ida_e_volta`, `test_precos_e_horarios_editados_chegam_ao_motor` (`test_planejamento.py`) | validação, conversão de horários e envio ao motor |

## 6. Como alterar

- **Nova fonte de preço (ex.: planos de outra modalidade):** busque-a aqui e preencha `tarifa` no formato do contrato (ver página 02).
- **Novo aviso ao usuário:** acrescente em `meta["avisos"]`; a interface atual os exibe no expander "Avisos sobre os dados".
