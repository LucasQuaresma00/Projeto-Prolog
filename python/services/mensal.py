"""Estimativa mensal e impacto de um novo aparelho (preparo/apresentacao, sem decisao).

O motor Prolog planeja UM dia (util e fim de semana). Aqui apenas:
  1. pede ao motor os dois tipos de dia;
  2. multiplica pelo numero de dias do mes (util x fim de semana/feriado);
  3. converte kWh por posto em R$ para cada bandeira (kWh x (tarifa do posto + adicional)).
Premissas: cada dia e programado de forma otima; feriados so contam se informados;
o mes e uma soma de dias "tipicos" (uso real varia); sem tributos.
"""
from __future__ import annotations

import calendar
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from ..data.bandeiras import ADICIONAL_KWH
from . import cenario, prolog_service

POSTOS = ("ponta", "intermediario", "fora_ponta")


def contar_dias(mes: str, feriados: tuple[str, ...] = ()) -> dict:
    """Dias uteis (seg-sex, exceto feriados informados) e fins de semana/feriados do mes 'AAAA-MM'."""
    a, m = map(int, mes.split("-"))
    fer = set(feriados)
    util = fim = 0
    for d in range(1, calendar.monthrange(a, m)[1] + 1):
        dt = date(a, m, d)
        if dt.weekday() < 5 and dt.isoformat() not in fer:
            util += 1
        else:
            fim += 1
    return {"util": util, "fim_semana": fim}


def aparelho_extra(rotulo: str, nome: str, potencia_w: float, duracao_min: int, quantidade: int = 1,
                   janela_ini_min: int = 0, janela_fim_min: int = 1440,
                   dias=("util", "fim_semana"), categoria: str = "flexivel") -> list[dict]:
    """Equipamentos (um por unidade) para simular a inclusao de um aparelho."""
    ids = cenario._ids(rotulo, quantidade)
    out = []
    for i in ids:
        e = {"id": i, "nome": nome if quantidade == 1 else f"{nome} ({i})",
             "potencia_w": potencia_w, "categoria": categoria}
        if categoria != "fixo":
            e.update(duracao_min=duracao_min, janela_ini_min=janela_ini_min,
                     janela_fim_min=janela_fim_min, dias=list(dias))
        out.append(e)
    return out


def custo_do_dia(req: dict, kwh_posto: dict, adicional: float) -> float:
    """R$ de um dia a partir dos kWh por posto: sum kWh x (tarifa do posto + adicional)."""
    t = req["tarifa"]
    total = 0.0
    for posto, kwh in kwh_posto.items():
        base = t["convencional"] if req["modalidade"] == "convencional" else t["branca"][posto]
        total += kwh * (base + adicional)
    return total


def estimar_mes(conn, residencia_id: int, mes: str, bandeira: str | None = None, motor: str = "clpfd",
                feriados: tuple[str, ...] = (), extras: list[dict] | None = None,
                modalidade: str | None = None) -> dict:
    dias = contar_dias(mes, feriados)
    kwh = {p: 0.0 for p in POSTOS}
    custo_band = {b: 0.0 for b in ADICIONAL_KWH}
    avisos: list[str] = []
    problemas: list[dict] = []
    pedidos = []
    economia = 0.0          # economia do mes frente ao horario habitual (None se algum dia nao tiver habitual)
    for tipo, n in dias.items():
        if n == 0:
            continue
        req, meta = cenario.montar_requisicao(conn, residencia_id, tipo, mes, motor, modalidade, bandeira)
        for a in meta["avisos"]:
            if a not in avisos:
                avisos.append(a)
        if extras:
            req["equipamentos"] = req["equipamentos"] + extras
        pedidos.append((tipo, n, req))
    # as chamadas ao motor sao independentes: rodam em paralelo (subprocessos)
    with ThreadPoolExecutor(max_workers=max(1, len(pedidos))) as ex:
        respostas = list(ex.map(lambda p: prolog_service.executar(p[2]), pedidos))
    for (tipo, n, req), resp in zip(pedidos, respostas):
        if resp["status"] != "ok":
            problemas.append({"dia": tipo, "mensagem": resp["mensagem"],
                              "causas": resp.get("causas_diretas", []),
                              "relaxamentos": resp.get("relaxamentos_que_resolvem", [])})
            continue
        for p in POSTOS:
            kwh[p] += resp["consumo_por_posto_kwh"][p] * n
        eco = (resp.get("economia") or {}).get("rs")
        economia = None if (eco is None or economia is None) else economia + eco * n
        for b, add in ADICIONAL_KWH.items():
            custo_band[b] += custo_do_dia(req, resp["consumo_por_posto_kwh"], add) * n
    total = sum(kwh.values())
    return {"mes": mes, "dias": dias, "kwh_por_posto": kwh, "kwh_total": total,
            "percentual_ponta": (100 * kwh["ponta"] / total) if total else 0.0,
            "custo_por_bandeira_rs": custo_band,
            "custo_rs": custo_band[bandeira] if bandeira else None,
            "economia_rs": economia if bandeira else None,
            "avisos": avisos, "problemas": problemas, "bandeira": bandeira}


def impacto_novo_aparelho(conn, residencia_id: int, mes: str, extras: list[dict],
                          bandeira: str | None = None, motor: str = "clpfd",
                          feriados: tuple[str, ...] = ()) -> dict:
    """Compara o mes SEM e COM o aparelho: variacao de kWh por posto e de R$ em cada bandeira."""
    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(estimar_mes, conn, residencia_id, mes, bandeira, motor, feriados)
        f2 = ex.submit(estimar_mes, conn, residencia_id, mes, bandeira, motor, feriados, extras)
        antes, depois = f1.result(), f2.result()
    if antes["problemas"] or depois["problemas"]:
        return {"antes": antes, "depois": depois, "delta": None}     # sem solucao: nao ha diferenca valida
    d = {
        "kwh_por_posto": {p: depois["kwh_por_posto"][p] - antes["kwh_por_posto"][p] for p in POSTOS},
        "kwh_total": depois["kwh_total"] - antes["kwh_total"],
        "custo_por_bandeira_rs": {b: depois["custo_por_bandeira_rs"][b] - antes["custo_por_bandeira_rs"][b]
                                  for b in ADICIONAL_KWH},
    }
    return {"antes": antes, "depois": depois, "delta": d}
