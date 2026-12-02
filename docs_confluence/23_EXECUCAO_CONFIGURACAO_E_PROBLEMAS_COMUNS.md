# 23 — Execução, configuração e problemas comuns

## 1. Pré-requisitos

| Item | Versão | Como verificar |
|---|---|---|
| **SWI-Prolog** | 9.x | `swipl --version` |
| **Python** | 3.10+ (testado em 3.14) | `python --version` |
| Pacotes Python | `requirements.txt` | `pip list` |

### Instalação

**Windows**

1. Baixe o SWI-Prolog em *swi-prolog.org → Download → Stable release (64-bit)*.
2. Na instalação, marque **"Add swipl to the system PATH"**.
3. Abra um **novo** terminal e rode `swipl --version`.
4. No Python: `python -m pip install -r requirements.txt`.

**Linux (Debian/Ubuntu)**

```bash
sudo apt install swi-prolog
python3 -m pip install -r requirements.txt
```

**Se o `swipl` não está no PATH:** defina `SWIPL` com o caminho completo.

```bat
set SWIPL="C:\Program Files\swipl\bin\swipl.exe"
```
```bash
export SWIPL=/usr/bin/swipl
```

## 2. Primeira execução (passo a passo)

```bash
cd energia
python -m pip install -r requirements.txt
python -m python.cli init                         # (opcional) cria dados/ com catálogo, tarifas ANEEL e a residência de demonstração (id 1) para a CLI
python -m python.cli planejar --bandeira amarela  # teste rápido no terminal (residência 1)
python -m streamlit run python/interface/app.py   # abre o painel no navegador (3 páginas)
```

O Streamlit imprime um endereço (`http://localhost:8501`). Para parar: `Ctrl+C` no terminal.

- **A interface não depende do `init`**: ao abrir, ela cria sozinha (se faltar) o **"Cenário de demonstração"** (limite 6000 W, 4 equipamentos, tarifas **ilustrativas**) em `dados/residencias.json`. Se o `init` já criou a residência 1, o cenário vira uma residência **nova** (normalmente id 2); a CLI continua usando a 1 por padrão.
- A interface antiga de 7 páginas ainda roda isolada: `python -m streamlit run python/interface/app_legado.py` (usa a residência do `init`).

## 3. Variáveis de ambiente

| Variável | Uso | Padrão |
|---|---|---|
| `SWIPL` | caminho do executável do SWI-Prolog | procura no PATH e em pastas padrão do Windows |
| `ENERGIA_DADOS` | pasta dos arquivos JSON (interface atual e legada) | `dados` |
| `ENERGIA_SEM_ESTADO` | `1` desliga o estado salvo (qsave) do motor e volta a carregar os `.pl` a cada chamada | ligado |
| `ENERGIA_CACHE` | pasta onde o estado salvo `energia_motor/motor.state` é gravado | pasta temporária do sistema |

A CLI usa `--dados PASTA` (antes do comando) em vez da variável.

## 4. Fluxo de trabalho típico

```
1. abrir o painel                         (Streamlit; o cenário de demonstração é criado sozinho)
2. Configurações → limite de potência, preços e horários dos postos → Salvar
   (valores iniciais são ILUSTRATIVOS; troque pelos da sua distribuidora)
3. Equipamentos → Adicionar / editar: potência, duração, janela permitida e horário habitual
4. Planejamento → Otimizar horários → ver economia, programação, linha do tempo e potência
5. alterou algo? o resultado é marcado como desatualizado: otimize de novo
```

CLI (opcional, sobre a residência do `init`): `init` (uma vez) → `planejar` / `mes` / `impacto`.

## 5. Problemas comuns

| Sintoma | Causa | Solução |
|---|---|---|
| `SWI-Prolog (swipl) nao encontrado` | não instalado ou fora do PATH | instale e/ou defina `SWIPL`; abra **novo** terminal |
| `Erro: residencia 1 nao encontrada` (CLI) | pasta de dados vazia/diferente | rode `init` (e use o mesmo `--dados`) |
| `ModuleNotFoundError: python` | rodou de dentro de outra pasta | execute **da raiz do projeto** (`energia/`), usando `python -m python.cli …` |
| `ModuleNotFoundError: streamlit` | dependências não instaladas | `python -m pip install -r requirements.txt` |
| `Page not found` no Streamlit | versão antiga do Streamlit | `pip install -U "streamlit>=1.50"` |
| Tela mostra tarifa/valor estranho | valores ilustrativos ou pasta `dados/` antiga | na interface, ajuste em Configurações; na CLI, apague `dados/` e rode `init` ou confira `tarifas.json` |
| "sem tarifa branca … vigente em AAAA-MM" | mês fora da vigência das tarifas | escolha um mês dentro da vigência ou atualize o CSV da ANEEL |
| "bandeira invalida" | valor fora de `verde/amarela/vermelha_p1/vermelha_p2` | use um desses |
| `O motor excedeu o tempo limite` | motor `puro` com muitos aparelhos | use `clpfd` (padrão) |
| `SEM SOLUCAO` (CLI) / painel "Sem programação possível" (interface) | restrições impossíveis | leia o **conjunto minimal em conflito** e os relaxamentos sugeridos: aumentar limite, ampliar janela ou retirar aparelho |
| "Cadastre ao menos um equipamento antes de otimizar." | cenário sem equipamentos programáveis | Equipamentos → Adicionar |
| "Defina o limite máximo de potência em Configurações." / "O preço do posto … deve ser maior que zero." | configuração incompleta | corrigir em Configurações |
| "Os horários dos postos tarifários não podem se sobrepor." / "Há um horário de posto tarifário inválido." | faixas incoerentes | ajustar início/fim da ponta e do intermediário |
| "Não foi possível executar o motor Prolog" (interface) | `swipl` ausente, `SWIPL` inválido ou timeout | ver as linhas de `swipl` acima |
| "O motor Prolog recusou o cenário" | o Prolog rejeitou dados (`ErroEntrada`) | corrigir o dado citado na mensagem |
| Aviso âmbar "Equipamentos ou configurações mudaram…" | resultado de uma versão anterior do cenário | clicar em **Otimizar horários** |
| Mensagens do Prolog sem acentos (causas, motivos) | texto gerado pelo motor | limitação conhecida (doc 28) |
| "Residencia sem distribuidora definida" ao usar `planejar --residencia 2` | o cenário da interface não tem distribuidora | use a residência 1 na CLI |
| Motor lento na 1ª execução | cria o estado salvo (`motor.state`) | normal; recriado quando um `.pl` muda; `ENERGIA_SEM_ESTADO=1` desliga |
| Acentos quebrados no CMD | página de código | `chcp 65001` (o sistema já usa UTF-8 internamente) |
| `JSON invalido` em `dados/*.json` | edição manual com erro de vírgula/aspas | corrija o arquivo (o erro informa o caminho) ou apague e rode `init` |
| Porta 8501 ocupada | outro Streamlit rodando | `--server.port 8502` |
| Editou `postos.py` e nada mudou | a interface atual usa as faixas do cenário (Configurações), não `postos.py`; na CLI, o cache de resultados é por requisição | edite em Configurações; na CLI rode de novo |

## 6. Depuração do motor à mão

1. Salve um cenário em `cenario.json` (exemplo na página `09_PROLOG_main.md`).
2. Rode:

```bash
swipl -q -s prolog/main.pl -g main -t halt < cenario.json
```

3. A saída é o JSON de resposta (em uma linha). Para ler melhor: `... | python -m json.tool`.
4. Ou use `python -m python.cli cenario cenario.json --json`.

**Consultar o Prolog interativamente:**

```bash
swipl prolog/main.pl
?- duracao_slots(45, N).        % N = 2
?- janela_slots(490, 1320, Lo, Hi).   % Lo = 17, Hi = 44
?- halt.
```

## 7. Estrutura de entrega e versão

- Para entregar: compactar a pasta `energia/` **sem** `__pycache__`, `.pytest_cache` e `dados/`.
- Para entregar também sem `.pytest_cache`. A pasta `docs_confluence/` contém esta documentação (um `.md` por arquivo/funcionalidade).
- Versões testadas: SWI-Prolog 9.0.4, Python 3.14, Streamlit 1.67.

## 8. Limitações conhecidas (para ser transparente ao apresentar)

| Limitação | Efeito |
|---|---|
| Horários de ponta/intermediário da Equatorial PA medidos no gráfico (aproximados) | resultado pode variar levemente; o sistema avisa |
| Estimativa = só TE + TUSD + bandeira (**sem tributos**) | não é a fatura completa |
| Interface atual: um cenário, Tarifa Branca com valores iniciais ilustrativos, só dia útil, sem bandeira | o usuário deve informar os preços da sua distribuidora |
| Mês = soma de dias típicos; feriados só pela CLI | estimativa, não previsão exata |
| Catálogo = amostra real do PBE, não a base completa | usuário informa potência do seu aparelho |
| Potência do ar-condicionado = carga total a 35 °C | média real é menor |
| Armazenamento JSON sem proteção contra 2 processos gravando juntos | adequado a protótipo de uma residência |
| Bandeira do mês é escolhida pelo usuário | a ANEEL define a cor mensalmente |
| Aparelhos têm potência constante durante o uso | simplificação (ex.: compressor do ar cicla) |
| Um único conjunto de preferências (janelas) por aparelho por dia | sem múltiplos usos com horários distintos no mesmo dia (cadastrar como quantidade 2) |
