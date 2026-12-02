# 21 — `datasets/` e arquivos de configuração

## 1. Objetivo

Descreve os **arquivos de dados** que alimentam o sistema, de onde vieram e como atualizá-los.

```
datasets/
├── catalogo_equipamentos.csv           catálogo curado (PBE/INMETRO + referências)
└── tarifas_aneel_B1_residencial.csv    recorte B1 residencial do arquivo oficial da ANEEL
estudo/                                 cenário e script do estudo guiado (doc 24)
dados/                                  pasta de dados gerada (catalogo.json, tarifas.json, residencias.json)
tests/fixtures/
├── tarifas_exemplo_ILUSTRATIVO.csv     SÓ para testes do importador
└── bandeiras_exemplo_ILUSTRATIVO.csv   SÓ para testes do importador
.streamlit/config.toml                  tema do Streamlit
requirements.txt                        dependências Python
```

---

## 2. `datasets/catalogo_equipamentos.csv`

**Formato:** CSV com vírgula; cabeçalho:

```
tipo,fabricante,modelo,potencia_w,consumo_kwh_mes,categoria,duracao_tipica_min,fonte
```

| Coluna | Significado | Obrigatório |
|---|---|---|
| `tipo` | tipo do aparelho (`geladeira`, `ar_condicionado`…) — rótulo e chave de busca | sim |
| `fabricante` | marca | não |
| `modelo` | modelo | sim |
| `potencia_w` | potência em W | **ou** `consumo_kwh_mes` |
| `consumo_kwh_mes` | consumo mensal (geladeiras) | **ou** `potencia_w` |
| `categoria` | `flexivel` (programável) ou `fixo`; `limitado` ainda é aceito e tratado como `flexivel` | padrão `flexivel` |
| `duracao_tipica_min` | duração típica por uso | para não-fixos |
| `fonte` | origem do dado (**texto explicativo**) | sim |

**Conteúdo atual (7 linhas)** (os valores de classe de eficiência, capacidade e data foram removidos do CSV e do sistema, doc 27):

| tipo | modelo | valor | categoria | duração |
|---|---|---|---|---|
| geladeira | BRITÂNIA BRF533ID frost free | 44,0 kWh/mês | fixo | — |
| frigobar | BRITÂNIA BFG85B | 12,0 kWh/mês | fixo | — |
| ar_condicionado | AGRATTO KNICST12F-02 split Hi-Wall inverter | 1065 W | flexível | 240 |
| maquina_lavar | COLORMAQ LCA 12 (12 kg) | 207 W | flexível | 90 |
| ventilador | ARNO VD40 mesa 40 cm 3 velocidades | 106 W | flexível | 240 |
| chuveiro | GENERICO Chuveiro elétrico 5500 W (referência) | 5500 W | flexível | 30 |
| televisao | GENERICO TV LED 43 pol (referência) | 100 W | flexível | 240 |

**Origem e ressalvas (guardadas na coluna `fonte`):**

- Geladeira/frigobar: tabela PBE de refrigeradores (31/12/2025); potência média = kWh/mês ÷ 720 h.
- Ar-condicionado: PBE, **potência consumida a 35 °C em carga total** (a média real é menor porque o compressor cicla).
- Lavadora: PBE (edição 2022), **0,31 kWh por ciclo**; "potência equivalente" = 0,31 kWh ÷ 1,5 h = 207 W; a duração do ciclo (90 min) é **premissa**.
- Ventilador: 106 W na velocidade média; a classificação do ventilador é numérica (sem letra).
- Chuveiro e TV: **referências genéricas** ("não consta nas tabelas PBE enviadas").

> Este catálogo **não é a base completa** do PBE (que tem milhares de modelos). É uma amostra real e rastreável; a interface avisa isso no rodapé.

---

## 3. `datasets/tarifas_aneel_B1_residencial.csv`

**Origem:** arquivo oficial *"tarifas-homologadas-distribuidoras-energia-eletrica.csv"* (ANEEL Dados Abertos), recortado para **B1 residencial / Tarifa de Aplicação / Convencional e Branca** de duas distribuidoras.

**Formato:** `;` como delimitador, textos entre aspas, decimais com vírgula, preços em **R$/MWh**. Colunas principais: `SigAgente`, `DscREH`, `DatInicioVigencia`, `DatFimVigencia`, `DscBaseTarifaria`, `DscSubGrupo`, `DscModalidadeTarifaria`, `DscClasse`, `DscSubClasse`, `DscDetalhe`, `NomPostoTarifario`, `DscUnidadeTerciaria`, `VlrTUSD`, `VlrTE`.

**Conteúdo (8 linhas):**

| Distribuidora | REH | Vigência | Modalidade/Posto | TE+TUSD (R$/kWh) |
|---|---|---|---|---|
| EQUATORIAL PA | 3.608/2026 | 2026-09-18 a 2027-08-06 | Convencional | 1,04322 |
| | | | Branca – Fora ponta | 0,84514 |
| | | | Branca – Intermediário | 1,41108 |
| | | | Branca – Ponta | 2,18303 |
| CEEE-D | 3.619/2026 | 2026-11-22 a 2027-11-21 | Convencional | 1,00431 |
| | | | Branca – Fora ponta | 0,84037 |
| | | | Branca – Intermediário | 1,29645 |
| | | | Branca – Ponta | 1,97025 |

Validação: os 8 valores foram conferidos com o PDF "EQTL-PA Tabela Agências" e com os prints do site da CEEE-D (teste `test_tarifas_do_csv_batem_com_os_documentos_da_distribuidora`).

**Atenção:** o arquivo oficial **não traz os horários** de ponta nem a cor da bandeira do mês — por isso existem `postos.py` e `bandeiras.py`.

---

## 4. `tests/fixtures/*_ILUSTRATIVO.csv`

Dados **inventados** (distribuidora "EXEMPLO", 0,80/0,65/0,95/1,40 R$/kWh) usados **apenas** para testar o importador (filtros, unidades, datas). **Nunca** devem alimentar o sistema real; o nome do arquivo contém `ILUSTRATIVO` e a interface emite aviso se alguma fonte contiver essa palavra.

---

## 5. `.streamlit/config.toml`

```toml
[theme]
base = "dark"
primaryColor = "#3B82F6"            # azul das ações
backgroundColor = "#111827"         # fundo
secondaryBackgroundColor = "#1F2937"# cartões e barra lateral
textColor = "#F3F4F6"
font = "sans serif"

[client]
toolbarMode = "minimal"
```

---

## 6. `requirements.txt`

```
pandas>=2.0
streamlit>=1.50
pytest>=8.0
# Requer tambem SWI-Prolog >= 9 instalado (comando `swipl` no PATH)
```

`altair` vem junto com o Streamlit. O **SWI-Prolog não é pacote Python**: é instalado à parte.

---

## 7. Rotina de atualização de dados

| Quando | O que fazer |
|---|---|
| ANEEL publica nova resolução tarifária | baixar o CSV, substituir `tarifas_aneel_B1_residencial.csv`, rodar `python -m python.cli init` |
| Adicionar aparelho real ao catálogo | nova linha no CSV de catálogo (ou `ler_pbe_csv`), rodar `init` |
| Horário de ponta mudou/foi confirmado | editar `python/data/postos.py` (CLI) ou, na interface, a página **Configurações** (grava `faixas` no cenário) |
| Adicional de bandeira reajustado | editar `python/data/bandeiras.py` |
| Começar do zero | apagar a pasta `dados/` e rodar `init` |
