# 29 — Funcionalidades do sistema e lógica do Prolog

> Visão consolidada da **versão final** (interface de 3 páginas + motor Prolog CLP(FD)).
> É o ponto de entrada para quem vai apresentar ou avaliar o projeto: cada funcionalidade aponta para o código e para o documento de detalhe.
> Números deste documento foram obtidos rodando o motor (cenário de demonstração, 6000 W, tarifas ilustrativas).

## 1. O problema em uma frase

Dado um conjunto de equipamentos (potência, duração, janela permitida e, opcionalmente, o horário em que o morador costuma usá-los), um **limite de potência simultânea** e uma **Tarifa Branca** (três postos com preços e horários), encontrar **o horário de início de cada equipamento que minimiza o custo da energia do dia**, sem ultrapassar o limite.

Quem decide o quê:

| Camada | Responsabilidade | Não faz |
|---|---|---|
| Interface (Streamlit) | cadastrar, validar o formato, mostrar | nenhuma otimização |
| Python (`services/`, `database/`) | persistir JSON, montar o cenário, chamar o Prolog, desenhar gráficos | nenhuma decisão de planejamento |
| **Prolog** (`prolog/`) | variáveis de decisão, restrições, viabilidade, **custos**, menor custo, diagnóstico, explicação das alternativas | — |

## 2. Funcionalidades

Legenda de responsável: **UI** interface · **PY** Python · **PL** Prolog.

### F1 — Cadastro, edição e remoção de equipamentos
- **O que faz:** cada aparelho é uma tarefa independente: nome, potência (W), duração (min), início e fim da janela permitida, horário habitual (opcional). Funcionamento contínuo, **um único período por dia**.
- **Onde:** UI `app.py` (`_form_equipamento`, `dialogo_adicionar/editar/remover`, `tabela_equipamentos`); PY `store.adicionar_uso`, `atualizar_uso`, `remover_uso`.
- **Regras:** janelas e habitual em passos de 30 min (a interface só oferece esses valores); potência > 0; início da janela < fim; duração fora do múltiplo de 30 gera aviso (será arredondada para cima); duração maior que a janela gera aviso (o Prolog dirá "sem solução").
- **Testes:** `test_atualizar_uso_valida_e_persiste`; fluxo adicionar/editar/remover validado no navegador.
- **Detalhe:** docs 14, 20.

### F2 — Configuração do cenário (limite e Tarifa Branca)
- **O que faz:** limite máximo de potência simultânea; preço de cada posto (fora de ponta, intermediário, ponta); horários dos postos (intermediário antes e depois da ponta; o resto é fora de ponta). Valores iniciais **ilustrativos**, sinalizados como tal até a primeira edição.
- **Onde:** UI `formulario_configuracoes` (página e diálogo); PY `cenario.horarios_dos_postos`/`faixas_dos_horarios`; `store.atualizar_residencia`.
- **Regra:** `início do intermediário ≤ início da ponta < fim da ponta ≤ fim do intermediário`; os três preços > 0 (aviso, sem bloquear, se não valer fora ≤ intermediário ≤ ponta).
- **Testes:** `test_horarios_dos_postos_ida_e_volta`, `test_precos_e_horarios_editados_chegam_ao_motor`.
- **Detalhe:** docs 11, 18, 20.

### F3 — Validação dos dados antes de chamar o motor
- **O que faz:** impede a chamada quando faltam equipamentos, limite, preços ou quando há faixas sobrepostas; devolve mensagens por área (Equipamentos / Configurações).
- **Onde:** PY `cenario.validar_cenario`.
- **Limite deliberado:** **não** decide viabilidade. "Janela menor que a duração", "potência maior que o limite" etc. são enviados ao Prolog, que diagnostica (F11).
- **Teste:** `test_validacao_de_dados_antes_do_motor`.

### F4 — Preparação do cenário e comunicação com o Prolog
- **O que faz:** converte o banco em JSON (`dia: util`, `modalidade: branca`, tarifas, faixas, limite, equipamentos), envia ao `swipl` por subprocesso e recebe JSON.
- **Onde:** PY `cenario.montar_requisicao_cenario`, `prolog_service.executar` (estado salvo `qsave` + cache; a interface chama `limpar_cache()` a cada clique para consultar o motor de fato).
- **Falhas tratadas:** `swipl` ausente, tempo esgotado (60 s), saída inválida (`ErroMotor`); dados recusados pelo motor (`ErroEntrada`); erro inesperado.
- **Testes:** `test_swipl_ausente_vira_erro_tratavel`, `test_motor_rejeita_dados_invalidos_com_erro_de_entrada`, `test_interface_trata_falta_do_swipl`.
- **Detalhe:** docs 02, 09, 10, 11.

### F5 — Otimização (Prolog)
- **O que faz:** escolhe o início de cada equipamento minimizando o custo total (ver seção 3).
- **Onde:** `prolog/otimizacao.pl` (`otimiza_clp/5`), `restricoes.pl`, `regras.pl`, orquestrado por `main.pl` (`executa/2`).
- **Garantias verificadas:** em 400 cenários aleatórios, o custo ótimo e o desempate coincidem com um oráculo de força bruta independente (doc 30, seção 2).
- **Detalhe:** docs 04–06, 09, 24.

### F6 — Resumo financeiro e economia
- **O que faz:** custo habitual × custo otimizado, economia em R$ e em %. Mostrado como comparação em barras (a faixa de indicadores no topo repete só os valores-chave).
- **Regras (Prolog, `habitual_json/4` e `economia/4`):** só há habitual se **todos** os equipamentos tiverem horário habitual; só há economia se o habitual for **válido** (respeita janela, potência e incompatibilidades) e **completo**; percentual sobre o custo programável do dia; economia zero tem mensagem própria.
- **Antes de otimizar:** nenhum valor é exibido (nada é calculado em Python).
- **Testes:** `test_cenario_viavel_resultado_vem_do_prolog`, `test_habitual_invalido_nao_gera_economia_e_aparece_nas_explicacoes`, `test_sem_habitual_completo_nao_inventa_economia`.

### F7 — Programação recomendada
- **O que faz:** tabela com equipamento, início recomendado (destacado), fim, duração, energia (kWh) e custo (R$); mostra o horário habitual sob o recomendado; total do dia.
- **Origem dos dados:** 100% do retorno `programacao[]` do Prolog.

### F8 — Linha do tempo de 24 horas
- **O que faz:** uma linha por equipamento sobre as cores dos postos tarifários; janela permitida ao fundo, barra cinza (habitual) e barra azul (recomendado) com o horário escrito. A sobreposição entre equipamentos é visível pelo alinhamento vertical.
- **Antes de otimizar:** mostra janelas e horários habituais (dados de entrada), sem recomendação.
- **Onde:** `graficos.linha_do_tempo`.

### F9 — Potência simultânea
- **O que faz:** potência somada a cada 30 min (recomendado × habitual) contra o limite. O excesso do habitual aparece em vermelho; mostra picos e horários. Antes de otimizar mostra apenas os eixos e o limite.
- **Onde:** `explicar.curva_potencia`/`picos` (soma sobre a programação devolvida) e `graficos.grafico_potencia`.
- **Teste:** `test_curva_e_picos`; o limite respeitado é checado em `test_cenario_viavel_resultado_vem_do_prolog`.

### F10 — Explicação dos resultados
- **O que faz:** frases objetivas: o que mudou de horário e quanto custou a menos; limite respeitado (pico e % do limite); violações do habitual; alternativas **mais baratas que o Prolog descartou e por quê**.
- **Onde:** `explicar.explicar_resultado` (lê o retorno; não cria regras). Os motivos das alternativas descartadas vêm do Prolog (`explicacao.pl`).
- **Cuidado de texto:** o posto tarifário só é citado quando o aparelho fica inteiro em um posto nos dois horários; habitual que ultrapassa a meia-noite não gera comparação de custo.

### F11 — Ausência de solução (diagnóstico)
- **O que faz:** quando nenhuma combinação satisfaz as restrições, o Prolog informa **causas diretas** (carga fixa > limite, janela < duração, potência individual > limite), **relaxamentos que resolveriam** (relaxar limite, relaxar incompatibilidades, remover um equipamento) e um **conjunto mínimo em conflito**.
- **Onde:** `otimizacao.pl` (`diagnostico/4`, `causa_direta/3`, `relaxamento/4`, `nucleo_minimo/4`); UI `resultado_infactivel`.
- **Testes:** `test_cenario_sem_solucao_traz_diagnostico_do_prolog`, `test_equipamento_acima_de_janela_curta_e_infactivel`, `test_interface_sem_solucao`.

### F12 — Estados da interface
- **Vazio (antes de otimizar):** janelas na linha do tempo, limite no gráfico, mensagens orientando o próximo passo. **Resultado desatualizado:** se equipamentos ou configurações mudarem, o aviso aparece e os indicadores de custo voltam ao estado vazio. **Falhas:** mensagens específicas para dados inválidos, motor indisponível, dados recusados e erro inesperado.
- **Testes:** `test_interface_abre_sem_excecao_e_sem_resultado_inventado`, `test_interface_mostra_erro_de_dados_sem_chamar_o_prolog`.

### F13 — Persistência
- **O que faz:** arquivos JSON em `dados/` (`residencias.json` guarda o cenário e os equipamentos). O cenário de planejamento é criado na primeira execução da interface (`seed.garantir_cenario_planejamento`) sem tocar em residências antigas.
- **Limitação:** não protege contra dois processos gravando ao mesmo tempo (doc 14).

### F14 — Verificação independente
- **Motor puro** (`planejamento.pl`, gerar-e-testar) como segunda implementação; oráculo Python nos testes; 33 testes plunit; 128 testes pytest (105 de integração herdados + 23 do cenário/interface).
- **Detalhe:** docs 07, 22, 30.

## 3. A lógica do Prolog

### 3.1 Conversão para inteiros (tudo em `fatos.pl` e `regras.pl`)

| Grandeza | Representação | Regra |
|---|---|---|
| Tempo | dia = 48 **slots** de 30 min (slot 0 = 00:00–00:30) | — |
| Duração | `D = ceil(min / 30)` | arredonda **para cima** (conservador para o limite) |
| Janela `[ini, fim)` | `Lo = ceil(ini/30)`, `Hi = min(floor(fim/30), 48)` | só **encolhe**, nunca cresce |
| Potência | watts inteiros (`round`) | — |
| Preço | R$/kWh × 10⁶ (inteiro) | escala fina para somar bandeiras sem arredondar |
| Custo interno | `W × preço` por slot | **R$ = custo_interno / 2·10⁹** (1 W em 1 slot = 0,0005 kWh) |
| Energia | `kWh = W × D / 2000` | — |

### 3.2 Modelo matemático

Para cada equipamento `i` (tarefa): potência `Pᵢ`, duração `Dᵢ` slots, janela `[Loᵢ, Hiᵢ)`.
Limite efetivo `L = limite − Σ cargas fixas` (a versão final não usa cargas fixas, mas o motor as aceita).

**Variáveis de decisão:** `Sᵢ ∈ [Loᵢ, Hiᵢ − Dᵢ]` — o slot de início.
(A janela e a duração entram no **domínio**: a tarefa ocupa `[Sᵢ, Sᵢ+Dᵢ)` sem interrupção.)

**Restrições:**
1. **Potência simultânea** — para todo slot `t`: `Σ { Pᵢ : Sᵢ ≤ t < Sᵢ+Dᵢ } ≤ L`. Implementada com `cumulative/2` (`restricoes.pl`, `posta_potencia/2`). Tarefa com `Pᵢ > L` ou `L < 0` falha de imediato.
2. **Incompatibilidade** (opcional) — para cada par `(a,b)`: `Sₐ+Dₐ ≤ S_b ∨ S_b+D_b ≤ Sₐ` (`posta_incompativeis/2`).

**Custo:** `cᵢ(S) = Σ_{t=S}^{S+Dᵢ−1} Pᵢ · πₜ`, onde `πₜ` é o preço do slot `t` (preço do **posto** do slot + adicional de bandeira; em fim de semana todos os slots são fora de ponta).

**Objetivo:** `min Σᵢ cᵢ(Sᵢ)`.

### 3.3 Como o solver é usado (`otimizacao.pl`)
1. **Tabela de custos + `element/3`:** para cada tarefa, calcula-se `cᵢ(S)` para todos os inícios possíveis (`custo_inicio/3`) e liga-se `Cᵢ = tabelaᵢ[Sᵢ − Loᵢ + 1]`. O solver só enxerga somas de inteiros.
2. **Fase 1 — custo ótimo:** `labeling([ff, min(Custo)], Starts)` (branch & bound): a primeira solução devolvida já é ótima.
3. **Fase 2 — desempate determinístico:** re-modela, fixa `Custo = ótimo` e rotula `[leftmost, up]`: entre as soluções de mesmo custo escolhe-se a **lexicograficamente menor** em `(S₁, S₂, …)`, tarefas em ordem de id. O resultado é reproduzível.
4. **Falha vira diagnóstico:** `restricoes/5` e `otimiza_clp/5` **falham** (não lançam erro) quando não há solução; `resolve/5` (`main.pl`) captura a falha e aciona `diagnostico/4`.

### 3.4 Diagnóstico (`otimizacao.pl`)
- **Causas diretas:** verificação por regras (3 casos acima).
- **Relaxamentos:** testa, por viabilidade (`factivel/3`), se remover o limite, remover incompatibilidades ou remover **um** equipamento restaura a solução.
- **Conjunto mínimo (`nucleo_minimo/4`):** filtro por deleção (`reduz/5`): retira cada tarefa e testa de novo; devolve um subconjunto **minimal por inclusão** (não necessariamente de menor cardinalidade; pode haver outros).

### 3.5 Habitual, economia e explicação
- **Habitual:** `habitual(Id, Slot)`, com `Slot = floor(min/30)`. `viola/2` enumera, por backtracking, `falta_horario`, `fora_da_janela`, `potencia_excedida`, `simultaneos_incompativeis`; `valida/1` = nenhuma violação.
- **Economia:** `(custo_habitual − custo_ótimo) / custo_habitual`, só com habitual completo e válido.
- **Alternativas descartadas (`explicacao.pl`):** para cada tarefa, lista os inícios da janela **mais baratos** que o escolhido (até 3) e, para cada um, o motivo da rejeição (`motivo_texto/2`). Os textos do motor saem em **ASCII sem acentos**.

### 3.6 Motor puro (verificação)
`planejamento.pl`: recursão sobre as tarefas, `between/3` para os horários, `\+` para eliminar conflitos; enumera todo o espaço (exponencial). Existe para **demonstrar** backtracking/negação e para **conferir** o `clpfd`. Divergência conhecida: com 0 tarefas e carga fixa > limite o `puro` devolve `ok` (doc 07 e doc 30).

## 4. Exemplo completo (cenário de demonstração)

Limite 6000 W. Tarifas ilustrativas: fora de ponta 0,60 · intermediário 0,95 · ponta 1,45 R$/kWh. Intermediário 17–18 e 21–22; ponta 18–21.

| Equipamento | Potência | Duração | Janela | Habitual |
|---|---|---|---|---|
| Chuveiro elétrico | 5500 W | 30 min | 16:00–22:00 | 18:00 |
| Máquina de lavar | 1000 W | 90 min | 08:00–22:00 | 19:00 |
| Ferro de passar | 1200 W | 60 min | 09:00–21:00 | 19:30 |
| Ar-condicionado | 1100 W | 180 min | 15:00–23:00 | 18:30 |

**Resultado do Prolog** (55 ms, 711.635 inferências):

| Equipamento | Habitual → Recomendado | Custo habitual → recomendado |
|---|---|---|
| Chuveiro elétrico | 18:00 → **16:00–16:30** | R$ 3,99 → R$ 1,65 |
| Máquina de lavar | 19:00 → **08:00–09:30** | R$ 2,18 → R$ 0,90 |
| Ferro de passar | 19:30 → **09:00–10:00** | R$ 1,74 → R$ 0,72 |
| Ar-condicionado | 18:30 → **20:00–23:00** | R$ 4,51 → R$ 3,30 |
| **Total** | | **R$ 12,41 → R$ 6,57 (economia R$ 5,84; 47,1%)** |

**Conferência manual do custo do chuveiro:** 16:00 é fora de ponta; 5500 W × 0,5 h = 2,75 kWh × R$ 0,60 = **R$ 1,65**. ✔
**Ar-condicionado 20:00–23:00:** 2 slots de ponta (20–21), 2 de intermediário (21–22) e 2 de fora de ponta (22–23). Cada slot consome 1100 W × 0,5 h = 0,55 kWh, então 0,55 × (2×1,45 + 2×0,95 + 2×0,60) = 0,55 × 6,00 = **R$ 3,30**. ✔

**Por que o ar-condicionado paga ponta?** Seria bem mais barato às 15:00 (R$ 2,37) ou às 15:30 (R$ 2,83), mas o Prolog descartou essas alternativas: *"Potência simultânea de 6,60 kW às 16:00 excede o limite de 6,00 kW"* — o chuveiro (5500 W) ocupa 16:00–16:30, o único trecho barato dele, e 5500 + 1100 > 6000. É o **limite de potência acoplando as decisões**, que é o ponto central do problema. O pico recomendado é 5500 W (92% do limite), às 16:00.

## 5. Mapa rápido: funcionalidade → arquivo → documento

| Funcionalidade | Arquivo principal | Doc |
|---|---|---|
| F1 equipamentos | `interface/app.py`, `database/store.py` | 14, 20 |
| F2 configurações | `interface/app.py`, `services/cenario.py` | 11, 20 |
| F3 validação | `services/cenario.py` | 11 |
| F4 comunicação | `services/prolog_service.py` | 10 |
| F5 otimização | `prolog/otimizacao.pl`, `restricoes.pl` | 05, 06 |
| F6 economia | `prolog/main.pl` | 09 |
| F7–F9 resultados | `interface/app.py`, `graficos.py`, `services/explicar.py` | 13, 20 |
| F10 explicações | `services/explicar.py`, `prolog/explicacao.pl` | 08, 13 |
| F11 diagnóstico | `prolog/otimizacao.pl` | 06 |
| F13 persistência | `database/store.py`, `seed.py` | 14, 15 |
| F14 verificação | `tests/`, `prolog/planejamento.pl` | 07, 22 |
