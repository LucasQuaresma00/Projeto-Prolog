# 20 — Interface Streamlit (`python/interface/`) — 3 páginas

> **Versão da interface:** reformulação descrita no doc 28. Esta página substitui por completo a descrição das 7 telas antigas.
> A interface anterior está preservada, fora do menu, em `python/interface/app_legado.py` (seção 13).

## 1. Objetivo

Aplicação web de **planejamento do consumo residencial**: o usuário cadastra equipamentos (potência, duração, janela permitida, horário habitual), configura o limite de potência e a **Tarifa Branca**, clica em **Otimizar horários** e vê o plano de menor custo. A interface **só coleta, valida o formato dos dados e exibe**; toda decisão (variáveis, restrições, custo mínimo, diagnóstico de infactibilidade) vem do motor Prolog CLP(FD), chamado via `services/prolog_service.py`. Nada é simulado: se o Prolog não devolve um valor, a tela mostra "—" ou um estado vazio.

**Executar** (na raiz do projeto):

```bash
python -m streamlit run python/interface/app.py
```

**Pasta de dados:** variável de ambiente `ENERGIA_DADOS` (padrão `dados`, lida em `app.py:28`). Variáveis do motor (`SWIPL`, `ENERGIA_SEM_ESTADO`, `ENERGIA_CACHE`) estão no doc 23.

**Arquivos:**

| Arquivo | Linhas | Papel |
|---|---|---|
| `python/interface/app.py` | 619 | páginas, diálogos, fluxo de otimização, painéis de resultado |
| `python/interface/estilo.py` | 237 | tema/CSS e componentes HTML puros (sem Streamlit): cabeçalho, KPI, barra 24 h, alertas, formatação pt-BR |
| `python/interface/graficos.py` | 123 | dois gráficos Altair: linha do tempo e potência simultânea |
| `python/interface/app_legado.py` | 679 | interface antiga de 7 páginas (não usada) |
| `.streamlit/config.toml` | — | tema claro, menu lateral azul-marinho, `toolbarMode = "minimal"`, sem coleta de uso |

## 2. Conceitos de Streamlit usados

| Conceito | Uso aqui |
|---|---|
| **Rerun** | a cada interação o script roda de novo de cima a baixo; o que precisa sobreviver fica em `st.session_state` |
| `st.navigation` / `st.Page` | menu lateral com 3 páginas, cada uma uma função (`lambda`) |
| `@st.dialog` | janelas modais: adicionar, editar, remover equipamento e editar configurações |
| `st.container(key=...)` | a chave vira a classe CSS `st-key-<chave>`; o CSS usa `div[class*="st-key-painel"]` para desenhar os "cartões" |
| `st.status` | caixa de progresso do botão Otimizar horários |
| `st.empty()` | reserva o espaço dos indicadores no topo para preenchê-los depois da otimização |
| `st.altair_chart` | gráficos (com `theme=None`, para valer o estilo próprio) |
| `st.toast` | confirmação curta ("Equipamento salvo.") |

## 3. Estrutura do código (`app.py`)

| Bloco | Funções |
|---|---|
| Utilitários | `conexao` (`:34`), `para_min`, `duracao_txt`, `slug`, `html`, `avisar`, `contexto` (`:70`) |
| Equipamentos | `_form_equipamento` (`:79`), `dialogo_adicionar`, `dialogo_editar`, `dialogo_remover`, `tabela_equipamentos` (`:157`) |
| Configurações | `formulario_configuracoes` (`:194`), `dialogo_configuracoes`, `resumo_configuracoes` |
| Otimização | `_montar_atual` (`:274`), `executar_otimizacao` (`:281`), `painel_otimizacao` (`:327`) |
| Resultados | `_kpis`, `painel_resumo_financeiro`, `painel_programacao`, `painel_linha_do_tempo`, `painel_potencia`, `painel_explicacao`, `resultado_infactivel`, `secao_resultados` |
| Páginas | `pagina_planejamento` (`:540`), `pagina_equipamentos` (`:575`), `pagina_configuracoes` (`:589`), `pagina` (`:599`) |

`conexao()` e `DADOS_DIR` foram mantidos com esses nomes porque o teste de threads (`test_armazenamento_da_interface_funciona_em_threads_diferentes`) depende deles.

## 4. Inicialização (`pagina()`)

1. `st.set_page_config(page_title="Planejamento Energético", layout="wide", ícone bolt)` e injeção do CSS (`estilo.CSS`).
2. `conexao()`: `store.conectar(DADOS_DIR)` → `store.inicializar` → `seed.garantir_cenario_planejamento` (cria o **"Cenário de demonstração"** se nenhuma residência estiver marcada com `cenario_planejamento`; não altera residências antigas, como a criada por `cli init`).
3. `contexto(conn)` monta o dicionário `ctx` passado a todas as páginas:

| Chave | Conteúdo |
|---|---|
| `rid` | id do cenário de planejamento |
| `res` | registro da residência (nome, limite, tarifa_branca, faixas…) |
| `usos` | equipamentos (`store.listar_usos`), inclusive cargas fixas antigas |
| `precos`, `faixas`, `ilustrativo` | de `cenario.tarifa_e_faixas_do_cenario(res)` (com padrões ilustrativos como reserva) |

4. **Cabeçalho dinâmico** (`estilo.cabecalho`): barra branca fixa no topo com o nome do produto e uma "pílula" com **nome do cenário • N equipamentos • limite X W** (ou "sem limite"). Só conta equipamentos programáveis (`categoria != "fixo"`). Reflete as edições a cada rerun. Em telas ≤ 768 px a pílula e a descrição somem.
5. Rodapé do menu lateral ("Planejamento Energético / Otimização com Prolog (CLP(FD))") e exibição de `st.toast` pendente (`session_state["_toast"]`, gravado por `avisar`).
6. `st.navigation([...]).run()` com as páginas abaixo.

## 5. Menu (3 páginas)

| Página | Ícone | `url_path` | Função |
|---|---|---|---|
| **Planejamento** (padrão) | `event_note` | `/` | indicadores, equipamentos, configurações, otimização e resultados |
| **Equipamentos** | `devices` | `equipamentos` | cadastro completo com a barra de 24 h por equipamento |
| **Configurações** | `tune` | `configuracoes` | formulário de limite, preços e horários dos postos |

O teste `test_menu_so_tem_tres_itens_do_escopo_final` garante exatamente 3 `st.Page` e a ausência de "Consumo mensal", "Comparar tarifas", "Catálogo" e "Histórico".

## 6. Página Planejamento

Ordem vertical (`pagina_planejamento`):

```
Título e descrição
[ 4 indicadores (KPIs) ]                       ← preenchidos por último (st.empty)
┌─ Equipamentos cadastrados ───────┬─ Configurações do cenário ─┐   colunas 5 : 3
│ [Adicionar]  tabela              │ [Editar]  resumo           │
└──────────────────────────────────┴────────────────────────────┘
┌─ Encontrar a programação de menor custo  [ Otimizar horários ] ┐
└─ passos · mensagem de estado ─────────────────────────────────┘
Resultados (estado vazio, infactível ou resultado completo)
```

### 6.1 Indicadores (`_kpis`) e estados vazios

Quatro cartões compactos, de importância secundária:

| Cartão | Antes de otimizar | Após otimizar (resultado atual) |
|---|---|---|
| **Equipamentos cadastrados** | nº de programáveis, "programáveis no dia" | idem |
| **Limite de potência** | `N W` ou "—" | idem |
| **Custo habitual estimado** | "—" + dica: "calculado pelo Prolog ao otimizar", ou "informe o horário habitual dos equipamentos" se algum programável não tem habitual | `R$` do horário habitual devolvido pelo Prolog (`resp["habitual"]["custo_programavel_rs"]`); sem habitual completo: "—" e "sem horário habitual completo" |
| **Custo otimizado** | "—", "aguardando otimização" | `R$` (`custo_programavel_rs`); em verde, com "economia de R$ X (Y%)" se houver economia |

Se o resultado está **desatualizado** (seção 8), os dois custos voltam a "—" com a mensagem "resultado desatualizado: otimize de novo". Custos e economia **só aparecem com valores devolvidos pelo Prolog**. Resultado infactível não é `plano_ok`, então os custos ficam em "—".

### 6.2 Equipamentos (`tabela_equipamentos`)

Tabela montada com colunas do Streamlit (para ter botões em cada linha): **Equipamento, Potência, Duração, Janela permitida, Habitual, Ações** (na página Equipamentos há uma coluna extra, **Janela no dia**, com a barra de 24 h).

- Nome com `×N` se a quantidade for > 1; cargas fixas antigas (`categoria == "fixo"`) aparecem com a etiqueta "carga fixa", duração "24 h" e janela "dia todo"; só têm botão **Remover** (não editável).
- Ações: **editar** (ícone lápis → `dialogo_editar`) e **remover** (lixeira → `dialogo_remover`).
- Sem nenhum equipamento: alerta informativo "Nenhum equipamento cadastrado. Adicione…".
- No celular (≤ 640 px) o cabeçalho da tabela some e cada linha empilha os campos, com rótulos visíveis (`.lbl-m`).

### 6.3 Diálogos de equipamento (`_form_equipamento`)

O mesmo formulário serve para **Adicionar** e **Editar** (`@st.dialog`, largura grande). Campos:

| Campo | Controle | Padrão (novo) |
|---|---|---|
| Nome do equipamento | texto | vazio |
| Potência (W) | número, passo 50, mín. 1 | 1000 |
| Duração necessária (min) | número, passo 30, mín. 1 | 60 |
| Início permitido / Fim permitido | listas de 00:00 a 24:00 de 30 em 30 min | 08:00 e 22:00 |
| Horário habitual de início (opcional) | lista com "Sem horário habitual" | sem habitual |

Comportamento:

- Barra de 24 h com os postos ao fundo e a janela digitada em destaque (`estilo.barra_24h`).
- **Erros que bloqueiam o botão:** nome vazio; início permitido ≥ fim permitido.
- **Avisos que não bloqueiam:** duração maior que a janela ("…o Prolog vai informar que não há solução"); duração não múltipla de 30 ("N min serão contados como M min").
- Salvar:
  - novo → `store.adicionar_uso(conn, rid, rotulo, nome, pot, "flexivel", duracao_min, janela_ini_min, janela_fim_min, dias=("util",), habitual_inicio_min)`; o rótulo vem de `slug(nome, usados)` (minúsculas, sem acento, `_` no lugar de símbolos, sufixo `_2`, `_3`… se repetir);
  - edição → `store.atualizar_uso(conn, id, nome, potencia_w, duracao_min, janela_ini_min, janela_fim_min, habitual_inicio_min)`.
  - Sucesso: `avisar("Equipamento salvo.")` + `st.rerun()`. `ErroDados`/`ValueError` → `st.error("Não foi possível salvar: …")` dentro do diálogo.
- **Remover:** diálogo de confirmação ("Essa ação não pode ser desfeita.") → `store.remover_uso` → toast "Equipamento removido.".

Equipamentos da interface são sempre `flexivel` (programáveis), uma vez por dia útil.

### 6.4 Configurações do cenário (painel à direita)

`resumo_configuracoes` mostra, só para leitura: limite de potência, modalidade "Tarifa Branca" (com a etiqueta **valores ilustrativos** quando `ctx["ilustrativo"]`), tabela posto × horário × R$/kWh e a barra de 24 h. O botão **Editar** abre `dialogo_configuracoes` (o mesmo formulário da página Configurações, seção 8).

### 6.5 Painel "Encontrar a programação de menor custo" (`painel_otimizacao`)

Texto explicativo com o nº de equipamentos e o limite, uma fileira de "passos" (Validar → Preparar dados → Enviar ao Prolog → Executar CLP(FD) → Receber resultado → Atualizar tela) e o botão primário **Otimizar horários**. Abaixo, uma linha de estado:

| Situação | Mensagem |
|---|---|
| nunca otimizou | "Nenhuma otimização executada ainda. Os resultados aparecem abaixo depois do primeiro clique." |
| há falha registrada | alerta vermelho (ver 6.6) |
| resultado desatualizado | alerta âmbar: "Equipamentos ou configurações mudaram depois da última otimização. Clique em Otimizar horários…" |
| último resultado válido | "Última execução válida · CLP(FD) N ms" (`resp["estatisticas"]["tempo_ms"]`) |
| último resultado infactível | "Última execução: sem solução para as restrições atuais." |

### 6.6 Fluxo do botão Otimizar horários (`executar_otimizacao`)

Passo a passo dentro de `st.status("Otimizando horários…")`:

1. Limpa `session_state["plano"]` e `["falha"]` (o resultado antigo some).
2. **Validando equipamentos** — `cenario.validar_cenario`; se houver erros da área "equipamentos" → status "Dados inválidos", `falha = {tipo: "dados", onde: "Equipamentos", mensagens}` e para.
3. **Validando configurações** — demais erros (limite, preços, faixas) → `falha` com `onde: "Configurações"`.
4. **Preparando os dados** — `cenario.montar_requisicao_cenario` → `(req, meta)`.
5. **Enviando o cenário (JSON) ao Prolog** — `prolog_service.limpar_cache()` (cada clique consulta o motor de fato; o cache de resultados não mascara nada).
6. **Executando o motor CLP(FD)** — `prolog_service.executar(req, timeout=60)`.
7. **Resultado recebido** — grava `session_state["plano"] = {req, resp, meta, total_ms}`. Status "Programação encontrada" (`ok`) ou "O Prolog não encontrou programação válida" (`infactivel`).

**Tratamento de erros** (nenhum stack trace chega ao usuário):

| Situação | Origem | `falha["tipo"]` | Título exibido |
|---|---|---|---|
| Dados fora do formato (sem equipamentos, potência/duração ≤ 0, janela inválida, limite ausente, preço ≤ 0, faixas inválidas ou sobrepostas) | `validar_cenario` | `dados` | "Corrija os dados (Equipamentos/Configurações) antes de otimizar:" |
| Motor rejeitou os dados | `ErroEntrada` | `entrada` | "O motor Prolog recusou o cenário:" |
| `swipl` ausente, timeout, saída inválida | `ErroMotor` | `motor` | "Não foi possível executar o motor Prolog:" |
| Exceção qualquer | `Exception` | `interno` | "Erro inesperado na execução:" (`Tipo: mensagem`) |
| Sem solução | `resp["status"] == "infactivel"` | (não é falha; vai em `plano`) | seção "Sem programação possível" |

Como `validar_cenario` valida só **dados**, a ausência de solução é sempre diagnosticada pelo Prolog.

`_montar_atual` envolve `montar_requisicao_cenario` e devolve `(None, None)` em caso de erro de dados; nesse caso a página mostra "Não foi possível montar o cenário com os dados atuais. Revise equipamentos e configurações." e não exibe resultados.

## 7. Resultados (`secao_resultados`)

### 7.1 Antes de otimizar (estados vazios)

- **Programação recomendada:** caixa tracejada "Ainda não há programação…".
- **Linha do tempo:** já mostra as **janelas permitidas** e os **horários habituais** (dados reais de entrada) sobre os postos.
- **Potência simultânea:** "Aguardando otimização…"; o gráfico exibe só os eixos e o **limite**.

### 7.2 Resultado infactível (`resultado_infactivel`)

Painel "Sem programação possível": mensagem do Prolog, **Causas identificadas** (`causas_diretas`), **Conjunto mínimo em conflito** (`conflito_minimal`) e **O que pode resolver** (`relaxamentos_que_resolvem`), mais a linha do tempo sem recomendação. Os textos vêm do motor e **não têm acentos** (limitação conhecida).

### 7.3 Resultado válido (ordem dos painéis)

1. **Resumo financeiro** (`painel_resumo_financeiro`): economia grande em verde (R$ e % do custo habitual) e duas barras comparativas **Habitual × Otimizado**. Se não houver economia calculada, mostra "—" e o motivo (habitual inválido com as violações, habitual incompleto, ou a mensagem do Prolog). Economia R$ 0 mostra alerta informativo.
2. **Programação recomendada** (`painel_programacao`): tabela Equipamento · Início recomendado (pílula, com "habitual HH:MM" ao lado) · Fim · Duração · Energia (kWh) · Custo; linha final "Total do dia". Nota: duração contada em intervalos de 30 min, arredondada para cima.
3. **Linha do tempo de 24 horas** (`graficos.linha_do_tempo`): uma linha por equipamento; fundo colorido pelos postos (fora de ponta, intermediário, ponta), janela permitida em azul translúcido, barra cinza do horário habitual e barra azul recomendada com o rótulo do horário (à esquerda da barra se ela termina depois das 19:36). Legenda dos postos e das barras; tooltip em cada barra.
4. **Potência simultânea** (`graficos.grafico_potencia`): degraus de 30 min com a soma dos equipamentos ligados (`explicar.curva_potencia`), linha tracejada âmbar do limite, curva habitual cinza tracejada e retângulos vermelhos nos intervalos em que o habitual **excede o limite**. Acima: etiqueta "Pico recomendado: N W" com o(s) intervalo(s) (`explicar.picos`) e "Pico habitual" ou "Habitual excede o limite".
5. **Por que esse plano** (`painel_explicacao`): lista de `explicar.explicar_resultado` (tipos `ok`, `info`, `alerta`, com marcador colorido): equipamentos que mudam de horário (de/para qual posto e quanto custo cai), os que já estão no melhor horário, aviso se o habitual viola restrições, "Limite de potência respeitado: pico de X W (…) (Y% do limite)" e alternativas descartadas pelo Prolog.
6. Expander **Avisos sobre os dados** (`meta["avisos"]`, ex.: tarifas ILUSTRATIVAS, duração arredondada) e legenda final `resp["observacao"]`.

## 8. Resultado desatualizado

A cada rerun a página recalcula `req_atual` (requisição que seria enviada hoje) e compara com `session_state["plano"]["req"]`. Se forem diferentes (equipamento editado/removido/adicionado, limite, preços ou horários alterados), ou se não for mais possível montar o cenário:

- um único aviso âmbar, no painel de otimização ("Equipamentos ou configurações mudaram depois da última otimização…"); antes havia um segundo acima dos resultados, removido por duplicar a mensagem;
- os KPIs de custo voltam a "—";
- os painéis continuam mostrando o resultado antigo (com o aviso), para o usuário comparar antes de reotimizar.

## 9. Página Equipamentos

Painel único "Equipamentos cadastrados" (com contagem), botão primário **Adicionar equipamento** e a tabela em modo `detalhada` (coluna com a barra de 24 h da janela de cada equipamento sobre os postos). Abaixo: legenda dos postos e legenda "A barra azul mostra a janela permitida; as cores de fundo são os postos tarifários…".

## 10. Página Configurações (`formulario_configuracoes`)

Mesmo formulário da página e do diálogo (prefixos de chave `cfgp` e `cfgd`). Se `ctx["ilustrativo"]`, alerta âmbar no topo: "Valores ilustrativos… não são tarifas oficiais".

| Campo | Regra |
|---|---|
| Nome do cenário | obrigatório |
| Limite máximo de potência (W) | mín. 100, passo 500, padrão 6000 |
| Modalidade tarifária | fixa em "Tarifa Branca" (campo desabilitado) |
| **Ponta**: início, fim, preço | horários de 30 em 30 min; preço R$/kWh, 5 casas |
| **Intermediário**: começa às, termina às, preço | o intermediário vai de "começa às" até o início da ponta e do fim da ponta até "termina às" |
| **Fora de ponta**: preço | "todos os demais horários" |

- Conversão horários ⇄ faixas: `cenario.horarios_dos_postos(faixas)` (leitura) e `cenario.faixas_dos_horarios(inter_ini, ponta_ini, ponta_fim, inter_fim)` (gravação). Regra: `inter_ini ≤ ponta_ini < ponta_fim ≤ inter_fim`; violação → `ValueError` exibido como "Horários dos postos: …".
- **Erros que bloqueiam o Salvar:** horários incoerentes; algum preço ≤ 0; nome vazio.
- **Aviso:** se não valer fora de ponta ≤ intermediário ≤ ponta ("Confira os preços").
- Pré-visualização: barra de 24 h + legenda com os horários.
- **Salvar** → `store.atualizar_residencia(conn, rid, nome, limite_potencia_w, tarifa_branca={...}, faixas, tarifa_ilustrativa=False)` → toast "Configurações salvas." Depois de salvar, os valores deixam de ser tratados como ilustrativos (o usuário passa a ser o responsável por eles).

## 11. Estado em `st.session_state`

| Chave | Conteúdo | Quem grava |
|---|---|---|
| `plano` | `{"req", "resp", "meta", "total_ms"}` do último resultado do Prolog | `executar_otimizacao` |
| `falha` | `{"tipo": dados/entrada/motor/interno, "mensagens", "onde"?}` | `executar_otimizacao` |
| `_toast` | mensagem pendente para `st.toast` | `avisar` |
| chaves de widgets `eq<id>_…`, `cfgp_…`, `cfgd_…`, `add-plan`, `btn-otimizar` etc. | valores dos formulários | Streamlit |

Nada é guardado em arquivo além do que `store.py` já persiste em `dados/*.json` (não há histórico de planejamentos). Mudar `plano` e `falha` é exclusivo do clique no botão.

## 12. Tema, CSS e responsividade

- **Tema** (`.streamlit/config.toml`): base clara; fundo `#F3F4FA`; cor primária `#3B4BCC`; sidebar `#1B2440`.
- **Paleta** (`estilo.py`): azul-marinho (navegação), azul intenso (ações), branco (cartões), verde (economia), âmbar/vermelho (restrições e alertas). Postos: fora de ponta verde-claro, intermediário amarelo-claro, ponta vermelho-claro (`POSTO_TOM`, `POSTO_MARCA`).
- **Fonte Inter** via Google Fonts (`@import`); sem internet cai na fonte do sistema.
- **CSS injetado** (`estilo.CSS`): cabeçalho fixo de 72 px; menu lateral azul-marinho; "cartões" (`st-key-painel*`); KPIs; tabelas HTML (`table.tab`); pílulas e tags; barra 24 h; estados vazios tracejados; alertas `erro/aviso/ok/info`; botões; `prefers-reduced-motion`.
- **Componentes HTML puros:** `cabecalho`, `titulo_pagina`, `titulo_painel`, `kpi`, `faixa_de_postos`, `barra_24h`, `legenda_postos`, `alerta` e formatadores pt-BR `num`, `rs`, `hhmm` (`estilo.py`). Todo texto dinâmico vindo do usuário passa por `html.escape` nos componentes.
- **Responsividade:** KPIs passam de 4 para 2 colunas até 900 px; ≤ 768 px o cabeçalho encolhe e o padding diminui; ≤ 640 px a tabela de equipamentos empilha os campos (usável, menos elegante que no desktop).

## 13. Interface antiga (`app_legado.py`)

Preservada integralmente, com **7 páginas** (Visão geral, Equipamentos, Planejar consumo, Consumo mensal, Comparar tarifas, Catálogo, Configurações), cabeçalho com residência/mês/bandeira, estimativa mensal, comparação de tarifas e catálogo. **Não faz parte do menu** nem é importada por `app.py`. Roda isolada: `python -m streamlit run python/interface/app_legado.py` (também lê `ENERGIA_DADOS`). Usa a residência criada por `cli init` e funções que a interface nova não usa (`mensal.estimar_mes`, `impacto_novo_aparelho`). Código mantido para consulta; não recebe correções.

## 14. Testes que cobrem

`tests/test_planejamento.py` (usa `streamlit.testing.v1.AppTest`):

- `test_interface_abre_sem_excecao_e_sem_resultado_inventado`: abre sem exceção, mostra "Ainda não há programação" e nenhum valor inventado.
- `test_interface_otimiza_e_exibe_o_retorno_real_do_motor`: custo, economia, horários e nomes exibidos vêm de `resp`.
- `test_interface_mostra_erro_de_dados_sem_chamar_o_prolog`, `test_interface_trata_falta_do_swipl`, `test_interface_sem_solucao`.
- `test_menu_so_tem_tres_itens_do_escopo_final`.
- Regressão de threads: `test_armazenamento_da_interface_funciona_em_threads_diferentes` (`tests/test_integracao.py`).

## 15. Como alterar

| Quero… | Faça |
|---|---|
| Nova página | `def pagina_x(conn, ctx)` e um `st.Page(lambda: pagina_x(conn, ctx), …)` em `pagina()` (atualize o teste do menu) |
| Mudar cores | constantes no topo de `estilo.py` e `.streamlit/config.toml` |
| Novo campo de equipamento | `_form_equipamento`, `store.adicionar_uso`/`atualizar_uso`, `cenario._equipamentos` e, se mudar o motor, `prolog/main.pl` |
| Novo indicador | `_kpis` (use `estilo.kpi`; só com valor vindo do Prolog) |
| Novo gráfico | função em `graficos.py` (só apresenta; não calcula otimização) |
