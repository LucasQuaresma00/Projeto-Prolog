"""Ponte Python -> motor Prolog (subprocesso + JSON).

Esta camada NAO resolve nada: serializa o cenario, chama o SWI-Prolog e
devolve o JSON produzido pelo motor. Toda decisao de planejamento
(busca, restricoes, otimizacao, diagnostico) acontece em prolog/.

Escolha de integracao: subprocesso em vez de PySwip -- sem dependencia de
bibliotecas nativas/versoes, erros isolados no processo filho, facil de depurar
(basta rodar `swipl -q -s prolog/main.pl -g main -t halt < cenario.json`).
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MAIN_PL = RAIZ / "prolog" / "main.pl"


class ErroMotor(RuntimeError):
    """Falha de infraestrutura (swipl ausente, timeout, saida invalida)."""


class ErroEntrada(ErroMotor):
    """O motor rejeitou o cenario (dados invalidos)."""


def _candidatos_windows() -> list[Path]:
    """Pastas padrao de instalacao do SWI-Prolog no Windows."""
    if os.name != "nt":
        return []
    bases = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    out = []
    for b in filter(None, bases):
        out += [Path(b) / "swipl" / "bin" / "swipl.exe",
                Path(b) / "Programs" / "swipl" / "bin" / "swipl.exe"]
    return out


MSG_SWIPL = (
    "SWI-Prolog (swipl) nao encontrado. Instale-o (https://www.swi-prolog.org/Download.html) "
    "e marque 'Add swipl to the system PATH' (feche e reabra o terminal depois), ou defina a "
    "variavel de ambiente SWIPL com o caminho do executavel "
    "(ex.: C:\\Program Files\\swipl\\bin\\swipl.exe)."
)


def localizar_swipl() -> str:
    """Ordem: variavel SWIPL -> PATH -> pastas padrao do Windows."""
    env = os.environ.get("SWIPL")
    if env:
        achado = shutil.which(env) or (env if Path(env).is_file() else None)
        if not achado:
            raise ErroMotor(f"A variavel SWIPL aponta para '{env}', que nao existe. {MSG_SWIPL}")
        return achado
    exe = shutil.which("swipl")
    if exe:
        return exe
    for c in _candidatos_windows():
        if c.is_file():
            return str(c)
    raise ErroMotor(MSG_SWIPL)


# ------------------------------------------------------------ desempenho
# 1) Estado salvo (qsave): o swipl carrega prolog/*.pl e as bibliotecas uma unica
#    vez e grava um arquivo .state; as chamadas seguintes sobem em ~50 ms em vez
#    de ~180 ms. Se algo falhar, volta ao modo original (carregar os .pl).
# 2) Cache de resultados: o motor e uma funcao pura do cenario, entao a mesma
#    requisicao devolve a mesma resposta sem novo subprocesso.
_LOCK_ESTADO = threading.Lock()
_CACHE: dict[str, dict] = {}
_CACHE_MAX = 256
_USAR_ESTADO = os.environ.get("ENERGIA_SEM_ESTADO") != "1"


def _caminho_estado() -> Path:
    base = Path(os.environ.get("ENERGIA_CACHE", tempfile.gettempdir())) / "energia_motor"
    base.mkdir(parents=True, exist_ok=True)
    return base / "motor.state"


def _fontes_prolog() -> list[Path]:
    return sorted((RAIZ / "prolog").glob("*.pl"))


def _estado_valido(est: Path) -> bool:
    if not est.is_file():
        return False
    t = est.stat().st_mtime
    return all(f.stat().st_mtime <= t for f in _fontes_prolog())


def garantir_estado() -> str | None:
    """Caminho do estado salvo (criando-o se preciso) ou None se nao for possivel."""
    if not _USAR_ESTADO:
        return None
    try:
        est = _caminho_estado()
        if _estado_valido(est):
            return str(est)
        with _LOCK_ESTADO:
            if _estado_valido(est):
                return str(est)
            tmp = est.with_suffix(f".{os.getpid()}.tmp")
            r = subprocess.run([localizar_swipl(), "-q", "-o", str(tmp), "-c", str(MAIN_PL)],
                               capture_output=True, text=True, timeout=120)
            if r.returncode != 0 or not tmp.is_file():
                tmp.unlink(missing_ok=True)
                return None
            os.replace(tmp, est)
            return str(est)
    except (OSError, subprocess.SubprocessError, ErroMotor):
        return None


def limpar_cache() -> None:
    _CACHE.clear()


def _comando() -> list[str]:
    estado = garantir_estado()
    if estado:
        return [localizar_swipl(), "-x", estado, "-q", "-g", "main", "-t", "halt"]
    return [localizar_swipl(), "-q", "-s", str(MAIN_PL), "-g", "main", "-t", "halt"]


def executar(requisicao: dict, timeout: float = 60.0) -> dict:
    """Envia o cenario ao motor Prolog e devolve o resultado (dict). Usa cache."""
    chave = json.dumps(requisicao, sort_keys=True, ensure_ascii=False)
    if chave in _CACHE:
        return copy.deepcopy(_CACHE[chave])
    resp = _executar_sem_cache(requisicao, timeout)
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[chave] = copy.deepcopy(resp)
    return resp


def _executar_sem_cache(requisicao: dict, timeout: float = 60.0) -> dict:
    cmd = _comando()
    try:
        proc = subprocess.run(
            cmd,
            input=json.dumps(requisicao, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except OSError as exc:
        raise ErroMotor(f"Nao foi possivel executar o SWI-Prolog ({cmd[0]}): {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ErroMotor(
            f"O motor excedeu o tempo limite de {timeout:.0f}s "
            "(instancia grande demais para este motor/modelo)."
        ) from exc

    saida = proc.stdout.strip()
    if not saida:
        raise ErroMotor(f"O motor nao produziu saida (codigo {proc.returncode}). "
                        f"stderr: {proc.stderr.strip()[:500]}")
    try:
        resp = json.loads(saida)
    except json.JSONDecodeError as exc:
        raise ErroMotor(f"Saida do motor nao e JSON valido: {saida[:300]!r}") from exc

    if resp.get("status") == "erro":
        classe = ErroEntrada if resp.get("tipo") == "entrada" else ErroMotor
        raise classe(resp.get("mensagem", "erro desconhecido"))
    return resp
