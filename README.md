# Planejamento e otimização do consumo energético residencial (Prolog)

Protótipo acadêmico de Programação Lógica. **Prolog (SWI-Prolog + CLP(FD)) resolve o problema**;
Python apenas prepara dados, persiste em **arquivos JSON** (sem banco de dados) e exibe resultados (CLI/Streamlit).

## Execução rápida
```bash
pip install -r requirements.txt          # e instale o SWI-Prolog (swipl >= 9)
python -m python.cli init                # cria dados/ (JSON) com tarifas OFICIAIS da ANEEL (Equatorial PA e CEEE-D) + residência demo
python -m python.cli planejar --mes 2026-11            # motor CLP(FD)
python -m python.cli planejar --mes 2026-11 --motor puro
python -m python.cli cenario cenario.json              # sem a pasta de dados
streamlit run python/interface/app.py
python -m pytest tests -q                # 128 testes (inclui a suíte plunit)
swipl -q -g run_tests -t halt tests/prolog/test_motor.pl   # só o motor
```
Motor direto: `swipl -q -s prolog/main.pl -g main -t halt < cenario.json`.

## Windows / SWI-Prolog
O motor precisa do SWI-Prolog (`swipl.exe`). Se aparecer *"SWI-Prolog (swipl) nao encontrado"* (ou dezenas de falhas no `pytest`):
1. Instale em https://www.swi-prolog.org/Download.html marcando **"Add swipl to the system PATH"**.
2. **Feche e reabra o terminal** (o Git Bash só enxerga o PATH novo em uma janela nova) e confira com `swipl --version`.
3. Alternativa sem mexer no PATH: defina `SWIPL` com o caminho do executável, por exemplo
   - Git Bash: `export SWIPL='C:\Program Files\swipl\bin\swipl.exe'`
   - PowerShell: `$env:SWIPL = 'C:\Program Files\swipl\bin\swipl.exe'`

O programa procura nesta ordem: variável `SWIPL` → PATH → `C:\Program Files\swipl\bin`. Sem o `swipl`, só os testes de
armazenamento/importadores passam; os que usam o motor falham (o `pytest` avisa isso no cabeçalho).

## Modelo (decisões de projeto)
- **Um dia, 48 intervalos de 30 min.** Tipo de dia `util`/`fim_semana` (Tarifa Branca não tem ponta em fim de semana).
- **Tarefas contínuas e não interruptíveis**; duração arredondada **para cima** a múltiplos de 30 min
  (conservador para o limite de potência; a energia reportada usa a duração em slots). Janelas só encolhem.
- **Geladeira (`fixo`)** = carga constante, subtraída do limite de potência; nunca é deslocada.
- **Inteiros:** W; preço em 1e-6 R$/kWh; custo interno = W × preço por slot; R$ = custo/2·10⁹.
- **Tarifa Branca está no MVP**: com tarifa convencional todo escalonamento válido custa o mesmo
  (o sistema reporta economia 0, sem inventar ganho). Bandeira é constante no mês: altera o valor, não os horários.
- **Prioridade/horário preferencial/prazo** não entram no modelo (janelas rígidas apenas). Prazo = fim da janela.
- **Compatibilidade** = lista de pares que não podem se sobrepor.
- **Desempate determinístico:** menor custo, depois menor início lexicográfico (tarefas por id).

## Persistência em JSON (`python/database/store.py`)
Pasta `dados/` (criada por `init`; outra pasta com `--dados` ou `ENERGIA_DADOS`):
`catalogo.json`, `tarifas.json`, `residencias.json` (com usos e incompatibilidades embutidos)
e `historico/N.json` (um arquivo por planejamento). Tarifas e catálogo guardam **fonte, data de atualização e vigência**.
- **Gravação atômica** (arquivo temporário + `os.replace`): falha no meio não corrompe o arquivo.
- **Sem cache em memória**: cada operação lê do disco (seguro entre as threads do Streamlit; aceita edição manual).
- **Validações que o SQL fazia** reimplementadas e testadas: categoria/modalidade/posto válidos, potência > 0,
  rótulo único por residência, unicidade de catálogo/tarifa/bandeira (recarregar substitui, não duplica),
  inteiros normalizados (`120.0` → `120`), tarifa vigente = a de início mais recente na data.
- **Limite:** não protege contra dois processos gravando ao mesmo tempo (adequado a uma residência/protótipo).
- O motor Prolog **não conhece** esses arquivos: recebe o cenário por JSON.

## Prolog (`prolog/`)
| Arquivo | Conteúdo | Conceitos |
|---|---|---|
| `fatos.pl` | fatos dinâmicos, escalas | fatos |
| `regras.pl` | tempo, tarifas, custo, `viola/2`, `valida/1` | regras, unificação, negação, listas |
| `restricoes.pl` | variáveis, `cumulative/2`, disjunções | CLP(FD) |
| `planejamento.pl` | gerar-e-testar recursivo (`between/3`, `\+`) | recursão, backtracking |
| `otimizacao.pl` | `element/3` + `labeling([min(C)])`, diagnóstico | otimização, CLP(FD) |
| `explicacao.pl` | textos, alternativas descartadas | consultas |
| `main.pl` | JSON → fatos → motor → JSON | — |

Infactibilidade: causas diretas, relaxamentos que restauram a factibilidade e **conjunto mínimo em conflito**
(filtro por deleção). Alternativas descartadas: horários mais baratos da janela + regra que os rejeita.

## Escala medida (potência limitada a 4 kW, janela 08–23h, timeout 20 s)
| Tarefas | Puro (ms) | CLP(FD) (ms) |
|---|---|---|
| 3 | 285 | 33 |
| 5 | > 20 000 | 62 |
| 10 | > 20 000 | 130 |
| 20 | > 20 000 | 576 |

## Validação
- **Oráculo independente** (força bruta em Python com `Fraction`, só nos testes): 24 cenários aleatórios × 2 motores,
  conferindo custo ótimo, horários (incluindo desempate) e infactibilidade.
- Casos de solução conhecida, exemplo da especificação (R$ 9,11 no cenário-base), bordas, entradas inválidas,
  tarifa convencional sem economia, bandeira sem efeito nos horários, Python sem solver (teste estático).

## Limitações e avisos honestos
- **Tarifas** (`datasets/tarifas_aneel_B1_residencial.csv`): extraídas do CSV oficial da ANEEL (Tarifa de Aplicação, B1 residencial), conferidas com o site da distribuidora (CEEE-D 1,00431 R$/kWh; Equatorial PA 1,04322, REH 3.608/2026). Os prints enviados eram da **CEEE-D (Equatorial RS)**, não da Pará.
- **Bandeiras**: cor escolhida pelo usuário; adicionais em `python/data/bandeiras.py` (verde 0; amarela 0,01885; vermelha P1 0,04463; P2 0,07877 R$/kWh).
- **Postos**: faixas de ponta/intermediário são dados (`python/data/postos.py`). Os da Equatorial PA foram **medidos no relógio** (≈15:30–18:00 ponta; 14:00–15:30 intermediário) — aproximados, confirme na distribuidora. Sem dado, usa-se o padrão ANEEL 18–21h.
- Novos comandos: `python -m python.cli mes --bandeira amarela` (consumo por posto e custo do mês nas 4 bandeiras) e `python -m python.cli impacto --rotulo tv --potencia 120 --duracao 240 --janela 18:00-23:00` (quanto um aparelho novo acrescenta). Também na aba "Mês e novo aparelho" do Streamlit.
- Limitações: janela dentro de um mesmo dia (sem virar a meia-noite); duração arredondada p/ cima a 30 min e potência a W inteiro (com aviso); feriados só se informados; mês = soma de dias típicos.
  nos arquivos JSON e na saída. O importador `python/data/aneel.py` assume nomes de coluna e unidades do CSV da ANEEL
  **não verificados contra o arquivo oficial** (o site não pôde ser consultado nesta sessão): informe a unidade
  explicitamente (`R$/MWh` etc.) e confira o CSV real antes de usar.
- Importador PBE (`inmetro.py`) é por aliases de coluna, testado só com CSV sintético; o catálogo incluído é
  de referência, **não** dados do PBE. EPE e REFIT não foram implementados (fora do MVP).
- Estimativa de energia apenas (TE+TUSD+bandeira); sem tributos. Potência nominal × tempo é aproximação.
- Ar-condicionado de 4 h é um bloco contínuo (limitação do MVP).
- Janela de ponta/intermediário usa o padrão 18–21h com ±1 h; ajuste conforme a distribuidora.


## Interface (Streamlit)

`python -m streamlit run python/interface/app.py` (testado com Streamlit 1.67; requer >= 1.50). Detalhes e relatório da reformulação: `docs_confluence/28_REFORMULACAO_INTERFACE.md`.

- **Menu lateral:** Planejamento · Equipamentos · Configurações.
- **Planejamento:** equipamentos, configurações (limite e Tarifa Branca), botão **Otimizar horários** e resultados (resumo financeiro, programação recomendada, linha do tempo de 24 h, potência simultânea, explicação). Tudo calculado pelo motor Prolog (CLP(FD)); a interface só prepara os dados e exibe.
- A interface anterior (7 páginas) está em `python/interface/app_legado.py`.
