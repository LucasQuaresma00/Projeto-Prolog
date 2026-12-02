# 17 — `python/data/inmetro.py` — Importador do catálogo (PBE/INMETRO)

## 1. Objetivo

Lê e normaliza o **catálogo de equipamentos**, com potência (W) ou consumo mensal (kWh/mês), **classe de eficiência** (A+++, A, B…), categoria e fonte. Duas entradas:

1. `ler_catalogo_csv` — o CSV padronizado do projeto (`datasets/catalogo_equipamentos.csv`);
2. `ler_pbe_csv` — um CSV exportado do PBE, mapeando colunas por **aliases**.

**Onde fica:** `python/data/inmetro.py` (117 linhas).

> **Honestidade sobre os dados:** o PBE não tem API estável e as tabelas variam por categoria. O CSV do projeto foi montado com **linhas reais** das tabelas PBE enviadas (geladeira, frigobar, ar-condicionado, lavadora, ventilador); chuveiro e TV são **referências genéricas** e ficam marcados como "Sem classe no PBE". `ler_pbe_csv` só foi validado com CSVs sintéticos dos testes — ajuste `ALIASES_PBE` se a planilha real tiver outros nomes de coluna.

## 2. Código comentado

### 2.1 Campos padronizados

```python
CAMPOS = ["tipo","fabricante","modelo","potencia_w","capacidade","consumo_kwh_mes",
          "classe_eficiencia","categoria","duracao_tipica_min","fonte","data_atualizacao"]
```

### 2.2 `numero()` — converte texto em número

| Entrada | Saída |
|---|---|
| `"1.234,56"` | `1234.56` |
| `"1234,56"` | `1234.56` |
| `"1234.56"` | `1234.56` |
| `""`, `"-"`, `"n/d"`, `"nan"` | `None` |

Regra: se há vírgula, ela é o decimal e os pontos são milhar.

### 2.3 `ler_catalogo_csv`

```python
for lin in _abrir(caminho):
    reg = {c: (lin.get(c) or "").strip() or None for c in CAMPOS}
    for c in ("potencia_w","consumo_kwh_mes","duracao_tipica_min"): reg[c] = numero(reg[c])
    if not reg["tipo"] or not reg["modelo"]: raise ValueError(...)
    if reg["potencia_w"] is None and reg["consumo_kwh_mes"] is None: raise ValueError(...)
    reg["categoria"] = reg["categoria"] or "flexivel"
```

Regras: **tipo e modelo obrigatórios**; é preciso **potência OU consumo mensal**; categoria padrão `flexivel`. Erros apontam a linha problemática.

### 2.4 `ler_pbe_csv` — CSV exportado do PBE

```python
ALIASES_PBE = {
  "fabricante": ["marca","fabricante","empresa"],
  "modelo": ["modelo","modelo comercial"],
  "potencia_w": ["potencia (w)","potencia","potência (w)","potência"],
  "consumo_kwh_mes": ["consumo (kwh/mes)","consumo (kwh/mês)","consumo","ence (kwh/mes)"],
  "classe_eficiencia": ["classe","classe de eficiencia","classe de eficiência","etiqueta"],
  "capacidade": ["capacidade","volume (l)","capacidade (btu/h)","capacidade (kg)"],
}
```

Cada coluna é procurada por qualquer alias (ignorando maiúsculas). Linha **sem modelo** ou **sem potência e sem consumo** é **ignorada**. `fonte` = `"INMETRO/PBE"`.

### 2.5 `potencia_de_referencia_w` — qual potência entra no planejamento

```python
def potencia_de_referencia_w(reg):
    if reg.get("potencia_w"): return float(reg["potencia_w"])
    return float(reg["consumo_kwh_mes"]) * 1000.0 / (30 * 24)
```

| Caso | Potência usada |
|---|---|
| Tem potência (ar, lavadora, ventilador…) | a própria |
| Só tem consumo mensal (geladeira PBE) | **média** = kWh/mês × 1000 ÷ 720 |

Exemplo: geladeira 44 kWh/mês → 44.000 ÷ 720 = **61,11 W**. Frigobar 12 kWh/mês → 16,67 W.

> **Aproximação assumida:** a geladeira liga e desliga (compressor cicla); a média mensal é a melhor estimativa sem medir. O ar-condicionado PBE informa a potência em **carga total a 35 °C** — a média real é menor.

## 3. Catálogo atual (7 itens)

| Tipo | Modelo | Valor | Classe | Categoria |
|---|---|---|---|---|
| geladeira | BRITÂNIA BRF533ID frost free | 44,0 kWh/mês | A+++ | fixo |
| frigobar | BRITÂNIA BFG85B | 12,0 kWh/mês | A+++ | fixo |
| ar_condicionado | AGRATTO KNICST12F-02 Hi-Wall inverter | 1065 W | A | limitado |
| maquina_lavar | COLORMAQ LCA 12 (12 kg) | 207 W (0,31 kWh/ciclo ÷ 1,5 h) | A | flexível |
| ventilador | ARNO VD40 | 106 W | — | limitado |
| chuveiro | GENÉRICO 5500 W | 5500 W | — | limitado |
| televisao | GENÉRICO TV LED 43" | 100 W | — | limitado |

## 4. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| CSV com `;` ou `,` | delimitador detectado automaticamente |
| UTF-8 com BOM ou Latin-1 | ambos aceitos |
| `45,5` (vírgula) | `45.5` |
| Classe vazia | `None` → a interface mostra "Sem classe no PBE" |
| Linha sem dado utilizável (PBE) | ignorada, não derruba a importação |

## 5. Testes que cobrem

`test_inmetro_catalogo_e_potencia_media` (geladeira A+++ → 61,11 W; chuveiro 5500 W), `test_inmetro_pbe_aliases_e_virgula_decimal` (aliases e linha sem dado), `test_catalogo_traz_classe_de_eficiencia_do_pbe`.

## 6. Como acrescentar equipamentos ao catálogo

**Opção A — editar o CSV** (`datasets/catalogo_equipamentos.csv`), uma linha por aparelho, e rodar `python -m python.cli init`.

**Opção B — importar uma planilha do PBE:**

```python
from python.data import inmetro
from python.database import store
regs = inmetro.ler_pbe_csv("pbe_geladeiras.csv", tipo="geladeira", categoria="fixo")
store.inserir_catalogo(store.conectar("dados"), regs)
```

Itens com a mesma chave `(tipo, fabricante, modelo)` são **atualizados**, não duplicados.
