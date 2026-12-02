"""Graficos da interface (Altair). Apresentam o que o motor devolveu; nao calculam otimizacao.

- linha_do_tempo: 24 h, uma linha por equipamento; postos tarifarios ao fundo, janela permitida, horario
  habitual e horario recomendado pelo Prolog (quando houver).
- grafico_potencia: potencia simultanea por intervalo de 30 min contra o limite configurado.
"""
from __future__ import annotations

import math

import altair as alt
import pandas as pd

from ..services import explicar
from .estilo import AZUL, POSTO_TOM, VERMELHO, faixa_de_postos, hhmm

CINZA = "#98A2BC"
AMBAR_LIMITE = "#D9770A"
FONTE = "Inter, system-ui, sans-serif"


def _cfg(chart: alt.Chart | alt.LayerChart) -> alt.LayerChart:
    return (chart.configure(font=FONTE, background="transparent")
            .configure_view(stroke=None)
            .configure_axis(labelColor="#5A6785", titleColor="#5A6785", labelFontSize=11, titleFontSize=11,
                            domainColor="#D5DAEA", tickColor="#D5DAEA", gridColor="#EDEFF6"))


def _horas(label_expr: str = "datum.value + 'h'") -> alt.Axis:
    return alt.Axis(values=list(range(0, 25, 2)), labelExpr=label_expr, grid=True, title=None)


def _slots(dur_min: int) -> int:
    return math.ceil(dur_min / 30)          # mesma regra do motor: duracao arredondada para cima


def linha_do_tempo(req: dict, resp: dict | None = None) -> alt.LayerChart:
    """Linha do tempo de 24 h. `req` = cenario enviado ao motor; `resp` = retorno do motor (opcional)."""
    eqs = [e for e in req["equipamentos"] if e.get("categoria") != "fixo"]
    nomes = [e["nome"] for e in eqs]
    rec = {p["id"]: p for p in resp["programacao"]} if resp and resp.get("status") == "ok" else {}

    bandas = pd.DataFrame([{"posto": p, "ini": a / 60, "fim": b / 60}
                           for p, a, b in faixa_de_postos(req["tarifa"].get("faixas", []))])
    janelas = pd.DataFrame([{"Equipamento": e["nome"], "ini": e["janela_ini_min"] / 60, "fim": e["janela_fim_min"] / 60,
                             "Janela": f"{hhmm(e['janela_ini_min'])}–{hhmm(e['janela_fim_min'])}"} for e in eqs])
    barras = []
    for e in eqs:
        dur = _slots(e["duracao_min"]) * 30
        if e.get("habitual_inicio_min") is not None:
            h = e["habitual_inicio_min"]
            barras.append({"Equipamento": e["nome"], "Plano": "Habitual", "ini": h / 60, "fim": (h + dur) / 60,
                           "Horário": f"{hhmm(h)}–{hhmm(h + dur)}"})
        p = rec.get(e["id"])
        if p:
            ini = p["inicio_slot"] * 30
            barras.append({"Equipamento": e["nome"], "Plano": "Recomendado", "ini": ini / 60,
                           "fim": (ini + p["duracao_slots"] * 30) / 60, "Horário": f"{p['inicio']}–{p['fim']}"})
    barras = pd.DataFrame(barras, columns=["Equipamento", "Plano", "ini", "fim", "Horário"])

    x = alt.X("ini:Q", scale=alt.Scale(domain=[0, 24], nice=False), axis=_horas())
    y = alt.Y("Equipamento:N", sort=nomes, title=None, axis=alt.Axis(labelLimit=180, labelFontSize=12, labelColor="#1F2A55",
                                                                      grid=False, domain=False, ticks=False))
    fundo = alt.Chart(bandas).mark_rect().encode(
        x=x, x2="fim:Q", color=alt.Color("posto:N", legend=None, scale=alt.Scale(
            domain=list(POSTO_TOM), range=list(POSTO_TOM.values()))))
    janela = alt.Chart(janelas).mark_bar(height=alt.RelativeBandSize(0.94), color=AZUL, opacity=0.11, cornerRadius=7).encode(
        x=x, x2="fim:Q", y=y, tooltip=["Equipamento", alt.Tooltip("Janela:N", title="Janela permitida")])
    layers = [fundo, janela]
    if len(barras):
        off = alt.YOffset("Plano:N", sort=["Recomendado", "Habitual"], scale=alt.Scale(paddingInner=0.12))
        marca = alt.Color("Plano:N", legend=None, scale=alt.Scale(domain=["Recomendado", "Habitual"], range=[AZUL, CINZA]))
        layers.append(alt.Chart(barras).mark_bar(cornerRadius=4).encode(
            x=x, x2="fim:Q", y=y, yOffset=off, color=marca,
            tooltip=["Equipamento", "Plano", alt.Tooltip("Horário:N", title="Horário")]))
        r = barras[barras["Plano"] == "Recomendado"].assign(lado=lambda d: d["fim"] > 19.6)
        for esq, nome_ in ((True, "esq"), (False, "dir")):
            sub = r[r["lado"] == esq]
            if len(sub):
                layers.append(alt.Chart(sub).mark_text(
                    align="right" if esq else "left", dx=-6 if esq else 6, fontSize=11, fontWeight=600, color=AZUL).encode(
                    x="ini:Q" if esq else "fim:Q", y=y, yOffset=off, text="Horário:N"))
    altura = max(len(eqs), 1) * 60 + 34
    return _cfg(alt.layer(*layers).resolve_scale(color='independent').properties(height=altura))


def _pontos_degrau(curva: list[int]) -> pd.DataFrame:
    return pd.DataFrame({"h": [s / 2 for s in range(len(curva) + 1)], "W": curva + [curva[-1]]})


def grafico_potencia(req: dict, resp: dict | None = None) -> alt.LayerChart:
    """Potencia simultanea. Sem `resp`, mostra so os eixos e o limite (estado de espera)."""
    limite = req.get("limite_potencia_w")
    rec = explicar.curva_potencia(resp["programacao"]) if resp and resp.get("status") == "ok" else None
    hab_prog = (resp or {}).get("habitual") or {}
    hab = explicar.curva_potencia(hab_prog["programacao"]) if hab_prog.get("programacao") else None
    topo = max([limite or 0] + (rec or [0]) + (hab or [0])) * 1.18 or 1000
    x = alt.X("h:Q", scale=alt.Scale(domain=[0, 24], nice=False), axis=_horas())
    y = alt.Y("W:Q", scale=alt.Scale(domain=[0, topo]), axis=alt.Axis(title="Potência (W)", format=",.0f"))
    camadas = []
    if hab:
        excesso = pd.DataFrame([{"ini": s / 2, "fim": (s + 1) / 2, "de": limite, "ate": w, "Intervalo": f"{hhmm(s * 30)}–{hhmm(s * 30 + 30)}",
                                 "Potência": f"{w} W"} for s, w in enumerate(hab) if limite and w > limite])
        if len(excesso):
            camadas.append(alt.Chart(excesso).mark_rect(color=VERMELHO, opacity=0.35).encode(
                x=alt.X("ini:Q", scale=alt.Scale(domain=[0, 24], nice=False)), x2="fim:Q", y="de:Q", y2="ate:Q",
                tooltip=["Intervalo", alt.Tooltip("Potência:N", title="Habitual (excede o limite)")]))
        camadas.append(alt.Chart(_pontos_degrau(hab)).mark_line(interpolate="step-after", color=CINZA, strokeDash=[5, 4], strokeWidth=2).encode(x=x, y=y))
    if rec:
        d = _pontos_degrau(rec)
        camadas.append(alt.Chart(d).mark_area(interpolate="step-after", color=AZUL, opacity=0.16).encode(x=x, y=y))
        camadas.append(alt.Chart(d).mark_line(interpolate="step-after", color=AZUL, strokeWidth=2.4).encode(x=x, y=y))
        dados = pd.DataFrame([{"ini": s / 2, "fim": (s + 1) / 2, "Intervalo": f"{hhmm(s * 30)}–{hhmm(s * 30 + 30)}",
                               "Recomendado": f"{w} W", "Habitual": f"{hab[s]} W" if hab else "—"} for s, w in enumerate(rec)])
        camadas.append(alt.Chart(dados).mark_rect(opacity=0).encode(
            x=alt.X("ini:Q", scale=alt.Scale(domain=[0, 24], nice=False)), x2="fim:Q",
            tooltip=["Intervalo", "Recomendado", "Habitual"]))
    if limite:
        ref = pd.DataFrame({"W": [limite], "rot": [f"Limite {limite:,} W".replace(",", ".")]})
        camadas.append(alt.Chart(ref).mark_rule(color=AMBAR_LIMITE, strokeDash=[6, 4], strokeWidth=2).encode(y=alt.Y("W:Q", scale=alt.Scale(domain=[0, topo]))))
        camadas.append(alt.Chart(ref).mark_text(align="left", baseline="bottom", dx=6, dy=-4, color=AMBAR_LIMITE, fontWeight=600, fontSize=11).encode(
            y=alt.Y("W:Q", scale=alt.Scale(domain=[0, topo])), x=alt.value(0), text="rot:N"))
    return _cfg(alt.layer(*camadas).resolve_scale(color='independent').properties(height=260))
