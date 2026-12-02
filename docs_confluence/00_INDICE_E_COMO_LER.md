# 00 — Índice e como ler esta documentação

> **Projeto:** Planejamento e otimização de custo de energia residencial (SWI-Prolog + CLP(FD) + Python/Streamlit)
> **Público:** quem está começando no projeto. Não é preciso saber Prolog, CLP(FD) nem tarifa de energia: tudo é explicado aqui.
> **Como usar no Confluence:** cada arquivo `.md` desta pasta vira **uma página**. Crie uma página-mãe com este índice e anexe as demais como filhas, na ordem abaixo.

---

## 1. O que o sistema faz (em 30 segundos)

Uma residência tem aparelhos (máquina de lavar, ar-condicionado, chuveiro, geladeira…). A conta de luz **varia conforme o horário** (Tarifa Branca: ponta é mais cara, fora ponta é mais barata) e conforme a **bandeira tarifária** do mês (verde, amarela, vermelha). A residência também tem um **limite de potência** (o que o disjuntor/medidor suporta ligado ao mesmo tempo).

O sistema responde: **"A que horas devo ligar cada aparelho para gastar o mínimo, sem estourar o limite de potência e respeitando as janelas de horário que eu aceito?"**

Quem decide é um programa em **Prolog** (com a biblioteca CLP(FD), que resolve problemas de restrições com números inteiros). O **Python** só prepara os dados, chama o Prolog e mostra os resultados (linha de comando e telas Streamlit).

```
Usuário ──► Interface (Streamlit/CLI) ──► Python (monta o cenário em JSON)
                                              │
                                              ▼
                                   SWI-Prolog (motor: decide)
                                              │
                                              ▼
                          JSON com o plano ──► Python (formata) ──► Tela/terminal
```

## 2. Ordem de leitura recomendada

| Ordem | Arquivo | Para que serve |
|---|---|---|
| 1 | `01_GUIA_PARA_INICIANTES_conceitos.md` | Vocabulário: kWh, ponta, bandeira, slot, Prolog, CLP(FD), JSON |
| 2 | `02_ARQUITETURA_E_FLUXO_DE_DADOS.md` | Mapa do sistema e caminho de uma requisição do clique ao resultado |
| 3 | `03_PROLOG_fatos.md` | Base de conhecimento e unidades (tudo inteiro) |
| 4 | `04_PROLOG_regras.md` | Tempo, tarifas, custo e validação |
| 5 | `05_PROLOG_restricoes.md` | Restrições CLP(FD): janela, potência, incompatibilidade |
| 6 | `06_PROLOG_otimizacao.md` | Minimização de custo e diagnóstico de infactibilidade |
| 7 | `07_PROLOG_planejamento_puro.md` | Versão "força bruta com poda" (oráculo) |
| 8 | `08_PROLOG_explicacao.md` | Mensagens em português e alternativas descartadas |
| 9 | `09_PROLOG_main.md` | Porta de entrada: JSON → fatos → resposta JSON |
| 10 | `10_PYTHON_prolog_service.md` | Como o Python chama o `swipl` (estado salvo e cache incluídos) |
| 11 | `11_PYTHON_cenario.md` | Monta o JSON do motor a partir do banco (residência e cenário de planejamento) |
| 12 | `12_PYTHON_mensal.md` | Estimativa do mês e impacto de um aparelho novo |
| 13 | `13_PYTHON_explicar.md` | Textos, decomposição de custo, curva de potência e explicação do resultado |
| 14 | `14_PYTHON_store_persistencia_json.md` | "Banco" em arquivos JSON |
| 15 | `15_PYTHON_seed_dados_iniciais.md` | Carga inicial, residência de demonstração e cenário de planejamento |
| 16 | `16_PYTHON_data_aneel.md` | Importa tarifas da ANEEL |
| 17 | `17_PYTHON_data_inmetro.md` | Importa catálogo PBE/INMETRO |
| 18 | `18_PYTHON_data_postos_e_bandeiras.md` | Horários de ponta e adicionais de bandeira |
| 19 | `19_PYTHON_cli.md` | Linha de comando |
| 20 | `20_PYTHON_interface_streamlit.md` | A interface atual de 3 páginas (Planejamento, Equipamentos, Configurações) |
| 21 | `21_DATASETS_arquivos_de_dados.md` | CSVs (catálogo e tarifas) |
| 22 | `22_TESTES_e_resultados_esperados.md` | O que cada teste garante e como rodar |
| 23 | `23_EXECUCAO_CONFIGURACAO_E_PROBLEMAS_COMUNS.md` | Instalar, rodar, resolver erros |
| 24 | `24_ESTUDO_PASSO_A_PASSO_PROLOG.md` | **Estudo guiado:** fórmulas aplicadas à mão, comparação com o motor e sensibilidade a cada parâmetro (usa `estudo/`) |
| 25 | `25_AUDITORIA_DADOS_TELAS_DESEMPENHO.md` | **Auditoria:** inconsistências, melhorias visuais e de desempenho priorizadas |
| 26 | `26_VERSAO_FINAL_MUDANCAS.md` | **Versão final:** o que foi implementado a partir da auditoria |
| 27 | `27_AUDITORIA_DE_FUNCIONALIDADES_ENXUGAMENTO.md` | **Enxugamento:** o que foi removido/simplificado e por quê |
| 28 | `28_REFORMULACAO_INTERFACE.md` | **Reformulação:** interface de 3 páginas, cenário único e Tarifa Branca configurável (vale sobre 20, 26 e 27 no que tratar da interface) |
| 29 | `29_FUNCIONALIDADES_E_LOGICA.md` | **Funcionalidades e lógica:** o que o sistema faz e como cada parte decide |
| 30 | `30_AUDITORIA_ERROS_E_MELHORIAS.md` | **Auditoria:** erros encontrados e melhorias sugeridas |

## 3. Padrão usado em cada página

Cada página segue a mesma estrutura, para você saber onde procurar:

1. **Objetivo** — o que o arquivo faz e por que existe.
2. **Onde fica** — caminho no repositório.
3. **Conceitos necessários** — só o que precisa para entender o arquivo.
4. **Código comentado** — trechos reais, explicados bloco a bloco.
5. **Exemplo com entrada e saída reais** — valores gerados rodando o código.
6. **Comportamentos e casos de borda** — o que acontece em situações especiais.
7. **Testes que cobrem** — quais testes comprovam o comportamento.
8. **Erros comuns / como alterar** — dicas práticas.

## 4. Mapa dos arquivos do repositório

```
energia/
├── prolog/                      ← O CÉREBRO (toda decisão acontece aqui)
│   ├── fatos.pl                 constantes, unidades, fatos dinâmicos
│   ├── regras.pl                tempo, tarifas, custo, validação
│   ├── restricoes.pl            restrições CLP(FD)
│   ├── otimizacao.pl            minimização + diagnóstico
│   ├── planejamento.pl          busca pura (oráculo / didática)
│   ├── explicacao.pl            frases em português
│   └── main.pl                  JSON ⇄ fatos, orquestração
├── python/
│   ├── services/                ponte e preparo de dados (sem decisão)
│   │   ├── prolog_service.py    chama o swipl (estado salvo + cache)
│   │   ├── cenario.py           banco → JSON do motor; validação do cenário de planejamento
│   │   ├── mensal.py            mês e impacto de aparelho novo (CLI/interface legada)
│   │   └── explicar.py          textos, decomposição, curva de potência e explicação do resultado
│   ├── database/
│   │   ├── store.py             persistência em JSON
│   │   └── seed.py              dados iniciais e cenário de planejamento
│   ├── data/
│   │   ├── aneel.py             importador de tarifas
│   │   ├── inmetro.py           importador de catálogo
│   │   ├── postos.py            horários de ponta por distribuidora
│   │   └── bandeiras.py         adicional por bandeira
│   ├── cli.py                   linha de comando
│   └── interface/
│       ├── app.py               interface Streamlit de 3 páginas
│       ├── estilo.py            tema/CSS e componentes HTML
│       ├── graficos.py          linha do tempo e potência simultânea (Altair)
│       └── app_legado.py        interface antiga de 7 páginas (fora do menu)
├── datasets/                    CSVs oficiais/curados
├── estudo/                      cenário e script do estudo guiado (doc 24)
├── tests/                       plunit (Prolog) + pytest (test_integracao.py, test_planejamento.py)
├── .streamlit/config.toml       tema claro, menu lateral azul-marinho
└── requirements.txt
```

## 5. Regra de ouro do projeto

> **O Python não decide nada de planejamento.** Ele só (1) prepara dados, (2) chama o Prolog, (3) apresenta o resultado. Existe um teste (`test_python_nao_contem_solver`) que garante que nenhuma biblioteca de otimização (scipy, ortools, pulp…) entrou no Python.

Se você precisar mudar **como o plano é escolhido**, a mudança é em `prolog/`. Se precisar mudar **como algo aparece**, é em `python/interface/` ou `python/services/explicar.py`.
