# 19 — `python/cli.py` — Interface de linha de comando

## 1. Objetivo

Permite usar **todo o sistema pelo terminal**, sem Streamlit: criar os dados, ver o catálogo, planejar um dia, estimar o mês, calcular o impacto de um aparelho novo e rodar um cenário JSON direto no motor. Útil para **depurar**, **automatizar** e **demonstrar**.

**Onde fica:** `python/cli.py` (198 linhas).

**Sintaxe geral:** `python -m python.cli [--dados PASTA] <comando> [opções]`
(`--dados` vem **antes** do comando; padrão `dados`).

## 2. Comandos

| Comando | O que faz |
|---|---|
| `init` | cria a pasta de dados, carrega catálogo e tarifas e cria a residência de demonstração |
| `catalogo [--busca TERMO]` | lista o catálogo (filtra por tipo/modelo/fabricante) |
| `planejar` | planeja **um dia** de uma residência (não grava histórico) |
| `mes` | estimativa do mês (kWh por posto e custo nas 4 bandeiras) |
| `impacto` | quanto um aparelho novo acrescenta no mês |
| `cenario arquivo.json` | envia um cenário JSON **direto** ao motor (sem pasta de dados) |

### 2.1 Opções de cada comando

**`planejar`**

| Opção | Padrão | Significado |
|---|---|---|
| `--residencia N` | 1 | id da residência |
| `--dia {util,fim_semana}` | `util` | tipo de dia |
| `--mes AAAA-MM` | mês atual | competência (define a vigência da tarifa) |
| `--motor {clpfd,puro}` | `clpfd` | motor |
| `--modalidade {convencional,branca}` | a da residência | sobrescreve a modalidade |
| `--bandeira {verde,amarela,vermelha_p1,vermelha_p2}` | — | adicional de bandeira |
| `--timeout S` | 60 | tempo máximo do motor |
| `--json` | — | imprime o JSON completo do motor |

**`mes`:** `--residencia`, `--mes`, `--bandeira`, `--motor`, `--feriado AAAA-MM-DD` (repetível).

**`impacto`:** `--rotulo` (obrigatório), `--nome`, `--potencia` (W, obrigatório), `--duracao` (min, padrão 60), `--qtd`, `--janela HH:MM-HH:MM`, `--dias util,fim_semana`, `--fixo`, `--bandeira`, `--motor`, `--feriado`, `--mes`, `--residencia`.

**`cenario`:** `arquivo` (posicional), `--motor`, `--timeout`, `--json`.

## 3. Exemplos reais (saídas geradas rodando o sistema)

### 3.1 `init`

```
$ python -m python.cli init
Pasta de dados dados: {'catalogo': 7, 'tarifas': 8}; residencia de demonstracao id=1
```

### 3.2 `planejar` (residência de demonstração, bandeira amarela)

```
$ python -m python.cli planejar --mes 2026-11 --bandeira amarela
Programacao otima (motor clpfd, 30 ms, 514,868 inferencias)
Equipamento                 Inicio     Fim     kWh       Custo
Ar-condicionado              18:00   22:00    4.26     R$ 3,68
Chuveiro elétrico            18:00   18:30    2.75     R$ 2,38
Máquina de lavar             08:00   09:30    0.31     R$ 0,27
Custo programavel : R$ 6,32  (7.32 kWh)
Carga fixa        : R$ 1,52  (1.46 kWh)
Total estimado    : R$ 7,85
kWh no dia por posto: fora_ponta 8.54, intermediario 0.09, ponta 0.15

Programacao habitual: R$ 13,27 (valida)
Economia: Economia estimada em relacao a programacao habitual (um dia).
  R$ 6,94 (52.3% do custo programavel)
[aviso] Horarios de ponta/intermediario: relogio da EQUATORIAL PA (aproximado).
[aviso] geladeira: 61.1 W arredondado para 61 W no motor.
Estimativa de energia (TE+TUSD+bandeira); sem tributos ou outras cobrancas.
```

**Como ler:** cada linha é um aparelho com início, fim, energia (kWh) e custo. "Custo programável" soma os aparelhos que o sistema escolheu o horário; "Carga fixa" é a geladeira (24 h). "Programação habitual" é o que o usuário faria sem o sistema; "Economia" é a diferença (R$ 13,27 − R$ 6,32 = R$ 6,95; o valor exibido R$ 6,94 vem do cálculo com os custos internos exatos, sem arredondar cada parcela).

> Os "kWh no dia por posto" incluem a carga fixa — por isso há 0,15 kWh na ponta mesmo sem aparelho programável lá (é a geladeira).

### 3.3 `mes`

```
$ python -m python.cli mes --mes 2026-11 --bandeira verde
Mes 2026-11: 21 dias uteis + 9 fins de semana/feriados
Consumo: ponta 3.2 kWh, intermediario 1.9 kWh, fora_ponta 258.4 kWh  | total 263.5 kWh (1.2% na ponta)
Custo do mes por bandeira (TE+TUSD+bandeira, sem tributos):
  verde            R$ 228,10   <- selecionada
  amarela          R$ 233,06
  vermelha_p1      R$ 239,86
  vermelha_p2      R$ 248,85
```

Com um feriado (`--feriado 2026-11-20`): `20 dias uteis + 10 fins de semana/feriados` (o dia vira "fim de semana": tudo fora ponta).

### 3.4 `impacto`

```
$ python -m python.cli impacto --rotulo tv --nome TV --potencia 120 --duracao 240 --janela 18:00-23:00 --mes 2026-11 --bandeira verde
Impacto de 'TV' em 2026-11:
  kWh a mais: ponta +0.0, intermediario +0.0, fora_ponta +14.4  | total +14.4 kWh
  verde           R$ 12,17 a mais por mes
  amarela         R$ 12,44 a mais por mes
  vermelha_p1     R$ 12,81 a mais por mes
  vermelha_p2     R$ 13,30 a mais por mes
Mes ANTES: ...
```

### 3.5 `catalogo`

```
$ python -m python.cli catalogo --busca ar
[3] ar_condicionado KNICST12F-02 split Hi-Wall inverter   1065 W       flexivel fonte: INMETRO/PBE ...
[2] frigobar        BFG85B                                 12.0 kWh/mes fixo     fonte: INMETRO/PBE ...
...
```

(A busca "ar" casa com qualquer tipo, modelo ou fabricante que contenha "ar".)

### 3.6 `cenario` (JSON direto, sem pasta de dados)

```
$ python -m python.cli cenario cenario.json
Programacao otima (motor clpfd, 17 ms, 290,043 inferencias)
Ar-condicionado   19:00  23:00  3.60  R$ 3,96
Chuveiro          19:00  19:30  2.75  R$ 3,85
Maquina de lavar  08:00  10:00  2.00  R$ 1,30
Custo programavel : R$ 9,11  (8.35 kWh)
Carga fixa        : R$ 2,77  (3.60 kWh)
Total estimado    : R$ 11,88
```

(entrada: o JSON de exemplo da página `09_PROLOG_main.md`.)

### 3.7 Caso infactível

```
SEM SOLUCAO: Nao existe programacao que satisfaca todas as restricoes.
  Conjunto minimal em conflito (minimal por inclusao, nao necessariamente o menor): Chuveiro (chuveiro); Ar-condicionado (ar_condicionado)
  > Aumentar o limite de potencia simultanea tornaria o problema factivel.
  > Retirar Ar-condicionado (ar_condicionado) do planejamento tornaria o problema factivel.
  > Retirar Chuveiro (chuveiro) do planejamento tornaria o problema factivel.
```

## 4. Código comentado

### 4.1 Formatação

```python
def fmt_rs(v):   # 1234.5 -> "R$ 1.234,50" ; None -> "n/d"
    return "n/d" if v is None else f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
```

Truque dos três `replace`: o Python formata `1,234.50`; troca-se `,`→`X`, `.`→`,`, `X`→`.` para obter o padrão brasileiro `1.234,50`.

`formatar(resp, meta)` monta o texto de saída: tabela, totais, kWh por posto, habitual/economia, alternativas descartadas, avisos, e a linha de rodapé "Estimativa… sem tributos".

### 4.2 Registro de comandos (`main`)

Usa `argparse` com **subcomandos** (`add_subparsers`) e `set_defaults(f=cmd_xxx)`; depois `a.f(a)` chama a função do comando escolhido.

### 4.3 Tratamento de erros

```python
try: a.f(a)
except (prolog_service.ErroMotor, cenario.DadosAusentes, store.ErroDados) as e:
    print(f"Erro: {e}", file=sys.stderr); return 1
```

Erros esperados viram **mensagem curta** em `stderr` e **código de saída 1** (nada de stack trace). Ex.: `Erro: residencia 1 nao encontrada` (quando se esqueceu de rodar `init`).

### 4.4 O que cada `cmd_*` faz

| Função | Fluxo |
|---|---|
| `cmd_init` | `store.inicializar` → `seed.carregar_dados_base` → cria residência demo se não houver nenhuma |
| `cmd_catalogo` | `store.buscar_catalogo` → imprime (potência em W ou kWh/mês) |
| `cmd_planejar` | `cenario.montar_requisicao` → `prolog_service.executar` → imprime (sem gravar nada) |
| `cmd_mes` | `mensal.estimar_mes` → `_tabela_mes` |
| `cmd_impacto` | `mensal.aparelho_extra` → `mensal.impacto_novo_aparelho` → imprime delta e "Mês ANTES" |
| `cmd_cenario` | lê o JSON do arquivo → `prolog_service.executar` |

## 5. Comportamentos e casos de borda

| Situação | Resultado |
|---|---|
| Pasta de dados inexistente | `Erro: residencia 1 nao encontrada` → rode `init` |
| `--janela 18:00-23:00` | convertido para minutos (1080–1380) |
| `impacto` sem solução | imprime `[SEM SOLUCAO, dia ...]` e as causas |
| `--json` | imprime o JSON bruto do motor (bom para integrar) |

### Relação com a interface atual

A CLI trabalha com **residências** (`--residencia`, padrão 1, a de demonstração criada por `init`) e com tarifas oficiais, mês e bandeira. A interface atual usa **outra** residência (o "Cenário de demonstração", marcada com `cenario_planejamento`, criada na primeira abertura do app — normalmente id 2 depois de `init`) e preços/horários ilustrativos configuráveis. Esse cenário **não tem distribuidora**, então `planejar --residencia 2` falha com `Erro: residencia sem distribuidora definida`; não há comando de CLI para ele (use a interface, ou monte um JSON e rode `cenario arquivo.json`).

## 6. Testes que cobrem

`test_cli_ponta_a_ponta` (init + planejar), `test_cli_erro_amigavel` (mensagem e código 1).

## 7. Como adicionar um comando

1. Escreva `def cmd_novo(a): ...`.
2. Registre: `n = sub.add_parser("novo"); n.add_argument(...); n.set_defaults(f=cmd_novo)`.
3. Atualize o docstring do topo do arquivo (aparece no `--help`).
