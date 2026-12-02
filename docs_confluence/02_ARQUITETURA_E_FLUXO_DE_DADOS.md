# 02 — Arquitetura e fluxo de dados

## 1. Camadas

```
┌─────────────────────────────────────────────────────────────┐
│ APRESENTAÇÃO      interface/app.py (+estilo, graficos)      │  mostra e coleta
│                   python/cli.py                             │
├─────────────────────────────────────────────────────────────┤
│ SERVIÇOS          cenario.py  mensal.py  explicar.py        │  preparam/explicam
│                   prolog_service.py                         │  (NÃO decidem)
├─────────────────────────────────────────────────────────────┤
│ DADOS             store.py (JSON)   seed.py                 │  persistem
│                   aneel.py  inmetro.py  postos.py  bandeiras.py │ importam
├─────────────────────────────────────────────────────────────┤
│ MOTOR (Prolog)    main.pl → regras / restricoes /           │  DECIDE
│                   otimizacao / planejamento / explicacao    │
└─────────────────────────────────────────────────────────────┘
```

Dependências (quem importa quem): `app.py`/`cli.py` → `services/*` → `database/store.py` e `data/*`. O Prolog **não** conhece o Python: ele só lê JSON do *stdin* e escreve JSON no *stdout*.

## 2. Fluxo completo: o clique em "Otimizar horários"

```
1  Usuário clica em Otimizar horários                        (app.py: executar_otimizacao)
   └─ descarta o plano e a falha anteriores (session_state)
2  cenario.validar_cenario(...)                              (cenario.py)
   └─ só valida DADOS (equipamentos, limite, preços, faixas); erro → mensagem na tela, sem chamar o Prolog
3  cenario.montar_requisicao_cenario(...)                    (cenario.py)
   ├─ lê o cenário e seus usos do JSON                       (store.py)
   ├─ preços da Tarifa Branca e faixas definidos pelo usuário (ou padrões ilustrativos)
   ├─ dia útil, sem bandeira (adicional 0), motor clpfd
   └─ devolve  (requisição JSON, meta{avisos, fontes})
4  prolog_service.limpar_cache() e executar(req)             (prolog_service.py)
   └─ roda o swipl (estado salvo motor.state, ou: swipl -q -s prolog/main.pl -g main -t halt) com req no stdin
5  main.pl: main/0                                           (main.pl)
   ├─ json_read_dict → executa/2
   ├─ carrega/1: valida e transforma JSON em FATOS
   ├─ prepara_precos: preço de cada slot (0..47)
   ├─ tarefas/1, pares_incompativeis/2, limite_efetivo/1
   ├─ resolve/5 → otimiza_clp (ou melhor_puro)
   ├─ ok?  → resposta_ok: programação, custos, kWh por posto,
   │         habitual, economia, alternativas descartadas
   └─ não? → resposta_infactivel: causas, relaxamentos, conflito minimal
6  Resposta JSON volta pelo stdout
7  prolog_service valida (json.loads, status) e devolve dict
   (ErroEntrada / ErroMotor viram mensagens na tela)
8  A tela guarda session_state["plano"] = {req, resp, meta, total_ms} e exibe:
   KPIs, resumo financeiro, tabela da programação, linha do tempo 24 h,
   potência simultânea e "Por que esse plano" (explicar.explicar_resultado)
9  A cada rerun, plano["req"] é comparado com a requisição atual:
   se mudou, o resultado é marcado como desatualizado
```

> O fluxo antigo ("Planejar" com bandeira e mês, gravando `historico/N.json`) não existe mais na interface. A CLI (`planejar`) ainda usa `cenario.montar_requisicao` com bandeira e mês, mas não grava histórico. Detalhes da tela: doc 20.

## 3. Fluxo do "mês" e do "novo aparelho"

```
estimar_mes(residência, "2026-11", bandeira)
  ├─ contar_dias → {"util": 21, "fim_semana": 9}
  ├─ para cada tipo de dia (util, fim_semana):
  │     montar_requisicao → executar (Prolog) → kWh por posto do DIA
  │     kWh_mês[posto]   += kWh_dia[posto] × nº de dias
  │     custo_mês[b]     += Σ kWh_dia[posto] × (tarifa[posto] + adicional[b]) × nº de dias
  └─ devolve kWh por posto, total, % na ponta e custo para as 4 bandeiras

impacto_novo_aparelho = estimar_mes(sem) vs estimar_mes(com extras) → diferença

Os dois tipos de dia e as duas estimativas (sem/com aparelho) rodam **em paralelo** (`ThreadPoolExecutor`). `estimar_mes` devolve também `economia_rs`: soma, nos dias do mês, da economia do plano frente ao horário habitual (`None` se algum dia não tiver habitual). Esse fluxo mensal hoje é usado pela CLI e pela interface legada; a interface atual planeja só um dia útil.
```

> O Prolog planeja **um dia**. O mês é a **soma de dias típicos** (feriados só se informados na CLI). É uma estimativa.

## 4. Contrato Python ⇄ Prolog (resumo)

**Entrada (JSON):**

| Campo | Tipo | Padrão | Observação |
|---|---|---|---|
| `motor` | `"clpfd"` \| `"puro"` | `clpfd` | |
| `dia` | `"util"` \| `"fim_semana"` | `util` | |
| `modalidade` | `"convencional"` \| `"branca"` | `convencional` | |
| `tarifa.convencional` | número R$/kWh | — | obrigatório se convencional |
| `tarifa.branca.{fora_ponta,intermediario,ponta}` | números R$/kWh | — | obrigatórios se branca |
| `tarifa.faixas` | lista `{posto, ini_min, fim_min}` | ponta 18–21 + interm. ±1 h | |
| `bandeira_adicional` | número R$/kWh | `0` | |
| `limite_potencia_w` | inteiro > 0 ou `null` | `null` | sem limite se nulo |
| `equipamentos[]` | ver tabela | `[]` | |
| `incompativeis[]` | `[[idA, idB], …]` | `[]` | |

`equipamentos[]`: `id` (obrigatório, único), `nome`, `potencia_w` (> 0), `categoria` (`flexivel`/`limitado`/`fixo`), e — se não for `fixo` — `duracao_min` (inteiro > 0), `janela_ini_min`, `janela_fim_min`, `dias` (`["util","fim_semana"]`), `habitual_inicio_min`.

**Saída (JSON), `status: "ok"`:** `programacao[]`, `custo_programavel_rs`, `custo_fixo_rs`, `custo_total_rs`, `custo_interno`, `consumo_programavel_kwh`, `consumo_fixo_kwh`, `consumo_por_posto_kwh{ponta,intermediario,fora_ponta}`, `habitual`, `economia`, `alternativas_descartadas[]`, `estatisticas`, `observacao`.

**Saída `status: "infactivel"`:** `mensagem`, `causas_diretas[]`, `relaxamentos_que_resolvem[]`, `conflito_minimal[]`, `estatisticas`.

**Saída `status: "erro"`:** `tipo` (`entrada`/`interno`) e `mensagem`. O Python converte em exceção (`ErroEntrada` / `ErroMotor`).

Exemplos reais completos estão em `09_PROLOG_main.md`.

## 5. Por que essas escolhas de arquitetura

| Decisão | Motivo |
|---|---|
| Subprocesso `swipl` em vez de PySwip | Sem dependência nativa/versão; erro isolado; fácil depurar rodando o comando à mão. |
| JSON em vez de SQLite | Arquivos legíveis/editáveis, zero instalação; gravação atômica garante integridade. |
| Tudo inteiro no CLP(FD) | O solver exige inteiros; escala 1e-6 R$/kWh evita arredondar bandeiras como 0,01885. |
| Postos como **dados** (`faixa/3`) | Cada distribuidora tem horários diferentes; nada de horário fixo no código do motor. |
| Dois motores (`clpfd` e `puro`) | O `puro` serve de verificação cruzada do `clpfd` (e de exemplo didático de backtracking). |
| Oráculo só nos testes | Conferência independente sem contaminar o sistema com um segundo solver. |

## 6. Onde está cada responsabilidade

| Pergunta | Arquivo |
|---|---|
| "Como o horário é escolhido?" | `prolog/otimizacao.pl` + `prolog/restricoes.pl` |
| "Como o preço de cada slot é calculado?" | `prolog/regras.pl` (`preco_slot`) |
| "De onde vêm as tarifas?" | `datasets/tarifas_aneel_B1_residencial.csv` → `data/aneel.py` → `store.py` |
| "De onde vêm os horários de ponta?" | `python/data/postos.py` |
| "Por que a tela mostrou esse texto?" | `python/services/explicar.py` e `prolog/explicacao.pl` |
| "De onde vêm as cores, o CSS e os gráficos?" | `python/interface/estilo.py` e `graficos.py` |
| "O que impede o Python de repetir chamadas ao motor?" | cache e estado salvo em `prolog_service.py` |
| "Onde se grava o que o usuário cadastra?" | `dados/residencias.json` (via `store.py`) |
