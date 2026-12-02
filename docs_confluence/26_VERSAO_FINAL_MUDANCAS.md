# 26 — Versão final: o que mudou (a partir da auditoria do doc 25)

> Implementa os itens **P1** (e vários P2) do doc 25. Onde este documento contradiz os docs 10, 11, 12, 14, 20 e 23, **vale este**.
> Testes: 107 pytest + plunit passando.

## 1. Resumo das mudanças

| Item (doc 25) | O que foi feito | Arquivo |
|---|---|---|
| D1 vigência | Mês fora da vigência usa a **tarifa mais próxima (até 12 meses)** com aviso amarelo; além disso, erro claro | `services/cenario.py` (`_tarifa`), `database/store.py` (`tarifa_proxima`) |
| D2 ruído de float | Preços arredondados a 5 casas na importação e na montagem do cenário | `data/aneel.py`, `services/cenario.py` (`_preco`) |
| D8 acentos | "Residência de demonstração", "Máquina de lavar", "Chuveiro elétrico" | `database/seed.py` |
| D6 histórico | Mantém só os últimos **50** planejamentos (`MAX_HISTORICO`) | `database/store.py` |
| P-1 cache | Cache em memória por requisição (o motor é função pura); devolve cópia | `services/prolog_service.py` (`executar`, `limpar_cache`) |
| P-2 estado salvo | `swipl -o motor.state -c main.pl` criado automaticamente (pasta temporária; recriado se um `.pl` mudar); *fallback* ao modo antigo | `services/prolog_service.py` (`garantir_estado`) |
| P-3 paralelismo | Dia útil/fim de semana, "antes/depois" do aparelho e as 2 modalidades rodam em paralelo | `services/mensal.py`, `interface/app.py` |
| T1 cabeçalho | Residência, mês e bandeira foram para a **barra lateral**; uma linha de contexto no topo de cada página | `interface/app.py` (`cabecalho`, `faixa_contexto`) |
| T3 plano velho | Aviso "resultado de outro contexto — clique em Planejar" | `pagina_planejar` |
| T4 habitual × otimizado | Novo gráfico de **custo (R$) por aparelho** habitual × otimizado | `pagina_planejar` |
| T2 resumo mensal | Consumo mensal mostra consumo, custo e % na ponta **antes** do formulário | `pagina_consumo_mensal` |
| T5 rosca | Trocada por **barra 100%** + 3 indicadores (ponta/interm./fora) | `donut_postos` |
| T6/T7 campos | Potência/duração/quantidade inteiras; mês escolhido em lista ("Novembro de 2026") | `interface/app.py` |

## 2. Desempenho (medido)

| Operação | Antes | Depois |
|---|---|---|
| Estimativa do mês (1ª vez) | ≈ 350 ms | ≈ 50 ms |
| Estimativa do mês (repetida) | ≈ 350 ms | ≈ 1 ms (cache) |
| Impacto de aparelho novo | ≈ 720 ms | ≈ 130 ms |

Variáveis novas: `ENERGIA_SEM_ESTADO=1` desliga o estado salvo; `ENERGIA_CACHE=PASTA` muda onde ele é gravado.

## 3. Comportamentos novos para conhecer

- **Cache:** `prolog_service.limpar_cache()` esvazia (necessário em testes que mudam o ambiente, ex.: `SWIPL` inválido).
- **Estado salvo:** se `prolog/*.pl` for editado, o estado é refeito sozinho na próxima chamada (compara datas).
- **Vigência:** o aviso aparece em "Avisos e fontes dos dados".
- **Plano desatualizado:** a comparação refaz o cenário (rápido, sem Prolog) e compara com o plano guardado.

## 4. Testes novos

`test_fora_da_vigencia_usa_tarifa_proxima_com_aviso`, `test_precos_sem_ruido_de_ponto_flutuante`, `test_cache_devolve_copia_igual_sem_novo_subprocesso`, `test_estado_salvo_gera_o_mesmo_resultado`, `test_historico_limitado` (e ajustes em `test_swipl_ausente` e `test_dados_ausentes`).

## 5. Ainda pendente (P2/P3 do doc 25)

Importar mais distribuidoras (D3), editar equipamento (T8), ícones Material no lugar dos emojis de bandeira (T9), atalhos nos estados vazios (T10), ajuda contextual (T12), processo Prolog persistente (P-5).
