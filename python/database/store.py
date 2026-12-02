"""Persistencia em arquivos JSON (substitui o SQLite).

Estrutura da pasta de dados (padrao: ./dados):
    catalogo.json       lista de equipamentos do catalogo
    tarifas.json        tarifas (com fonte e vigencia)
    bandeiras.json      bandeiras tarifarias por competencia 'AAAA-MM'
    residencias.json    residencias, com seus usos e incompatibilidades embutidos

Garantias:
  * gravacao ATOMICA: escreve em arquivo temporario e renomeia (os.replace), entao
    um erro no meio da gravacao nao corrompe o arquivo existente;
  * sem cache em memoria: cada operacao le do disco, entao funciona entre as
    threads do Streamlit e reflete edicoes manuais nos arquivos;
  * um lock por processo serializa leitura-modificacao-gravacao;
  * as validacoes que o SQL fazia (categoria, modalidade, unicidade, potencia > 0)
    estao reimplementadas aqui e cobertas por testes.

NAO ha protecao contra DOIS PROCESSOS gravando ao mesmo tempo (adequado ao
prototipo de uma residencia). As funcoes mantem os nomes/assinaturas da antiga
camada SQL; `conn` agora e um `Armazenamento`. Os registros sao dicts.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path

CATEGORIAS = ("flexivel", "limitado", "fixo")
MODALIDADES = ("convencional", "branca")
POSTOS = ("unico", "fora_ponta", "intermediario", "ponta")

_LOCK = threading.RLock()


class ErroDados(ValueError):
    """Dado invalido ou arquivo JSON ilegivel."""


class Armazenamento:
    def __init__(self, pasta: str | os.PathLike = "dados"):
        self.pasta = Path(pasta)

    def caminho(self, nome: str) -> Path:
        return self.pasta / nome

    def ler(self, nome: str, padrao):
        p = self.caminho(nome)
        if not p.exists():
            return padrao
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ErroDados(f"{p} nao e um JSON valido: {exc}") from exc

    def gravar(self, nome: str, dados) -> None:
        p = self.caminho(nome)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise


# ----------------------------------------------------------------- ciclo de vida
def conectar(pasta: str = "dados") -> Armazenamento:
    return Armazenamento(pasta)


def inicializar(conn: Armazenamento) -> None:
    conn.pasta.mkdir(parents=True, exist_ok=True)


def _proximo_id(itens: list[dict]) -> int:
    return max((i["id"] for i in itens), default=0) + 1


def _inteiro(v, nome: str):
    """None passa; 120.0 -> 120; 120.5 ou texto -> erro. (O SQLite fazia isso pela afinidade INTEGER.)"""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError) as exc:
        raise ErroDados(f"{nome} deve ser numerico: {v!r}") from exc
    if f != int(f):
        raise ErroDados(f"{nome} deve ser inteiro: {v!r}")
    return int(f)


def _exige(cond: bool, msg: str) -> None:
    if not cond:
        raise ErroDados(msg)


# ------------------------------------------------------------------- catalogo
def inserir_catalogo(conn, regs: list[dict]) -> int:
    with _LOCK:
        cat = conn.ler("catalogo.json", [])
        for r in regs:
            categoria = r.get("categoria") or "flexivel"
            categoria = "flexivel" if categoria == "limitado" else categoria      # "limitado" = programavel (legado)
            _exige(categoria in CATEGORIAS, f"categoria invalida: {categoria}")
            _exige(bool(r.get("tipo")) and bool(r.get("modelo")), "catalogo exige tipo e modelo")
            novo = {
                "tipo": r["tipo"], "fabricante": r.get("fabricante") or "", "modelo": r["modelo"],
                "potencia_w": r.get("potencia_w"),
                "consumo_kwh_mes": r.get("consumo_kwh_mes"), "categoria": categoria,
                "duracao_tipica_min": _inteiro(r.get("duracao_tipica_min"), "duracao_tipica_min"),
                "fonte": r.get("fonte") or "manual",
            }
            chave = (novo["tipo"], novo["fabricante"], novo["modelo"])
            existente = next((c for c in cat if (c["tipo"], c["fabricante"], c["modelo"]) == chave), None)
            if existente:
                existente.update(novo)            # substitui mantendo o id
            else:
                cat.append({"id": _proximo_id(cat), **novo})
        conn.gravar("catalogo.json", cat)
    return len(regs)


def buscar_catalogo(conn, termo: str | None = None, tipo: str | None = None) -> list[dict]:
    cat = conn.ler("catalogo.json", [])
    if tipo:
        cat = [c for c in cat if c["tipo"] == tipo]
    if termo:
        t = termo.lower()
        cat = [c for c in cat if t in c["modelo"].lower() or t in c["fabricante"].lower()
               or t in c["tipo"].lower()]
    return sorted(cat, key=lambda c: (c["tipo"], c["fabricante"], c["modelo"]))


# ---------------------------------------------------------- tarifas / bandeiras
def inserir_tarifas(conn, regs: list[dict]) -> int:
    n = 0
    with _LOCK:
        tar = conn.ler("tarifas.json", [])
        for r in regs:
            if not r.get("vigencia_ini"):
                continue
            _exige(r["modalidade"] in MODALIDADES, f"modalidade invalida: {r['modalidade']}")
            _exige(r["posto"] in POSTOS, f"posto invalido: {r['posto']}")
            _exige(r["preco_kwh"] is not None and r["preco_kwh"] >= 0, "preco_kwh invalido")
            _exige(bool(r.get("fonte")), "tarifa exige fonte")
            novo = {k: r.get(k) for k in ("distribuidora", "subgrupo", "modalidade", "posto", "te_kwh",
                                          "tusd_kwh", "preco_kwh", "vigencia_ini", "vigencia_fim",
                                          "fonte", "data_atualizacao")}
            chave = ("distribuidora", "subgrupo", "modalidade", "posto", "vigencia_ini")
            existente = next((t for t in tar if all(t[k] == novo[k] for k in chave)), None)
            if existente:
                existente.update(novo)
            else:
                tar.append({"id": _proximo_id(tar), **novo})
            n += 1
        conn.gravar("tarifas.json", tar)
    return n


def listar_tarifas(conn) -> list[dict]:
    return conn.ler("tarifas.json", [])


def inserir_bandeiras(conn, regs: list[dict]) -> int:
    with _LOCK:
        ban = {b["competencia"]: b for b in conn.ler("bandeiras.json", [])}
        for r in regs:
            _exige(r["adicional_kwh"] is not None and r["adicional_kwh"] >= 0, "adicional invalido")
            _exige(bool(r.get("fonte")), "bandeira exige fonte")
            ban[r["competencia"]] = {k: r.get(k) for k in
                                     ("competencia", "bandeira", "adicional_kwh", "fonte", "data_atualizacao")}
        conn.gravar("bandeiras.json", sorted(ban.values(), key=lambda b: b["competencia"]))
    return len(regs)


def listar_bandeiras(conn) -> list[dict]:
    return conn.ler("bandeiras.json", [])


def tarifa_vigente(conn, distribuidora, subgrupo, modalidade, posto, data_iso):
    """Tarifa vigente na data (ISO, comparacao lexicografica); a de inicio mais recente vence."""
    cand = [t for t in listar_tarifas(conn)
            if t["distribuidora"] == distribuidora and t["subgrupo"] == subgrupo
            and t["modalidade"] == modalidade and t["posto"] == posto
            and t["vigencia_ini"] <= data_iso
            and (t["vigencia_fim"] is None or t["vigencia_fim"] >= data_iso)]
    return max(cand, key=lambda t: t["vigencia_ini"]) if cand else None


def tarifa_proxima(conn, distribuidora, subgrupo, modalidade, posto, data_iso, tolerancia_dias=366):
    """Fallback para datas fora de qualquer vigencia: a tarifa cuja vigencia esta mais perto da data
    (ate `tolerancia_dias`). Devolve (tarifa, dias_de_distancia) ou (None, None)."""
    from datetime import date
    alvo = date.fromisoformat(data_iso)
    melhor, dist = None, None
    for t in listar_tarifas(conn):
        if (t["distribuidora"], t["subgrupo"], t["modalidade"], t["posto"]) != (distribuidora, subgrupo, modalidade, posto):
            continue
        ini = date.fromisoformat(t["vigencia_ini"])
        fim = date.fromisoformat(t["vigencia_fim"]) if t["vigencia_fim"] else date.max
        d = (ini - alvo).days if alvo < ini else (alvo - fim).days if alvo > fim else 0
        if d <= tolerancia_dias and (dist is None or d < dist):
            melhor, dist = t, d
    return melhor, dist


def bandeira_do_mes(conn, competencia: str):
    return next((b for b in listar_bandeiras(conn) if b["competencia"] == competencia), None)


# ------------------------------------------------------------------ residencias
# "tarifa_branca" ({fora_ponta, intermediario, ponta} em R$/kWh), "tarifa_ilustrativa" e
# "cenario_planejamento" sustentam a interface de planejamento (cenario unico, Tarifa Branca configuravel).
CAMPOS_RESIDENCIA = {"nome", "distribuidora", "modalidade", "limite_potencia_w", "faixas",
                     "tarifa_branca", "tarifa_ilustrativa", "cenario_planejamento"}


def _valida_residencia(campos: dict) -> None:
    if "modalidade" in campos:
        _exige(campos["modalidade"] in MODALIDADES, f"modalidade invalida: {campos['modalidade']}")
    lim = campos.get("limite_potencia_w")
    _exige(lim is None or lim > 0, "limite_potencia_w deve ser positivo")


def criar_residencia(conn, nome, distribuidora=None, modalidade="convencional",
                     limite_potencia_w=None) -> int:
    _exige(bool(nome), "residencia exige nome")
    campos = dict(modalidade=modalidade, limite_potencia_w=limite_potencia_w)
    _valida_residencia(campos)
    with _LOCK:
        res = conn.ler("residencias.json", [])
        rid = _proximo_id(res)
        res.append({"id": rid, "nome": nome, "distribuidora": distribuidora,
                    "modalidade": modalidade, "limite_potencia_w": limite_potencia_w,
                    "usos": [], "incompatibilidades": []})
        conn.gravar("residencias.json", res)
    return rid


def _residencia_mutavel(res: list[dict], rid: int) -> dict:
    r = next((x for x in res if x["id"] == rid), None)
    _exige(r is not None, f"residencia {rid} nao encontrada")
    return r


def atualizar_residencia(conn, rid: int, **campos) -> None:
    invalidos = set(campos) - CAMPOS_RESIDENCIA
    _exige(not invalidos, f"campos invalidos: {sorted(invalidos)}")
    _valida_residencia(campos)
    if not campos:
        return
    with _LOCK:
        res = conn.ler("residencias.json", [])
        _residencia_mutavel(res, rid).update(campos)
        conn.gravar("residencias.json", res)


def obter_residencia(conn, rid: int):
    return next((r for r in conn.ler("residencias.json", []) if r["id"] == rid), None)


def listar_residencias(conn) -> list[dict]:
    return sorted(conn.ler("residencias.json", []), key=lambda r: r["id"])


# ------------------------------------------------------------------------ usos
def adicionar_uso(conn, residencia_id, rotulo, nome, potencia_w, categoria,
                  duracao_min=None, janela_ini_min=None, janela_fim_min=None,
                  dias=("util", "fim_semana"), quantidade=1,
                  habitual_inicio_min=None, catalogo_id=None) -> int:
    _exige(bool(rotulo) and " " not in rotulo, "rotulo obrigatorio e sem espacos")
    _exige(categoria in CATEGORIAS, f"categoria invalida: {categoria}")
    _exige(potencia_w is not None and potencia_w > 0, "potencia_w deve ser positiva")
    quantidade = _inteiro(quantidade, "quantidade")
    _exige(quantidade >= 1, "quantidade deve ser >= 1")
    duracao_min = _inteiro(duracao_min, "duracao_min")
    janela_ini_min = _inteiro(janela_ini_min, "janela_ini_min")
    janela_fim_min = _inteiro(janela_fim_min, "janela_fim_min")
    habitual_inicio_min = _inteiro(habitual_inicio_min, "habitual_inicio_min")
    with _LOCK:
        res = conn.ler("residencias.json", [])
        r = _residencia_mutavel(res, residencia_id)
        _exige(all(u["rotulo"] != rotulo for u in r["usos"]), f"rotulo duplicado: {rotulo}")
        todos = [u for x in res for u in x["usos"]]
        uid = _proximo_id(todos)
        r["usos"].append({
            "id": uid, "residencia_id": residencia_id, "catalogo_id": catalogo_id,
            "rotulo": rotulo, "nome": nome, "potencia_w": potencia_w, "quantidade": quantidade,
            "categoria": categoria, "duracao_min": duracao_min, "janela_ini_min": janela_ini_min,
            "janela_fim_min": janela_fim_min, "dias": ",".join(dias),
            "habitual_inicio_min": habitual_inicio_min})
        conn.gravar("residencias.json", res)
    return uid


def listar_usos(conn, residencia_id: int) -> list[dict]:
    r = obter_residencia(conn, residencia_id)
    return sorted(r["usos"], key=lambda u: u["id"]) if r else []


def atualizar_uso(conn, uso_id: int, **campos) -> None:
    """Edita um uso existente (mesmas validacoes de `adicionar_uso`). Campos: nome, potencia_w,
    duracao_min, janela_ini_min, janela_fim_min, habitual_inicio_min (None remove o habitual)."""
    permitidos = {"nome", "potencia_w", "duracao_min", "janela_ini_min", "janela_fim_min", "habitual_inicio_min"}
    invalidos = set(campos) - permitidos
    _exige(not invalidos, f"campos invalidos: {sorted(invalidos)}")
    for k in ("duracao_min", "janela_ini_min", "janela_fim_min", "habitual_inicio_min"):
        if k in campos:
            campos[k] = _inteiro(campos[k], k)
    if "potencia_w" in campos:
        _exige(campos["potencia_w"] is not None and campos["potencia_w"] > 0, "potencia_w deve ser positiva")
    if "nome" in campos:
        _exige(bool(str(campos["nome"]).strip()), "nome obrigatorio")
    with _LOCK:
        res = conn.ler("residencias.json", [])
        uso = next((u for r in res for u in r["usos"] if u["id"] == uso_id), None)
        _exige(uso is not None, f"uso {uso_id} nao encontrado")
        uso.update(campos)
        conn.gravar("residencias.json", res)


def remover_uso(conn, uso_id: int) -> None:
    with _LOCK:
        res = conn.ler("residencias.json", [])
        for r in res:
            r["usos"] = [u for u in r["usos"] if u["id"] != uso_id]
        conn.gravar("residencias.json", res)


def adicionar_incompatibilidade(conn, residencia_id, a, b) -> None:
    with _LOCK:
        res = conn.ler("residencias.json", [])
        r = _residencia_mutavel(res, residencia_id)
        if [a, b] not in r["incompatibilidades"]:
            r["incompatibilidades"].append([a, b])
        conn.gravar("residencias.json", res)


def listar_incompatibilidades(conn, residencia_id: int) -> list[dict]:
    r = obter_residencia(conn, residencia_id)
    return [{"rotulo_a": a, "rotulo_b": b} for a, b in (r["incompatibilidades"] if r else [])]

