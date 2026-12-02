"""Importacao/normalizacao de tarifas e bandeiras (ANEEL - Dados Abertos).

Formato validado contra o arquivo real "tarifas-homologadas-distribuidoras-energia-
eletrica.csv" (ANEEL Dados Abertos; delimitador ';', decimal ',', preco em R$/MWh;
colunas DscBaseTarifaria, DscSubGrupo, DscModalidadeTarifaria, NomPostoTarifario,
VlrTUSD, VlrTE...). Resultado conferido com os valores do site da distribuidora
(CEEE-D: convencional 1,00431 R$/kWh). A unidade continua sendo parametro EXPLICITO.

Saida normalizada: precos em R$/kWh (TE+TUSD), com origem e vigencia.
"""
from __future__ import annotations

import csv
import io
import unicodedata
from datetime import date
from pathlib import Path

from .inmetro import numero

COL = {
    "distribuidora": ["SigAgente", "NomAgente", "Distribuidora"],
    "subgrupo": ["DscSubGrupo", "Subgrupo"],
    "modalidade": ["DscModalidadeTarifaria", "Modalidade"],
    "base": ["DscBaseTarifaria", "Base"],
    "detalhe": ["DscDetalhe", "Detalhe"],
    "classe": ["DscClasse", "Classe"],
    "subclasse": ["DscSubClasse", "Subclasse"],
    "posto": ["NomPostoTarifario", "Posto"],
    "unidade": ["DscUnidadeTerciaria", "Unidade"],
    "te": ["VlrTE", "TE"],
    "tusd": ["VlrTUSD", "TUSD"],
    "vig_ini": ["DatInicioVigencia", "InicioVigencia"],
    "vig_fim": ["DatFimVigencia", "FimVigencia"],
    "competencia": ["DatCompetencia", "Competencia"],
    "bandeira": ["NomBandeiraAcionada", "Bandeira"],
    "adicional": ["VlrAdicionalBandeira", "Adicional"],
}

# Fator de conversao para R$/kWh.
UNIDADES_PRECO = {"R$/MWh": 1 / 1000, "R$/kWh": 1.0, "R$/100kWh": 1 / 100}


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s or "")
                   if unicodedata.category(c) != "Mn").strip().lower()


def _ler(caminho) -> list[dict]:
    raw = Path(caminho).read_bytes()
    for enc in ("utf-8-sig", "latin-1"):
        try:
            texto = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    primeira = texto.splitlines()[0] if texto else ""
    delim = ";" if primeira.count(";") > primeira.count(",") else ","
    return list(csv.DictReader(io.StringIO(texto), delimiter=delim))


def _col(lin: dict, campo: str):
    for nome in COL[campo]:
        if nome in lin and lin[nome] not in (None, ""):
            return lin[nome].strip()
    return None


def _data(txt):
    if not txt:
        return None
    txt = txt.strip()[:10]
    try:
        return date.fromisoformat(txt).isoformat()
    except ValueError:
        d, m, a = txt.split("/")              # dd/mm/aaaa
        return date(int(a), int(m), int(d)).isoformat()


POSTOS = {"ponta": "ponta", "intermediario": "intermediario",
          "fora ponta": "fora_ponta", "fora de ponta": "fora_ponta",
          "nao se aplica": "unico"}


FONTE_TARIFAS = "ANEEL - Dados Abertos (tarifas das distribuidoras)"
FONTE_BANDEIRAS = "ANEEL - Dados Abertos (bandeiras tarifarias)"


def ler_tarifas(caminho, unidade_preco: str, distribuidora: str | None = None,
                subgrupo: str = "B1", subclasse: str = "residencial",
                fonte: str = FONTE_TARIFAS, base: str = "Tarifa de Aplicação") -> list[dict]:
    """Tarifas residenciais (B1) -> registros normalizados em R$/kWh.

    `fonte` identifica a origem gravada nos dados; dados de exemplo DEVEM usar um
    rotulo que contenha 'ILUSTRATIVO' (a interface avisa o usuario)."""
    if unidade_preco not in UNIDADES_PRECO:
        raise ValueError(f"unidade_preco deve ser um de {sorted(UNIDADES_PRECO)}")
    fator = UNIDADES_PRECO[unidade_preco]
    hoje = date.today().isoformat()
    regs = []
    for lin in _ler(caminho):
        if _sem_acento(_col(lin, "subgrupo") or "") != _sem_acento(subgrupo):
            continue
        if subclasse and _sem_acento(_col(lin, "subclasse") or _col(lin, "classe") or "") != _sem_acento(subclasse):
            continue
        dist = _col(lin, "distribuidora")
        if distribuidora and _sem_acento(dist or "") != _sem_acento(distribuidora):
            continue
        # O arquivo real traz 2 bases: "Tarifa de Aplicação" (a que o consumidor paga,
        # confere com o site da distribuidora) e "Base Econômica" (referência).
        b = _col(lin, "base")
        if b and _sem_acento(b) != _sem_acento(base):
            continue
        # Linhas com detalhe (SCEE, APE, geração...) não são a tarifa residencial comum.
        d = _col(lin, "detalhe")
        if d and _sem_acento(d) != "nao se aplica":
            continue
        mod = _sem_acento(_col(lin, "modalidade") or "")
        if mod not in {"convencional", "branca"}:
            continue
        un = _col(lin, "unidade")
        if un and _sem_acento(un) not in {"mwh", "kwh"}:
            continue                       # ignora linhas em R$/kW (demanda)
        te, tusd = numero(_col(lin, "te")), numero(_col(lin, "tusd"))
        if te is None or tusd is None:
            continue
        posto = POSTOS.get(_sem_acento(_col(lin, "posto") or "nao se aplica"))
        if posto is None:
            continue
        if (mod == "convencional") != (posto == "unico"):
            continue                       # convencional nao tem posto; branca tem
        regs.append({
            "distribuidora": dist, "subgrupo": subgrupo.upper(), "modalidade": mod,
            "posto": posto, "te_kwh": round(te * fator, 5), "tusd_kwh": round(tusd * fator, 5),
            "preco_kwh": round((te + tusd) * fator, 5),
            "vigencia_ini": _data(_col(lin, "vig_ini")),
            "vigencia_fim": _data(_col(lin, "vig_fim")),
            "fonte": fonte,
            "data_atualizacao": hoje,
        })
    return regs


NOMES_BANDEIRA = {"verde": "verde", "amarela": "amarela",
                  "vermelha patamar 1": "vermelha_p1", "vermelha p1": "vermelha_p1",
                  "vermelha patamar 2": "vermelha_p2", "vermelha p2": "vermelha_p2"}


def ler_bandeiras(caminho, unidade_adicional: str, fonte: str = FONTE_BANDEIRAS) -> list[dict]:
    """Bandeiras tarifarias -> competencia ('AAAA-MM'), bandeira, adicional R$/kWh."""
    if unidade_adicional not in UNIDADES_PRECO:
        raise ValueError(f"unidade_adicional deve ser um de {sorted(UNIDADES_PRECO)}")
    fator = UNIDADES_PRECO[unidade_adicional]
    hoje = date.today().isoformat()
    regs = []
    for lin in _ler(caminho):
        comp = _data(_col(lin, "competencia"))
        nome = NOMES_BANDEIRA.get(_sem_acento(_col(lin, "bandeira") or ""))
        val = numero(_col(lin, "adicional"))
        if not comp or not nome or val is None:
            continue
        regs.append({"competencia": comp[:7], "bandeira": nome,
                     "adicional_kwh": val * fator,
                     "fonte": fonte, "data_atualizacao": hoje})
    return regs
