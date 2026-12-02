"""Importacao/normalizacao do catalogo de equipamentos (INMETRO / PBE e cadastro manual).

O PBE nao oferece API estavel: as tabelas sao publicadas em planilhas/paginas
com colunas que variam por categoria. Por isso:
  * `ler_catalogo_csv` le o CSV padronizado do projeto (datasets/catalogo_equipamentos.csv);
  * `ler_pbe_csv` aceita um CSV exportado do PBE e mapeia colunas por ALIASES
    (ajuste ALIASES_PBE conforme a planilha real baixada -- NAO validado contra
    o arquivo oficial, apenas contra CSVs sinteticos nos testes).
"""
from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

CAMPOS = [
    "tipo", "fabricante", "modelo", "potencia_w", "consumo_kwh_mes",
    "categoria", "duracao_tipica_min", "fonte",
]

ALIASES_PBE = {
    "fabricante": ["marca", "fabricante", "empresa"],
    "modelo": ["modelo", "modelo comercial"],
    "potencia_w": ["potencia (w)", "potencia", "potência (w)", "potência"],
    "consumo_kwh_mes": ["consumo (kwh/mes)", "consumo (kwh/mês)", "consumo", "ence (kwh/mes)"],
}


def numero(txt) -> float | None:
    """'1.234,56' / '1234,56' / '1234.56' -> float; vazio/invalido -> None."""
    if txt is None:
        return None
    s = str(txt).strip()
    if not s or s.lower() in {"nan", "n/d", "-", "nd"}:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _abrir(caminho):
    raw = Path(caminho).read_bytes()
    for enc in ("utf-8-sig", "latin-1"):
        try:
            texto = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    dialeto = ";" if texto.count(";") > texto.count(",") else ","
    return csv.DictReader(io.StringIO(texto), delimiter=dialeto)


def ler_catalogo_csv(caminho) -> list[dict]:
    """CSV padronizado do projeto -> registros normalizados."""
    regs = []
    for lin in _abrir(caminho):
        reg = {c: (lin.get(c) or "").strip() or None for c in CAMPOS}
        for c in ("potencia_w", "consumo_kwh_mes", "duracao_tipica_min"):
            reg[c] = numero(reg[c])
        if not reg["tipo"] or not reg["modelo"]:
            raise ValueError(f"linha de catalogo sem tipo/modelo: {lin}")
        if reg["potencia_w"] is None and reg["consumo_kwh_mes"] is None:
            raise ValueError(f"{reg['modelo']}: informe potencia_w ou consumo_kwh_mes")
        reg["categoria"] = reg["categoria"] or "flexivel"
        regs.append(reg)
    return regs


def ler_pbe_csv(caminho, tipo: str, categoria: str = "flexivel",
                duracao_tipica_min: int | None = None) -> list[dict]:
    """CSV exportado do PBE -> registros de catalogo (fonte = 'INMETRO/PBE')."""
    regs = []
    hoje = date.today().isoformat()
    for lin in _abrir(caminho):
        chaves = {k.strip().lower(): v for k, v in lin.items() if k}

        def pega(campo):
            for alias in ALIASES_PBE[campo]:
                if alias in chaves and chaves[alias] not in (None, ""):
                    return chaves[alias]
            return None

        modelo = pega("modelo")
        if not modelo:
            continue
        pot, cons = numero(pega("potencia_w")), numero(pega("consumo_kwh_mes"))
        if pot is None and cons is None:
            continue                      # sem dado utilizavel: ignora a linha
        regs.append({
            "tipo": tipo, "fabricante": (pega("fabricante") or "").strip() or None,
            "modelo": modelo.strip(), "potencia_w": pot,
            "consumo_kwh_mes": cons,
            "categoria": categoria, "duracao_tipica_min": duracao_tipica_min,
            "fonte": "INMETRO/PBE",
        })
    return regs


def potencia_de_referencia_w(reg: dict) -> float:
    """Potencia usada no planejamento.

    - Equipamento com potencia informada: usa-a (nominal ou media estimada).
    - Sem potencia mas com consumo mensal (ex.: geladeira PBE): potencia MEDIA
      = kWh/mes * 1000 / (30*24). Aproximacao, documentada no README.
    """
    if reg.get("potencia_w"):
        return float(reg["potencia_w"])
    return float(reg["consumo_kwh_mes"]) * 1000.0 / (30 * 24)
