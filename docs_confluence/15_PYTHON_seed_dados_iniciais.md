# 15 — `python/database/seed.py` — Carga inicial e residência de demonstração

## 1. Objetivo

Popula a pasta de dados na **primeira execução**: catálogo PBE, tarifas oficiais da ANEEL, uma **residência de demonstração** (para a CLI) e o **cenário de planejamento** usado pela interface atual.

**Onde fica:** `python/database/seed.py` (78 linhas).

## 2. Quando é chamado

- `python -m python.cli init`;
- `app.py → conexao()` chama **`garantir_cenario_planejamento`** (seção 3.3) a cada execução; **não** chama `carregar_dados_base` nem `criar_residencia_demo` (a interface atual não usa o catálogo nem a residência demo; ela só precisa do cenário).

## 3. Código comentado

### 3.1 `carregar_dados_base(conn)`

```python
cat = inmetro.ler_catalogo_csv(DATASETS / "catalogo_equipamentos.csv")
novos = {(c["tipo"], c["fabricante"], c["modelo"]) for c in cat}
with store._LOCK:
    antigo = conn.ler("catalogo.json", [])
    conn.gravar("catalogo.json", [c for c in antigo
                                  if c["fabricante"] != "GENERICO"
                                  or (c["tipo"], c["fabricante"], c["modelo"]) in novos])
tar = aneel.ler_tarifas(DATASETS / "tarifas_aneel_B1_residencial.csv",
                        unidade_preco="R$/MWh", fonte=FONTE_ANEEL)
return {"catalogo": store.inserir_catalogo(conn, cat),
        "tarifas":  store.inserir_tarifas(conn, tar)}
```

Passo a passo:

1. Lê o **catálogo curado** (`datasets/catalogo_equipamentos.csv`).
2. **Remove itens genéricos antigos** que não estão mais no CSV (migração: quem tinha o catálogo de exemplo anterior não fica com itens duplicados/obsoletos). Itens de fabricante `GENERICO` que ainda existem no CSV (chuveiro, TV) são mantidos.
3. Lê as **tarifas oficiais** (`tarifas_aneel_B1_residencial.csv`) informando **explicitamente** a unidade `R$/MWh` — o arquivo da ANEEL vem em R$/MWh e o importador converte para R$/kWh.
4. Insere (ou atualiza) catálogo e tarifas; devolve as contagens: `{'catalogo': 7, 'tarifas': 8}`.

> **Não carrega bandeiras**: a ANEEL decide a cor de cada mês e o CSV de tarifas não traz isso. O usuário escolhe a bandeira na tela (ou compara as 4).

### 3.2 `criar_residencia_demo(conn)`

```python
rid = store.criar_residencia(conn, "Residência de demonstração", distribuidora="EQUATORIAL PA",
                             modalidade="branca", limite_potencia_w=8000)
por_tipo = {r["tipo"]: r for r in store.buscar_catalogo(conn)}
```

Cria a residência e adiciona os aparelhos **a partir do catálogo**:

| Rótulo | Categoria | Potência | Duração | Janela | Habitual |
|---|---|---|---|---|---|
| `geladeira` | fixo | 61,1 W (média: 44 kWh/mês ÷ 720 h) | — | — | — |
| `maquina_lavar` | flexível | 207 W | 90 min | 08:00–22:00 | 16:00 |
| `ar_condicionado` | limitado | 1065 W | 240 min | 15:00–23:00 | 16:00 |
| `chuveiro` | limitado | 5500 W | 30 min | 16:00–21:00 | 17:00 |

Os **horários habituais caem na ponta** (15:30–18:00 na Equatorial PA) de propósito: assim a demonstração mostra uma **economia real** ao deslocar para fora ponta. Limite de potência: **8000 W**.

### 3.3 `garantir_cenario_planejamento(conn)` e os padrões ilustrativos

```python
TARIFA_BRANCA_ILUSTRATIVA = {"fora_ponta": 0.60, "intermediario": 0.95, "ponta": 1.45}
FAIXAS_ILUSTRATIVAS = [intermediário 17:00–18:00, ponta 18:00–21:00, intermediário 21:00–22:00]
```

Devolve o id do cenário usado pela interface. Procura uma residência com `cenario_planejamento` verdadeiro; se existir, devolve seu id sem mudar nada. Senão cria a **"Cenário de demonstração"** (modalidade branca, limite **6000 W**), grava `cenario_planejamento=True`, `tarifa_ilustrativa=True`, `tarifa_branca` e `faixas` ilustrativas e adiciona 4 equipamentos programáveis (`flexivel`, só dia `util`):

| Rótulo | Potência | Duração | Janela | Habitual |
|---|---|---|---|---|
| `chuveiro` | 5500 W | 30 min | 16:00–22:00 | 18:00 |
| `maquina_lavar` | 1000 W | 90 min | 08:00–22:00 | 19:00 |
| `ferro` | 1200 W | 60 min | 09:00–21:00 | 19:30 |
| `ar_condicionado` | 1100 W | 180 min | 15:00–23:00 | 18:30 |

Os valores são **ilustrativos, não oficiais** (a interface os marca como tal até o usuário salvar suas configurações). **Não altera residências antigas**: se `cli init` já criou a residência 1, o cenário nasce como uma **nova residência** (id 2) na primeira abertura da interface; a CLI continua usando a residência 1 por padrão (`--residencia`).

## 4. Resultado real do `init`

```
$ python -m python.cli init
Pasta de dados dados: {'catalogo': 7, 'tarifas': 8}; residencia de demonstracao id=1
```

## 5. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| Rodar `init` duas vezes | catálogo/tarifas são **atualizados** (sem duplicar); a residência **não** é recriada (só cria se não houver nenhuma) |
| Abrir a interface | cria o cenário de planejamento se nenhuma residência o tiver; `init` **não** o cria |
| Abrir a interface várias vezes | idempotente: `test_cenario_padrao_e_idempotente_e_nao_mexe_em_residencias_antigas` |
| Catálogo antigo com itens GENERICO obsoletos | removidos na carga |
| Usuário já editou a residência | preservada |

## 6. Testes que cobrem

`conn` (fixture de testes) chama `carregar_dados_base`; `test_tarifas_oficiais_carregadas_e_conferidas_com_o_site`, `test_catalogo_traz_classe_de_eficiencia_do_pbe`, `test_cenario_a_partir_do_banco_reproduz_o_exemplo`, `test_cli_ponta_a_ponta`.

## 7. Como alterar

- **Mudar a residência de demonstração (CLI):** altere a lista de tuplas em `criar_residencia_demo`.
- **Mudar o cenário da interface:** altere a lista em `garantir_cenario_planejamento` e os padrões `TARIFA_BRANCA_ILUSTRATIVA`/`FAIXAS_ILUSTRATIVAS` (só vale para dados novos; use a tela Configurações para um cenário existente).
- **Trocar a distribuidora padrão:** mude o argumento `distribuidora=` (precisa existir em `tarifas.json`).
- **Atualizar tarifas quando a ANEEL publicar nova resolução:** substitua `datasets/tarifas_aneel_B1_residencial.csv` e rode `init` (as vigências antigas e novas coexistem; vale a mais recente na data).
