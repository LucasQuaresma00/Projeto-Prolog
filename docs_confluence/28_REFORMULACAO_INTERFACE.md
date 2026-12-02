# 28 — Reformulação da interface (versão final de apresentação)

> Onde este documento contradiz os docs 20, 26 e 27 sobre a **interface**, vale este. O motor Prolog **não foi alterado**
> (`diff -r` de `prolog/` e `tests/prolog/` contra o zip original: idêntico).

## 1. O que mudou
- **Navegação (3 itens):** Planejamento · Equipamentos · Configurações. Saíram do menu: Visão geral, Planejar consumo, Consumo mensal, Comparar tarifas, Catálogo.
- **Planejamento** concentra: indicadores (secundários, compactos) → equipamentos (editar/remover) + configurações do cenário → botão **Otimizar horários** → resultados (resumo financeiro, programação recomendada, linha do tempo 24 h, potência simultânea, explicação).
- **Antes de otimizar** os espaços de resultado mostram estados vazios: a linha do tempo exibe as janelas permitidas e os horários habituais (dados reais de entrada); o gráfico de potência exibe só o limite. Custo habitual/otimizado/economia só aparecem com valores devolvidos pelo Prolog.
- **Cenário único, Tarifa Branca configurável:** limite de potência, preço dos 3 postos e horários (intermediário antes/depois da ponta) editáveis. Valores iniciais marcados como **ilustrativos**.
- **Execução:** valida equipamentos → valida configurações → prepara JSON → envia ao Prolog → CLP(FD) → recebe → atualiza. Trata: dados inválidos, ausência de solução (diagnóstico do Prolog), `swipl` ausente/timeout, dados rejeitados pelo motor, erro inesperado. Nada é simulado; o cache de resultados é limpo a cada clique.
- **Resultado desatualizado:** se equipamento ou configuração mudar, avisa e zera os indicadores de custo.

## 2. Arquivos
| Arquivo | Situação |
|---|---|
| `python/interface/app.py` | **Reescrito** (3 páginas; `conexao()` e `DADOS_DIR` mantidos por causa do teste de threads) |
| `python/interface/estilo.py` | **Novo**: tema/CSS e componentes HTML (cabeçalho, KPI, barra 24 h, alertas) |
| `python/interface/graficos.py` | **Novo**: linha do tempo e potência simultânea (Altair) |
| `python/interface/app_legado.py` | **Preservado** (interface anterior de 7 páginas, fora da navegação; roda isolado) |
| `python/services/cenario.py` | `_equipamentos()` extraída (sem mudar comportamento); novos `montar_requisicao_cenario`, `validar_cenario`, `horarios_dos_postos`, `faixas_dos_horarios` |
| `python/services/explicar.py` | novos `curva_potencia`, `picos`, `explicar_resultado` (só leitura do retorno do motor) |
| `python/database/store.py` | novo `atualizar_uso`; `CAMPOS_RESIDENCIA` + `tarifa_branca`, `tarifa_ilustrativa`, `cenario_planejamento` |
| `python/database/seed.py` | novo `garantir_cenario_planejamento` (cenário de demonstração; não toca residências antigas) |
| `python/data/postos.py` | `faixas_de` aceita faixas em dict (compatível com as antigas em tupla) |
| `.streamlit/config.toml` | tema claro + menu lateral azul-marinho |
| `tests/test_planejamento.py` | **Novo**: 23 testes |

## 3. Reaproveitado / desativado
- **Reaproveitado:** motor Prolog, `prolog_service` (JSON/subprocesso/estado salvo), `store` JSON, montagem de equipamentos, `explicar.decompor_custo`.
- **Fora da experiência principal (código preservado):** consumo mensal, comparação de tarifas/distribuidoras, catálogo, bandeiras, cargas fixas, quantidade (>1), histórico — continuam em `mensal.py`, `cli.py`, `app_legado.py` e nos testes.

## 4. Limitações conhecidas
- Mensagens de diagnóstico do Prolog (`causas_diretas`, `motivos`) vêm **sem acentos** (texto do motor); não foram alteradas por exigência desta etapa.
- Tabela de equipamentos no celular empilha os campos (usável, mas menos elegante que no desktop).
- A fonte Inter é carregada do Google Fonts; sem internet cai em fonte do sistema.
- Duração é contada em múltiplos de 30 min (regra do motor); a interface avisa.
- Pontos matemáticos do modelo a validar separadamente (próxima etapa): não foram investigados aqui.
