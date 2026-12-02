# 16 — `python/data/aneel.py` — Importador de tarifas e bandeiras (ANEEL)

## 1. Objetivo

Lê o CSV de **tarifas homologadas** da ANEEL (Dados Abertos) e o transforma em registros **normalizados**: preço em **R$/kWh (TE + TUSD)**, com distribuidora, modalidade, posto, vigência e fonte. Também lê CSVs de bandeiras.

**Onde fica:** `python/data/aneel.py` (165 linhas).

## 2. O formato do arquivo da ANEEL

- Delimitador **`;`**, decimal **`,`**, textos entre aspas.
- Preços em **R$/MWh** (por isso a conversão ÷ 1000).
- Colunas relevantes: `SigAgente` (distribuidora), `DatInicioVigencia`, `DatFimVigencia`, `DscBaseTarifaria`, `DscSubGrupo`, `DscModalidadeTarifaria`, `DscClasse`, `DscSubClasse`, `DscDetalhe`, `NomPostoTarifario`, `DscUnidadeTerciaria`, `VlrTUSD`, `VlrTE`.
- O arquivo real tem **2 bases**: `Tarifa de Aplicação` (o que o consumidor paga; **é a que o projeto usa**) e `Base Econômica` (referência, ignorada).

## 3. Código comentado

### 3.1 Mapa de colunas com aliases

```python
COL = {"distribuidora": ["SigAgente", "NomAgente", "Distribuidora"],
       "subgrupo": ["DscSubGrupo", "Subgrupo"], ... }

def _col(lin, campo):
    for nome in COL[campo]:
        if nome in lin and lin[nome] not in (None, ""): return lin[nome].strip()
    return None
```

Cada campo lógico aceita **vários nomes de coluna** — se a ANEEL renomear uma coluna, basta acrescentar um alias.

### 3.2 Leitura robusta

```python
def _ler(caminho):
    raw = Path(caminho).read_bytes()
    for enc in ("utf-8-sig", "latin-1"): ...          # tenta UTF-8 (com BOM) e depois Latin-1
    delim = ";" if primeira.count(";") > primeira.count(",") else ","   # detecta o delimitador
    return list(csv.DictReader(io.StringIO(texto), delimiter=delim))
```

### 3.3 Normalização de datas e números

- `_data`: aceita `AAAA-MM-DD` **ou** `dd/mm/aaaa`.
- `numero` (em `inmetro.py`): `"1.234,56"` / `"1234,56"` / `"1234.56"` → `float`; vazio/`n/d`/`-` → `None`.
- `_sem_acento`: compara textos ignorando acentos e maiúsculas (`"Intermediário"` = `"intermediario"`).

### 3.4 `ler_tarifas` — a função principal

```python
ler_tarifas(caminho, unidade_preco, distribuidora=None, subgrupo="B1",
            subclasse="residencial", fonte=FONTE_TARIFAS, base="Tarifa de Aplicação")
```

> **`unidade_preco` é obrigatória e explícita** (`"R$/MWh"`, `"R$/kWh"` ou `"R$/100kWh"`). Esquecê-la dá `TypeError`; valor desconhecido dá `ValueError`. Isso evita o erro clássico de interpretar R$/MWh como R$/kWh (resultado 1000× maior).

**Filtros aplicados (uma linha só entra se passar por todos):**

| Filtro | Descarta |
|---|---|
| subgrupo = `B1` | B3, A4 etc. |
| subclasse = `residencial` | baixa renda, rural… |
| distribuidora (se informada) | outras distribuidoras |
| base = `Tarifa de Aplicação` | `Base Econômica` |
| detalhe = `Não se aplica` | SCEE, APE, geração… |
| modalidade ∈ {convencional, branca} | outras |
| unidade MWh/kWh | linhas em R$/kW (demanda) |
| TE e TUSD numéricos | linhas incompletas |
| posto reconhecido | postos desconhecidos |
| convencional ⇔ posto único | convencional com posto / branca sem posto |

**Cálculo:**

```python
"te_kwh": te * fator, "tusd_kwh": tusd * fator, "preco_kwh": (te + tusd) * fator
# fator = 1/1000 para R$/MWh
```

**Mapeamento de postos:** `Ponta→ponta`, `Intermediário→intermediario`, `Fora ponta→fora_ponta`, `Não se aplica→unico`.

### 3.5 `ler_bandeiras`

Lê `competência`, `bandeira` e `adicional`; normaliza o nome (`Vermelha Patamar 1` → `vermelha_p1`) e devolve `competencia` como `AAAA-MM`.

## 4. Exemplo real (Equatorial PA, REH 3.608/2026)

Linha do CSV (valores em R$/MWh) → registro normalizado:

```
TUSD 573,38  +  TE 271,76  (Fora ponta, MWh)
→ te_kwh = 0.27176 ; tusd_kwh = 0.57338 ; preco_kwh = 0.84514
```

Todos os valores finais conferidos com os documentos da distribuidora:

| Distribuidora | Posto | R$/kWh |
|---|---|---|
| EQUATORIAL PA | convencional | 1,04322 |
| EQUATORIAL PA | fora ponta | 0,84514 |
| EQUATORIAL PA | intermediário | 1,41108 |
| EQUATORIAL PA | ponta | 2,18303 |
| CEEE-D | convencional | 1,00431 |
| CEEE-D | fora ponta | 0,84037 |
| CEEE-D | intermediário | 1,29645 |
| CEEE-D | ponta | 1,97025 |

## 5. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| CSV com vírgula e datas `01/01/2026` | lido corretamente (teste dedicado) |
| CSV com latin-1 | decodificado |
| Linha sem vigência | descartada depois por `store.inserir_tarifas` |
| Unidade trocada | resultado 1000× diferente → por isso é obrigatória |

## 6. Testes que cobrem

`test_aneel_tarifas_filtra_e_normaliza` (descarta B3, linha em R$/kW e baixa renda), `test_aneel_unidade_e_obrigatoria_e_validada`, `test_aneel_bandeiras`, `test_aneel_csv_virgula_e_data_brasileira`, `test_importador_real_confere_com_prints_do_site`, `test_tarifas_do_csv_batem_com_os_documentos_da_distribuidora`.

## 7. Como atualizar as tarifas

1. Baixe o CSV mais recente em *dadosabertos.aneel.gov.br* (conjunto "tarifas homologadas das distribuidoras").
2. Gere um recorte B1 residencial (ou use o arquivo completo — os filtros fazem o recorte).
3. Coloque em `datasets/` e ajuste o caminho em `seed.py` se mudar o nome.
4. Rode `python -m python.cli init`.
5. Confira 2–3 valores com o site da distribuidora.
