# 22 — Testes: o que cada um garante e como rodar

## 1. Visão geral

| Suíte | Linguagem | Arquivo | Quantidade | O que cobre |
|---|---|---|---|---|
| **plunit** | Prolog | `tests/prolog/test_motor.pl` | 33 testes | regras, otimização, bordas, infactibilidade, validação, entrada |
| **pytest** | Python | `tests/test_integracao.py` | 105 casos (inclui `test_suite_plunit_passa`, que roda a suíte plunit) | integração Python⇄Prolog, serviços, dados, persistência, CLI, **oráculo independente**, **auditoria de cálculos** |
| **pytest** | Python | `tests/test_planejamento.py` | 21 casos | cenário de planejamento, validação de dados, curva de potência, interface Streamlit (`AppTest`) e menu de 3 itens |

Configuração compartilhada: `tests/conftest.py` (coloca a raiz do projeto no `sys.path`).

### Como rodar

```bash
# tudo (Python + plunit via test_suite_plunit_passa)
python -m pytest -q

# só o plunit
swipl -q -g run_tests -t halt tests/prolog/test_motor.pl

# um teste específico
python -m pytest -q -k "oraculo"
python -m pytest -q tests/test_integracao.py::test_mes_confere_com_calculo_independente
```

**Contagem real (conferida com `python3 -m pytest tests -q`):** `128 passed` = 105 (`test_integracao.py`: 55 funções, 48 delas geradas pela matriz 24 sementes × 2 motores e 4 pelas bandeiras) + 23 (`test_planejamento.py`). Plunit: 33 testes (3 tempo + 3 tarifas + 10 otimização + 5 bordas + 5 infactibilidade + 1 validação + 1 explicação + 5 entrada).

**Resultado esperado hoje:** `128 passed`. O plunit, quando passa, termina com código de saída 0 (no SWI-Prolog 9.0.x, em terminal não interativo, ele imprime apenas pontos).

---

## 2. Estratégia de verificação (por que confiar nos números)

```
                ┌───────────────────────────┐
 cenário ─────► │ Motor clpfd (produção)    │─┐
                └───────────────────────────┘ │
                ┌───────────────────────────┐ │  mesmo plano,
 cenário ─────► │ Motor puro (busca)        │─┤  mesmo custo,
                └───────────────────────────┘ │  mesmo desempate
                ┌───────────────────────────┐ │
 cenário ─────► │ ORÁCULO em Python         │─┘
                │ (força bruta + Fractions) │
                └───────────────────────────┘
```

Três implementações **independentes** devem concordar. O oráculo usa `fractions.Fraction` (aritmética exata, sem erro de ponto flutuante) e não importa nada do motor.

---

## 3. Testes plunit (Prolog) — 33

### 3.1 `tempo` (3)
| Teste | Garante |
|---|---|
| `duracao_arredonda_para_cima` | 30→1, 31→2, 45→2 slots |
| `janela_so_encolhe` | início para cima, fim para baixo |
| `hhmm` | formatação de horário (`17`→`08:30`) |

### 3.2 `tarifas` (3)
| Teste | Garante |
|---|---|
| `postos_dia_util` | slots corretos de ponta/intermediário/fora |
| `fim_de_semana_sem_ponta` | todos fora ponta |
| `bandeira_soma_ao_preco` | preço = base + adicional (ex.: 1.450.000 e 700.000) |

### 3.3 `otimizacao` (10)
| Teste | Garante |
|---|---|
| `caso_minimo_conhecido` | caso pequeno com resposta conhecida à mão |
| `exemplo_de_referencia` | cenário de referência: **R$ 9,11** (custo interno 18.220.000.000), ar 19:00, chuveiro 19:00, lavadora 08:00 |
| `valor_em_reais_confere` | `rs(18220000000)` = 9,11 |
| `pura_e_clpfd_equivalentes` | os dois motores iguais para limites `null, 8000, 7000, 6900, 6600` |
| `equivalencia_com_incompatibilidade` | idem com par incompatível |
| `determinismo` | mesmo cenário ⇒ mesmo plano |
| `tarifa_convencional_nao_gera_economia` | com preço único, todas as soluções custam o mesmo |
| `economia_so_quando_habitual_valido` | habitual inválido ⇒ sem economia |
| `bandeira_nao_muda_horarios` | bandeira só muda o valor |
| `sem_limite_permite_sobreposicao_total` | sem limite, chuveiro e ar-condicionado **se sobrepõem** (nada os impede) |

### 3.4 `bordas` (5)
`janela_exata_da_duracao`, `termina_no_ultimo_slot_do_dia`, `duracao_com_arredondamento`, `dia_sem_uso_nao_gera_tarefa`, `sem_tarefas_programaveis`.

### 3.5 `infactibilidade` (5)
| Teste | Cenário | O que é verificado |
|---|---|---|
| `limite_apertado_ar_e_chuveiro_em_conflito` | referência com limite **6000 W** (efetivo 5850 W) | os dois motores dão `infactivel`; conflito minimal = {ar-condicionado, chuveiro}; relaxamentos: aumentar limite, remover ar, remover chuveiro; **remover a lavadora NÃO resolve** |
| `janela_menor_que_duracao` | ciclo de 2 h (4 slots) numa janela de 1 h (2 slots) | causa direta `janela_menor_que_duracao(t, 4, 2)` |
| `potencia_individual_acima_do_limite` | limite 5000 W (efetivo 4850 W) e chuveiro de 5500 W | `potencia_individual_excede_limite(chuveiro, 5500, 4850)` |
| `carga_fixa_maior_que_limite` | limite 100 W com geladeira de 150 W | `carga_fixa_excede_limite(-50)` |
| `incompatibilidade_forcada` | duas tarefas de 30 min com a **mesma janela de 1 slot**, incompatíveis | `infactivel` nos dois motores; relaxamento "remover incompatibilidades" |

### 3.6 `validacao` (1) e `explicacao` (1)
`viola_e_valida` (as 4 violações de `viola/2`), `descartadas_citam_potencia`.

### 3.7 `entrada` (5) — erros de dados
`modalidade_invalida`, `duracao_invalida`, `janela_invertida`, `id_duplicado`, `tarifa_branca_incompleta` — todos lançam `erro_entrada(_)`.

---

## 4. Testes pytest (Python)

### 4.1 Oráculo independente (50 casos)

| Teste | Descrição |
|---|---|
| `test_motor_confere_com_oraculo_independente[motor-semente]` | **48 casos**: 24 cenários aleatórios × 2 motores. Compara **custo** (exato, `abs=1e-9`) e **horários de cada tarefa** (inclusive desempate). Quando o oráculo diz "impossível", exige `infactivel`. |
| `test_cenarios_aleatorios_cobrem_ok_e_infactivel` | garante que os 24 cenários exercitam **os dois** desfechos (se só gerasse casos fáceis o teste seria fraco). |
| `test_oraculo_com_faixas_concorda_com_os_dois_motores` | oráculo com faixas **personalizadas** de posto concorda com `clpfd` e `puro`. |

**Como o oráculo funciona** (resumo): ordena os aparelhos não fixos ativos no dia; limite efetivo = limite − Σ potências fixas (arredondadas como o Prolog: `int(x+0.5)`); enumera **todo** o produto cartesiano de inícios válidos; descarta combinações que estouram potência ou sobrepõem incompatíveis; custo = Σ `potência/1000 × ½ × preço_do_slot` em `Fraction`; escolhe `min((custo, inícios))` — o mesmo desempate lexicográfico.

### 4.2 Auditoria dos cálculos (novos)

| Teste | O que recalcula |
|---|---|
| `test_tarifas_do_csv_batem_com_os_documentos_da_distribuidora` | os 8 preços do CSV contra o PDF da Equatorial e os prints da CEEE-D |
| `test_mes_confere_com_calculo_independente[verde\|amarela\|vermelha_p1\|vermelha_p2]` | **mês inteiro**: para cada tipo de dia usa o oráculo + custo da carga fixa + kWh = Σ `P × ⌈dur/30⌉ / 2000` + fixas × 24 h; compara com `mensal.estimar_mes` (custo na bandeira e kWh total) |
| `test_decomposicao_explicada_soma_o_custo_do_motor` | `Σ explicar.decompor_custo` = `custo_rs` do motor, por aparelho; `Σ kwh por posto` = consumo programável |
| `test_resumo_em_texto_cita_cada_aparelho` | cada aparelho aparece no resumo |
| `test_catalogo_traz_so_dados_usados_pelo_calculo` | o catálogo guarda só os campos que o cálculo usa (sem classe de eficiência, capacidade ou data); geladeira 44 kWh/mês, ar 1065 W |

**Resultado da auditoria (nov/2026):** nenhuma divergência entre o sistema e o cálculo independente.

### 4.3 Integração e serviços

| Teste | Garante |
|---|---|
| `test_exemplo_de_referencia_via_python` | mesmo R$ 9,11 pelo caminho Python |
| `test_reprodutibilidade` | duas execuções idênticas |
| `test_infactivel_traz_diagnostico` | JSON de infactibilidade traz causas/relaxamentos/conflito |
| `test_erro_de_entrada` | erro do Prolog vira `ErroEntrada` |
| `test_swipl_ausente` / `test_variavel_swipl_invalida_da_erro_claro` / `test_localizar_swipl_usa_pastas_padrao_do_windows` | descoberta do `swipl` |
| `test_timeout_do_motor_puro_em_instancia_grande` | timeout vira `ErroMotor`; `clpfd` resolve na hora |
| `test_python_nao_contem_solver` | proíbe bibliotecas de otimização no Python |
| `test_suite_plunit_passa` | roda a suíte plunit dentro do pytest |
| `test_cache_devolve_copia_igual_sem_novo_subprocesso` | cache de resultados do `prolog_service` |
| `test_estado_salvo_gera_o_mesmo_resultado` | motor com estado salvo (qsave) = motor sem estado |

### 4.4 Cenário, mês e impacto

`test_cenario_a_partir_do_banco_reproduz_o_exemplo`, `test_vigencia_usa_hoje_no_mes_atual_e_fim_do_mes_nos_demais`, `test_vigencia_novembro_pega_tarifa_nova_da_ceee`, `test_quantidade_e_incompatibilidade_expandem`, `test_dados_ausentes`, `test_fora_da_vigencia_usa_tarifa_proxima_com_aviso`, `test_precos_sem_ruido_de_ponto_flutuante`, `test_sem_bandeira_informada_gera_aviso`, `test_avisa_duracao_nao_multipla_de_30`, `test_postos_vem_das_faixas_e_consumo_por_posto_fecha`, `test_faixas_sobrepostas_sao_rejeitadas`, `test_contar_dias`, `test_custo_recalculado_em_python_bate_com_o_do_motor`, `test_estimar_mes_e_bandeiras`, `test_impacto_de_novo_aparelho`, `test_impacto_sem_solucao_nao_inventa_diferenca`.

### 4.5 Importadores de dados

`test_aneel_tarifas_filtra_e_normaliza`, `test_aneel_unidade_e_obrigatoria_e_validada`, `test_aneel_bandeiras`, `test_aneel_csv_virgula_e_data_brasileira`, `test_importador_real_confere_com_prints_do_site`, `test_inmetro_catalogo_e_potencia_media`, `test_inmetro_pbe_aliases_e_virgula_decimal`, `test_tarifas_oficiais_carregadas_e_conferidas_com_o_site`.

### 4.6 Persistência e CLI

`test_json_gravacao_atomica_sem_temporarios`, `test_json_falha_na_gravacao_nao_corrompe_arquivo`, `test_json_validacoes_que_o_sql_fazia`, `test_json_unicidade_substitui_em_vez_de_duplicar`, `test_json_tarifa_vigente_escolhe_a_mais_recente`, `test_json_arquivo_corrompido_da_erro_claro`, `test_json_editavel_a_mao_e_acentos_preservados`, `test_json_normaliza_inteiros`, `test_armazenamento_da_interface_funciona_em_threads_diferentes`, `test_cli_ponta_a_ponta`, `test_cli_erro_amigavel`.

### 4.7 Reformulação da interface — `tests/test_planejamento.py` (23 testes)

Usam o motor Prolog real (o Prolog não foi alterado) e `streamlit.testing.v1.AppTest` para a interface.

| Teste | Garante |
|---|---|
| `test_cenario_padrao_e_idempotente_e_nao_mexe_em_residencias_antigas` | `garantir_cenario_planejamento` cria uma vez e não altera residências antigas |
| `test_cenario_inicial_e_marcado_como_ilustrativo` | valores iniciais marcados como ilustrativos |
| `test_atualizar_uso_valida_e_persiste` | `store.atualizar_uso` valida e grava |
| `test_horarios_dos_postos_ida_e_volta` | `horarios_dos_postos` ⇄ `faixas_dos_horarios` |
| `test_validacao_de_dados_antes_do_motor` | `validar_cenario` aponta equipamentos/configurações inválidos |
| `test_cenario_viavel_resultado_vem_do_prolog` | resultado do cenário vem do Prolog |
| `test_alterar_limite_muda_o_resultado` | mudar o limite muda o plano |
| `test_precos_e_horarios_editados_chegam_ao_motor` | preços e faixas editados vão na requisição |
| `test_cenario_sem_solucao_traz_diagnostico_do_prolog` | infactibilidade com diagnóstico do motor |
| `test_habitual_invalido_nao_gera_economia_e_aparece_nas_explicacoes` | habitual inválido ⇒ sem economia, com alerta |
| `test_sem_habitual_completo_nao_inventa_economia` | sem habitual de todos ⇒ economia ausente |
| `test_equipamento_acima_de_janela_curta_e_infactivel` | duração maior que a janela ⇒ infactível |
| `test_curva_e_picos` | `curva_potencia` e `picos` |
| `test_swipl_ausente_vira_erro_tratavel` | `swipl` ausente vira `ErroMotor` |
| `test_motor_rejeita_dados_invalidos_com_erro_de_entrada` | `ErroEntrada` do motor |
| `test_interface_abre_sem_excecao_e_sem_resultado_inventado` | tela abre e não mostra valores antes de otimizar |
| `test_interface_otimiza_e_exibe_o_retorno_real_do_motor` | valores exibidos = os devolvidos pelo Prolog |
| `test_interface_mostra_erro_de_dados_sem_chamar_o_prolog` | `falha.tipo == "dados"` sem chamar o motor |
| `test_interface_trata_falta_do_swipl` | `falha.tipo == "motor"` |
| `test_interface_sem_solucao` | painel "Sem programação possível" |
| `test_menu_so_tem_tres_itens_do_escopo_final` | exatamente 3 `st.Page` |

---

## 5. Resultados de referência (para comparar quando você alterar algo)

| Cenário | Resultado esperado |
|---|---|
| Cenário de planejamento (demo da interface, limite 6000 W, tarifa ilustrativa 0,60/0,95/1,45) | custo otimizado **R$ 6,57**, habitual **R$ 12,41**, economia **R$ 5,84** (47,1 %): chuveiro 16:00, lavadora 08:00, ferro 09:00, ar 20:00 |
| Referência (limite 7000 W, branca 0,65/0,95/1,40) | ar 19:00–23:00 (R$ 3,96), chuveiro 19:00 (R$ 3,85), lavadora 08:00–10:00 (R$ 1,30) ⇒ **R$ 9,11**; fixo R$ 2,7675 ⇒ **total R$ 11,8775** |
| Mesmo, limite 8000 W com habitual 19:00/19:00/19:30 | habitual R$ 10,61 ⇒ **economia R$ 1,50 (14,14 %)** |
| Demo Equatorial PA, bandeira amarela, dia útil | **R$ 6,32** programável; habitual **R$ 13,27**; economia **R$ 6,94** (52,3 %) |
| Demo, novembro/2026, bandeira verde | **263,5 kWh**, **R$ 228,10** (1,2 % na ponta) |
| Demo, TV 120 W × 4 h, 30 dias | **+14,4 kWh**, **+R$ 12,17** (verde) |

Se algum desses números mudar sem você ter mudado dados/regras, **investigue antes de seguir**.

---

## 6. Como escrever um novo teste

**Plunit** (regra Prolog):

```prolog
test(meu_caso, [setup(limpa_fatos), cleanup(limpa_fatos)]) :-
    ref_eqs(E), req(branca, 8000, E, R), carrega(R), prepara_precos,
    preco_slot(40, 1400000).
```

**Pytest** (ponta a ponta com o motor):

```python
def test_meu_caso():
    req = {"modalidade": "convencional", "tarifa": {"convencional": 0.8}, "equipamentos": [...]}
    resp = executar(req)
    assert resp["status"] == "ok"
    assert resp["custo_programavel_rs"] == pytest.approx(esperado, abs=1e-9)
```

**Dica:** calcule o valor esperado **à mão ou pelo oráculo**, nunca copiando a saída do próprio sistema — senão o teste só repete o erro.
