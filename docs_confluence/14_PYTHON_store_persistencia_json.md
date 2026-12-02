# 14 — `python/database/store.py` — Persistência em arquivos JSON

## 1. Objetivo

É o "banco de dados" do projeto, feito com **arquivos JSON** (substituiu o SQLite). Guarda catálogo, tarifas, bandeiras, residências (com seus aparelhos e incompatibilidades) e o histórico de planejamentos. Também **valida** os dados na gravação.

**Onde fica:** `python/database/store.py` (350 linhas).

## 2. Estrutura dos arquivos (pasta `dados/`, ou a de `--dados` / `ENERGIA_DADOS`)

```
dados/
├── catalogo.json        lista de equipamentos do catálogo
├── tarifas.json         tarifas com fonte e vigência
├── residencias.json     residências com usos e incompatibilidades embutidos
└── bandeiras.json       (só existe se alguém chamar inserir_bandeiras; o init não o cria)
```

> Você pode **abrir e editar à mão** esses arquivos (UTF-8, indentados, acentos preservados). Um JSON inválido gera `ErroDados` com o caminho do arquivo.

## 3. Garantias de projeto

| Garantia | Como |
|---|---|
| **Gravação atômica** | grava em arquivo temporário (`tempfile.mkstemp`), faz `flush` + `fsync` e só então `os.replace` sobre o original. Falha no meio **não corrompe** o arquivo existente. |
| **Sem cache** | cada operação lê do disco → funciona entre threads do Streamlit e reflete edições manuais. |
| **Lock por processo** | `threading.RLock` serializa leitura-modificação-gravação. |
| **Validação** | categoria, modalidade, posto, potência > 0, unicidade etc. reimplementadas aqui (o SQL fazia isso antes). |
| **Limitação** | **não** protege contra **dois processos** gravando ao mesmo tempo (adequado ao protótipo de uma residência). |

## 4. Código comentado

### 4.1 A classe `Armazenamento`

```python
class Armazenamento:
    def __init__(self, pasta="dados"): self.pasta = Path(pasta)
    def caminho(self, nome): return self.pasta / nome

    def ler(self, nome, padrao):
        p = self.caminho(nome)
        if not p.exists(): return padrao                      # arquivo ainda não existe
        try: return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ErroDados(f"{p} nao e um JSON valido: {exc}") from exc

    def gravar(self, nome, dados):
        p = self.caminho(nome); p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False, indent=2)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp, p)                                 # troca atômica
        except BaseException:
            if os.path.exists(tmp): os.unlink(tmp)             # limpa o temporário
            raise
```

`conn` em todo o projeto **é** uma instância de `Armazenamento` (o nome é herança da antiga camada SQL).

### 4.2 Validadores

```python
def _inteiro(v, nome):     # None passa; 120.0 -> 120; 120.5 ou texto -> ErroDados
def _exige(cond, msg):     # lança ErroDados(msg) se cond for falsa
def _proximo_id(itens):    # max(id) + 1
```

### 4.3 Catálogo

```python
inserir_catalogo(conn, regs)
```

- Exige `tipo` e `modelo`; categoria padrão `flexivel`; `limitado` (legado) é convertido em `flexivel`; categoria inválida → erro.
- Campos guardados: `tipo`, `fabricante`, `modelo`, `potencia_w`, `consumo_kwh_mes`, `categoria`, `duracao_tipica_min`, `fonte`. Classe de eficiência, capacidade e data de atualização **não** são mais guardadas (removidas, doc 27).
- **Chave de unicidade:** `(tipo, fabricante, modelo)`. Se já existe, **atualiza mantendo o id** (não duplica).
- `buscar_catalogo(conn, termo=None, tipo=None)`: filtra por tipo e/ou texto (modelo, fabricante, tipo) e ordena.

### 4.4 Tarifas e bandeiras

```python
inserir_tarifas(conn, regs)       # chave: (distribuidora, subgrupo, modalidade, posto, vigencia_ini)
tarifa_vigente(conn, distribuidora, subgrupo, modalidade, posto, data_iso)
tarifa_proxima(conn, distribuidora, subgrupo, modalidade, posto, data_iso, tolerancia_dias=366)  # -> (tarifa, dias) ou (None, None)
inserir_bandeiras(conn, regs)     # chave: competencia
bandeira_do_mes(conn, competencia)
```

`tarifa_proxima` é o plano B de `cenario._tarifa` quando a data está fora de qualquer vigência: devolve a tarifa cuja vigência está mais perto (até 366 dias) e a distância em dias.

**Vigência:**

```python
cand = [t for t in listar_tarifas(conn)
        if mesma distribuidora/subgrupo/modalidade/posto
        and t["vigencia_ini"] <= data_iso
        and (t["vigencia_fim"] is None or t["vigencia_fim"] >= data_iso)]
return max(cand, key=lambda t: t["vigencia_ini"]) if cand else None
```

Datas ISO (`AAAA-MM-DD`) podem ser comparadas como texto. Se mais de uma tarifa vale na data, **vence a de início mais recente**. Linhas sem `vigencia_ini` são ignoradas ao inserir.

### 4.5 Residências

| Função | Descrição |
|---|---|
| `criar_residencia(conn, nome, distribuidora=None, modalidade="convencional", limite_potencia_w=None)` | cria e devolve o id. Valida modalidade e limite > 0. |
| `atualizar_residencia(conn, rid, **campos)` | só aceita `CAMPOS_RESIDENCIA`: `nome, distribuidora, modalidade, limite_potencia_w, faixas, tarifa_branca, tarifa_ilustrativa, cenario_planejamento` (`ponta_ini_min`/`ponta_fim_min` foram removidos). |
| `obter_residencia`, `listar_residencias` | leitura |

O campo opcional **`faixas`** permite que uma residência sobrescreva os horários de ponta da distribuidora (usado por `postos.faixas_de`; aceita tuplas ou dicts `{posto, ini_min, fim_min}`).

Campos que sustentam a interface de planejamento (cenário único):

| Campo | Conteúdo |
|---|---|
| `tarifa_branca` | `{fora_ponta, intermediario, ponta}` em R$/kWh definidos pelo usuário |
| `tarifa_ilustrativa` | `true` enquanto os valores são os de exemplo; a interface grava `false` ao salvar |
| `cenario_planejamento` | `true` marca a residência usada pela interface (`seed.garantir_cenario_planejamento`) |

### 4.6 Usos (aparelhos da residência)

```python
adicionar_uso(conn, residencia_id, rotulo, nome, potencia_w, categoria,
              duracao_min=None, janela_ini_min=None, janela_fim_min=None,
              dias=("util","fim_semana"), quantidade=1,
              habitual_inicio_min=None, catalogo_id=None)
```

Validações:

| Regra | Erro |
|---|---|
| `rotulo` obrigatório e **sem espaços** | "rotulo obrigatorio e sem espacos" |
| categoria em `flexivel/limitado/fixo` (`limitado` = legado, tratado como programável) | "categoria invalida: …" |
| `potencia_w > 0` | "potencia_w deve ser positiva" |
| `quantidade ≥ 1`, inteiro | "quantidade deve ser >= 1" |
| `duracao_min`, janelas, habitual: inteiros (ou nulos) | "… deve ser inteiro" |
| rótulo **único** na residência | "rotulo duplicado: …" |

`dias` é guardado como texto `"util,fim_semana"`. O id do uso é único **entre todas as residências**.

**`atualizar_uso(conn, uso_id, **campos)`** edita um uso existente (mesmas validações de `adicionar_uso`). Campos permitidos: `nome`, `potencia_w`, `duracao_min`, `janela_ini_min`, `janela_fim_min`, `habitual_inicio_min` (`None` remove o horário habitual); outro campo → `ErroDados("campos invalidos: …")`; `nome` vazio, `potencia_w ≤ 0` ou id inexistente também geram erro.

Outras: `listar_usos`, `remover_uso`, `adicionar_incompatibilidade(conn, rid, a, b)` (evita duplicatas), `listar_incompatibilidades`.

### 4.7 Histórico (removido)

`salvar_planejamento` e `listar_historico` e a pasta `historico/` **não existem mais** (nenhuma tela ou comando os lia; ver doc 27). O resultado do último plano vive só em `st.session_state` da interface.

## 5. Exemplos reais de arquivos

**`tarifas.json` (uma entrada):**

```json
{
  "id": 1,
  "distribuidora": "EQUATORIAL PA",
  "subgrupo": "B1",
  "modalidade": "branca",
  "posto": "fora_ponta",
  "te_kwh": 0.27176,
  "tusd_kwh": 0.57338,
  "preco_kwh": 0.84514,
  "vigencia_ini": "2026-09-18",
  "vigencia_fim": "2027-08-06",
  "fonte": "ANEEL Dados Abertos - tarifas homologadas (Tarifa de Aplicacao, B1 residencial)",
  "data_atualizacao": "2026-11-26"
}
```

**`residencias.json` (trecho):**

```json
{
  "id": 1, "nome": "Residência de demonstração", "distribuidora": "EQUATORIAL PA",
  "modalidade": "branca", "limite_potencia_w": 8000,
  "usos": [
    { "id": 1, "rotulo": "geladeira", "nome": "Geladeira", "potencia_w": 61.1,
      "quantidade": 1, "categoria": "fixo", "dias": "util,fim_semana",
      "duracao_min": null, "habitual_inicio_min": null, "catalogo_id": 1 },
    { "id": 2, "rotulo": "maquina_lavar", "nome": "Máquina de lavar", "potencia_w": 207.0,
      "categoria": "flexivel", "duracao_min": 90, "janela_ini_min": 480, "janela_fim_min": 1320,
      "habitual_inicio_min": 960, "catalogo_id": 4 }
  ],
  "incompatibilidades": []
}
```

**Cenário de planejamento** (criado pela interface na primeira execução; trecho):

```json
{ "id": 2, "nome": "Cenário de demonstração", "distribuidora": null, "modalidade": "branca",
  "limite_potencia_w": 6000, "cenario_planejamento": true, "tarifa_ilustrativa": true,
  "tarifa_branca": {"fora_ponta": 0.6, "intermediario": 0.95, "ponta": 1.45},
  "faixas": [{"posto": "intermediario", "ini_min": 1020, "fim_min": 1080},
             {"posto": "ponta", "ini_min": 1080, "fim_min": 1260},
             {"posto": "intermediario", "ini_min": 1260, "fim_min": 1320}],
  "usos": [{"id": 5, "rotulo": "chuveiro", "nome": "Chuveiro elétrico", "potencia_w": 5500, "categoria": "flexivel",
            "duracao_min": 30, "janela_ini_min": 960, "janela_fim_min": 1320, "dias": "util", "habitual_inicio_min": 1080}] }
```

## 6. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| Arquivo ausente | `ler` devolve o `padrao` (lista vazia) |
| JSON corrompido | `ErroDados` com o caminho do arquivo |
| Erro durante a gravação | arquivo original **intacto**, temporário removido |
| `120.0` em campo inteiro | vira `120`; `120.5` → erro |
| Reinserir o mesmo item de catálogo/tarifa | **atualiza** (não duplica) |
| Duas threads (Streamlit) | funcionam; cada operação lê do disco |

## 7. Testes que cobrem

`test_json_gravacao_atomica_sem_temporarios`, `test_json_falha_na_gravacao_nao_corrompe_arquivo`, `test_json_validacoes_que_o_sql_fazia`, `test_json_unicidade_substitui_em_vez_de_duplicar`, `test_json_tarifa_vigente_escolhe_a_mais_recente`, `test_json_arquivo_corrompido_da_erro_claro`, `test_json_editavel_a_mao_e_acentos_preservados`, `test_json_normaliza_inteiros`, `test_armazenamento_da_interface_funciona_em_threads_diferentes`, `test_historico_de_planejamento`.

## 8. Como alterar / evoluir

- **Trocar por SQLite/PostgreSQL:** mantenha os **nomes e assinaturas** das funções públicas; só reescreva o corpo. O resto do sistema não percebe.
- **Dois processos simultâneos:** adicionar um *file lock* (ex.: `portalocker`) em `Armazenamento.gravar`.
