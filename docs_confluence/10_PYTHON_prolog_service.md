# 10 — `python/services/prolog_service.py` — Ponte Python → Prolog

## 1. Objetivo

É a **única** peça do Python que conversa com o motor. Ela:

1. localiza o executável `swipl`;
2. envia o cenário em JSON pelo *stdin*;
3. lê o JSON de resposta do *stdout*;
4. transforma falhas em **exceções claras**;
5. reaproveita resultados e acelera a partida do motor (cache e estado salvo, seção 3.5).

Ela **não resolve nada** — é só o "cabo" entre as duas linguagens.

**Onde fica:** `python/services/prolog_service.py` (177 linhas).

## 2. Por que subprocesso e não PySwip?

| Subprocesso (`swipl` + JSON) | PySwip (biblioteca nativa) |
|---|---|
| Sem dependência de DLL/versão | Exige compatibilidade exata com a versão do SWI-Prolog |
| Falha do Prolog não derruba o Python | Falha pode derrubar o processo Python |
| Dá para depurar rodando o comando à mão | Mais difícil de depurar |
| Timeout fácil (`subprocess.run(timeout=…)`) | Timeout difícil |

## 3. Código comentado

### 3.1 Exceções

```python
class ErroMotor(RuntimeError):   """Falha de infraestrutura (swipl ausente, timeout, saída inválida)."""
class ErroEntrada(ErroMotor):    """O motor rejeitou o cenário (dados inválidos)."""
```

`ErroEntrada` **herda** de `ErroMotor`: quem captura `ErroMotor` pega os dois; quem quer tratar só dado inválido captura `ErroEntrada`.

### 3.2 Onde está o `swipl`? (`localizar_swipl`)

Ordem de busca:

1. Variável de ambiente **`SWIPL`** (caminho completo ou nome no PATH). Se apontar para algo inexistente → erro explicando.
2. `swipl` no **PATH** (`shutil.which`).
3. **Pastas padrão do Windows**: `%ProgramFiles%\swipl\bin\swipl.exe`, `%ProgramFiles(x86)%…`, `%LOCALAPPDATA%\Programs\swipl\bin\swipl.exe`.
4. Se nada achar → `ErroMotor` com instruções de instalação (`MSG_SWIPL`).

```python
def localizar_swipl() -> str:
    env = os.environ.get("SWIPL")
    if env:
        achado = shutil.which(env) or (env if Path(env).is_file() else None)
        if not achado:
            raise ErroMotor(f"A variavel SWIPL aponta para '{env}', que nao existe. {MSG_SWIPL}")
        return achado
    exe = shutil.which("swipl")
    if exe: return exe
    for c in _candidatos_windows():
        if c.is_file(): return str(c)
    raise ErroMotor(MSG_SWIPL)
```

### 3.3 Execução (`executar`)

`executar` primeiro consulta o cache (seção 3.5) e, se não houver, chama `_executar_sem_cache`, que monta o comando com `_comando()` e roda o subprocesso:

```python
def _executar_sem_cache(requisicao: dict, timeout: float = 60.0) -> dict:
    cmd = _comando()   # [swipl, "-x", motor.state, "-q", "-g", "main", "-t", "halt"]  ou
                       # [swipl, "-q", "-s", main.pl, "-g", "main", "-t", "halt"]
    proc = subprocess.run(cmd, input=json.dumps(requisicao, ensure_ascii=False),
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    ...
```

| Parte | Função |
|---|---|
| `-q` | silencioso (sem banner) |
| `-s main.pl` | carrega o motor (modo sem estado salvo) |
| `-x motor.state` | carrega o estado salvo (modo rápido) |
| `-g main -t halt` | executa `main/0` e encerra |
| `input=json.dumps(...)` | envia o cenário pelo stdin |
| `capture_output=True` | captura stdout e stderr |
| `encoding="utf-8"` | acentos corretos no Windows |
| `timeout` | 60 s por padrão |

### 3.4 Tratamento de falhas

| Falha | Exceção | Mensagem |
|---|---|---|
| `OSError` ao abrir o processo | `ErroMotor` | "Nao foi possivel executar o SWI-Prolog (...)" |
| `TimeoutExpired` | `ErroMotor` | "O motor excedeu o tempo limite de 60s (instancia grande demais...)" |
| stdout vazio | `ErroMotor` | "O motor nao produziu saida (codigo N). stderr: ..." |
| stdout não é JSON | `ErroMotor` | "Saida do motor nao e JSON valido: ..." |
| `status == "erro"` e `tipo == "entrada"` | `ErroEntrada` | a mensagem do Prolog |
| `status == "erro"` e outro tipo | `ErroMotor` | a mensagem do Prolog |

### 3.5 Estado salvo e cache de resultados

| Mecanismo | Como funciona | Controle |
|---|---|---|
| **Estado salvo (qsave)** | `garantir_estado()` roda `swipl -q -o motor.state -c prolog/main.pl` uma vez, na pasta `energia_motor/` do diretório temporário; as chamadas seguintes sobem com `swipl -x motor.state` (≈ 50 ms em vez de ≈ 180 ms). O estado é recriado se algum `prolog/*.pl` for mais novo (`_estado_valido`). Qualquer falha ao criá-lo volta ao modo de carregar os `.pl`. | `ENERGIA_SEM_ESTADO=1` desliga; `ENERGIA_CACHE=PASTA` muda onde o arquivo é gravado |
| **Cache de resultados** | O motor é função pura do cenário: a chave é o JSON da requisição ordenado (`sort_keys`); devolve `copy.deepcopy`, sem novo subprocesso. Até 256 entradas (descarta a mais antiga). | `limpar_cache()` esvazia; a interface chama antes de cada **Otimizar horários**; testes que mudam o ambiente (ex.: `SWIPL` inválido) também |

> Resultado `infactivel` **não** é erro: o JSON volta normalmente com `status: "infactivel"` e quem chamou decide como mostrar.

## 4. Exemplo de uso

```python
from python.services.prolog_service import executar

resp = executar({"modalidade": "convencional",
                 "tarifa": {"convencional": 0.80},
                 "equipamentos": [
                     {"id": "lavar", "potencia_w": 1000, "categoria": "flexivel",
                      "duracao_min": 60, "janela_ini_min": 480, "janela_fim_min": 1320}]})
print(resp["status"], resp["programacao"][0]["inicio"])
```

Depuração equivalente, sem Python:

```bash
echo '{"modalidade":"convencional","tarifa":{"convencional":0.8},"equipamentos":[]}' \
  | swipl -q -s prolog/main.pl -g main -t halt
```

## 5. Comportamentos e casos de borda

- Cada chamada **que não acerta o cache** abre **um processo novo** (não há vazamento de estado entre requisições; com o estado salvo, custo ≈ dezenas de ms). Requisições idênticas seguintes saem do cache.
- Aceita acentos (UTF-8 nos dois lados).
- O motor `puro` com muitas tarefas pode estourar o `timeout` → `ErroMotor`; a CLI permite `--timeout`.

## 6. Testes que cobrem

| Teste | O que garante |
|---|---|
| `test_swipl_ausente` | mensagem clara quando o `swipl` não existe |
| `test_localizar_swipl_usa_pastas_padrao_do_windows` | busca nas pastas do Windows |
| `test_variavel_swipl_invalida_da_erro_claro` | `SWIPL` apontando para lugar errado |
| `test_erro_de_entrada` | erro do Prolog vira `ErroEntrada` |
| `test_timeout_do_motor_puro_em_instancia_grande` | timeout vira `ErroMotor` |
| `test_python_nao_contem_solver` | nenhum solver Python foi adicionado |
| `test_cache_devolve_copia_igual_sem_novo_subprocesso` | o cache devolve cópia igual sem novo subprocesso |
| `test_estado_salvo_gera_o_mesmo_resultado` | motor com `qsave` dá o mesmo resultado que o modo sem estado |

## 7. Erros comuns

| Sintoma | Causa provável | Correção |
|---|---|---|
| "SWI-Prolog (swipl) nao encontrado" | não instalado / fora do PATH | instalar e marcar "Add swipl to PATH"; ou definir `SWIPL` |
| "O motor nao produziu saida" | erro de sintaxe em `.pl` | rodar o comando à mão e ler o stderr |
| Acentos quebrados | terminal sem UTF-8 | já tratado via `encoding="utf-8"`; no CMD use `chcp 65001` |
