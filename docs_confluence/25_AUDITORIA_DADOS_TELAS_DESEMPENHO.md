# 25 — Auditoria de dados, telas e desempenho (com melhorias priorizadas)

> Data: 28/11/2026. Escopo: dados (`dados/*.json`, datasets), 7 telas Streamlit (desktop 1400 px e celular 390 px) e desempenho medido. **Nada foi alterado no código**; este documento só aponta achados e propostas.
> Prioridade: **P1** = fazer primeiro (alto valor, baixo esforço) · **P2** = vale a pena · **P3** = refinamento.

## 1. Resumo executivo

| Área | Situação | Principais pontos |
|---|---|---|
| Cálculo/dados | Sólido (102 testes + conferência independente) | Vigência de tarifas curta; ruído de ponto flutuante; só 2 distribuidoras |
| Telas | Limpas e consistentes no tema escuro | Cabeçalho ocupa muito espaço (sobretudo no celular); páginas sem resultado antes de agir; poucos gráficos de "antes × depois" |
| Desempenho | Aceitável, mas com ganho fácil | Cada chamada ao Prolog custa ~180 ms (150 ms é só inicialização); nada é cacheado |

## 2. Dados — inconsistências e riscos

| # | Achado (medido) | Impacto | Melhoria | Prio |
|---|---|---|---|---|
| D1 | Tarifas vigentes só de **18/09/2026 a 06/08/2027**. Meses fora (ex.: 2026-08, 2027-08, 2030-01) dão erro "sem tarifa branca vigente". O mês padrão é o atual, então ao virar a vigência a tela quebra. | Erro para o usuário | Usar "última tarifa vigente anterior" com aviso amarelo ("tarifa de 09/2026 usada como aproximação") em vez de erro; mostrar a vigência no cabeçalho | **P1** |
| D2 | Preços com ruído de ponto flutuante (ex.: `2.1830299999999996`, `1.1393199999999999`) vindos da soma TE + TUSD. | Feio em JSON/depuração; risco de comparação exata | Arredondar para 5 casas ao importar (`round(te+tusd, 5)`) | **P1** |
| D3 | Só **2 distribuidoras** (EQUATORIAL PA, CEEE-D). Faixas horárias da Equatorial PA são **aproximadas** (lidas de gráfico). | Resultado pode divergir da fatura real | Importar as demais distribuidoras da base ANEEL; exibir selo "horário aproximado" ao lado de cada posto afetado | P2 |
| D4 | `dias` guardado como texto `"util,fim_semana"` (os demais campos são listas). | Fragilidade ao editar/filtrar | Migrar para lista JSON com versão do esquema | P3 |
| D5 | Potência arredondada na exibição/uso (61,11 W → 61 W; 1,47 kWh/dia da geladeira). | Diferença de centavos; coerente porém não explicada | Nota "potência arredondada para inteiro (W)" na tela de equipamento | P3 |
| D6 | Histórico de planejamentos (`historico/`) cresce sem limite (1 arquivo por execução). | Pasta incha com o uso | Manter últimos N (ex.: 50) ou compactar por residência | P2 |
| D7 | Demo: hábito do usuário já quase todo fora de ponta (98,1% fora ponta, 1,2% ponta). A rosca quase não mostra ponta/intermediário. | Gráfico pouco informativo; economia parece sempre grande | Cenário de demonstração com 2 aparelhos no horário habitual de ponta; ou mostrar rosca "habitual × otimizado" | P2 |
| D8 | Nome da residência demo sem acento ("Residencia de demonstracao"), "Maquina", "eletrico". | Inconsistência com a UI em português acentuado | Corrigir textos do seed/catálogo (manter `rotulo` sem acento, só o `nome` exibido) | **P1** |
| D9 | Limite de potência: caso 3000 W com chuveiro 5500 W retorna infactível corretamente, com causa e relaxamentos (verificado). | — (comportamento correto) | Sugerir o limite mínimo viável direto na tela | P3 |

## 3. Telas — achados visuais e de usabilidade

| # | Achado | Melhoria | Prio |
|---|---|---|---|
| T1 | O **cabeçalho** (residência, mês, bandeira + legenda + divisor) ocupa ~200 px em todas as páginas; no celular ocupa **a primeira tela inteira** e os resultados ficam abaixo da dobra. | Mover seletores para a barra lateral (ou um `st.popover`/expansor "Contexto") e deixar uma linha de resumo; resultados sobem | **P1** |
| T2 | **Consumo mensal** abre só com o formulário; o resultado do mês (kWh/custo) não aparece até simular. | Mostrar antes o resumo do mês (cartões + barra por posto) e o formulário num painel recolhível | **P1** |
| T3 | **Planejar**: precisa clicar em "Planejar" a cada mudança de contexto; o plano antigo (`session_state["plano"]`) continua exibido mesmo após trocar mês/bandeira/limite. | Guardar a "assinatura" do contexto no plano e mostrar aviso "desatualizado — replaneje" (ou replanejar automático, ver cache) | **P1** |
| T4 | Resultados separados em cartões, resumo, linha do tempo, tabela: bom. Falta uma comparação **visual** "uso habitual × otimizado" (hoje só texto: "R$ 13,13 → R$ 6,19"). | Gráfico de barras lado a lado ou linha do tempo dupla (habitual em cinza, otimizado em azul) + selo verde "−52,9%" | **P1** |
| T5 | Rosca por posto: com 98% fora de ponta, fatias de ponta/intermediário somem; a legenda quebra linha ("1,9 kWh)"). | Trocar por barra empilhada horizontal única, ou lista com barras; legenda em tabela | P2 |
| T6 | Campo numérico mostra `1000.00` (ponto decimal) — o resto da UI usa vírgula. | Usar `format="%d"` para W e minutos, ou campo texto com validação | P2 |
| T7 | "Mês (AAAA-MM)" digitado à mão. | `st.date_input` ou seletor mês/ano; limitar aos meses com tarifa vigente | P2 |
| T8 | Equipamentos: cartões bons (selo, faixa 24 h). Faltam ordenação, "editar" (só adicionar/remover) e totalização por categoria. | Botão editar (`st.dialog`), ordenar por potência/custo | P2 |
| T9 | Cores: azul = ação, verde = economia, âmbar/vermelho = alerta — consistente. Bandeira usa emojis coloridos (🟢🟡🔴🟣) fora da paleta de ícones Material. | Trocar por ícones Material coloridos (ponto `●` com cor do tema) para padronizar | P3 |
| T10 | Estado vazio/erro: mensagens existem (info/erro), mas sem ação sugerida ("Cadastre um aparelho"). | Botão de atalho dentro do aviso | P2 |
| T11 | Falta indicação de carregamento nas páginas lentas (Comparar ~0,7 s, Consumo mensal ~0,7 s). | `st.spinner`/`st.status` e cache (seção 4) | P2 |
| T12 | Falta ajuda contextual para termos (ponta, bandeira, slot). | `help=` nos controles e um popover "O que é isso?" | P3 |

## 4. Desempenho (medido neste ambiente)

| Operação | Tempo | Observação |
|---|---|---|
| Uma chamada `swipl` (qualquer cenário simples) | ≈ 180 ms | ≈ 150 ms só para iniciar e carregar bibliotecas; ≈ 30 ms de cálculo |
| Estimativa do mês | ≈ 350 ms | 2 chamadas (dia útil + fim de semana) |
| Comparar tarifas | ≈ 710 ms | 4 chamadas em sequência |
| Impacto de aparelho novo | ≈ 720 ms | 4 chamadas |
| Motor CLP(FD), 19 tarefas | ≈ 600 ms | escala bem |
| Motor puro (busca com poda), 5 tarefas | > 30 s | só para estudo/oráculo |
| Persistência JSON | ≈ 0 ms | irrelevante |
| Estado salvo do Prolog (`qsave`) | ≈ 50 ms por chamada | **3,6× mais rápido**, saída idêntica |

Streamlit reexecuta a página a cada interação e **não há cache**: mudar um filtro refaz todos os cálculos.

| # | Melhoria | Ganho esperado | Esforço | Prio |
|---|---|---|---|---|
| P-1 | **Cache** com `st.cache_data` chaveado pelo cenário (JSON da requisição como chave) nas 4 chamadas pesadas (`estimar_mes`, `executar`, comparação, impacto) | Interações repetidas: de ~0,35–0,7 s para ~0 s | Baixo | **P1** |
| P-2 | **Estado salvo** do Prolog (`swipl -o motor.state -c prolog/main.pl`; chamar com `swipl -x motor.state -q -g main -t halt`), gerado no `init`, com *fallback* ao modo atual se o arquivo faltar | −130 ms por chamada (~3,6×) | Baixo | **P1** |
| P-3 | **Paralelizar** as chamadas independentes (dia útil/fim de semana; 4 do comparar/impacto) com `ThreadPoolExecutor` (subprocessos) | Comparar/Impacto: ~0,7 s → ~0,25 s (com P-2 → ~0,1 s) | Baixo | P2 |
| P-4 | Aviso/limite de tarefas ao escolher motor `puro` na interface (já há *timeout* de 60 s) | Evita tela travada | Baixo | P2 |
| P-5 | Processo Prolog **persistente** (servidor local) em vez de um `swipl` por chamada | Elimina a inicialização; só se P-2 não bastar | Médio | P3 |

Efeito combinado P-1 + P-2 + P-3: telas de 0,7 s para perto de 0,1 s na primeira visita e instantâneas nas seguintes.

## 5. Ordem sugerida de implementação

1. **Dados:** D1 (fallback de vigência), D2 (arredondar), D8 (acentos).
2. **Desempenho:** P-1 (cache), P-2 (estado salvo).
3. **Telas:** T1 (cabeçalho enxuto), T3 (plano desatualizado), T4 (habitual × otimizado), T2 (resumo no Consumo mensal).
4. **Depois:** P-3, T5–T8, T10–T11, D6, D7, D3.

## 6. Pontos fortes a preservar

- Separação clara Prolog (decide) × Python (apresenta), com teste que impede solver no Python.
- Cartões de resultado (custo, economia em verde, consumo por posto) e resumo em português.
- Mensagem de infactibilidade com causa, conflito mínimo e relaxamentos sugeridos.
- Avisos e fontes dos dados visíveis em expansor; "sem tributos" declarado.
- Tema escuro com semântica de cor consistente e responsividade geral funcional.
