# Planejamento e otimização do consumo energético residencial (Prolog)

Protótipo acadêmico de Programação Lógica. **Prolog (SWI-Prolog + CLP(FD)) resolve o problema**; Python apenas prepara dados, persiste em **arquivos JSON** (sem banco de dados) e exibe resultados (CLI/Streamlit).

## Execução rápida
```bash
pip install -r requirements.txt          # e instale o SWI-Prolog (swipl >= 9)
python -m python.cli init                # cria dados/ (JSON) com tarifas OFICIAIS da ANEEL (Equatorial PA e CEEE-D) + residência demo
streamlit run python/interface/app.py
```

## Windows / SWI-Prolog
O motor precisa do SWI-Prolog (`swipl.exe`). Se aparecer *"SWI-Prolog (swipl) não encontrado"* (ou dezenas de falhas no `pytest`):
1. Instale em https://www.swi-prolog.org/Download.html marcando **"Add swipl to the system PATH"**.
2. **Feche e reabra o terminal** (o Git Bash só enxerga o PATH novo em uma janela nova) e confira com `swipl --version`.
3. Alternativa sem mexer no PATH: defina `SWIPL` com o caminho do executável:
   - **Git Bash:** `export SWIPL='C:/Program Files/swipl/bin/swipl.exe'`
   - **PowerShell:** `$env:SWIPL = 'C:\Program Files\swipl\bin\swipl.exe'`

O programa procura nesta ordem: variável `SWIPL` → PATH → `C:\Program Files\swipl\bin`. Sem o `swipl`, apenas os testes de armazenamento/importadores passam; os que usam o motor falham (o `pytest` avisa isso no cabeçalho).

## Arquitetura Prolog (`prolog/`)

| Arquivo | Conteúdo | Conceitos |
|---|---|---|
| `fatos.pl` | fatos dinâmicos, escalas | fatos |
| `regras.pl` | tempo, tarifas, custo, `viola/2`, `valida/1` | regras, unificação, negação, listas |
| `restricoes.pl` | variáveis, `cumulative/2`, disjunções | CLP(FD) |
| `planejamento.pl` | gerar-e-testar recursivo (`between/3`, `\+`) | recursão, backtracking |
| `otimizacao.pl` | `element/3` + `labeling([min(C)])`, diagnóstico | otimização, CLP(FD) |
| `explicacao.pl` | textos, alternativas descartadas | consultas |
| `main.pl` | JSON → fatos → motor → JSON | — |

### Diagnóstico e Explicabilidade
* **Infactibilidade:** identifica causas diretas, sugere relaxamentos que restauram a factibilidade e isola o **conjunto mínimo em conflito** (filtro por deleção).
* **Alternativas descartadas:** lista os horários mais baratos da janela e a regra específica que os rejeitou.
