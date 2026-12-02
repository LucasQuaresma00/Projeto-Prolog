"""Identidade visual da aplicacao: CSS e pequenos componentes HTML (funcoes puras, sem Streamlit).

Paleta: azul-marinho (navegacao), azul intenso (acoes e destaques), branco (superficies),
cinza muito claro (fundo), cinza-azulado (texto secundario), verde (economia), ambar/vermelho (restricoes).
"""
from __future__ import annotations

from html import escape

NAVY, AZUL, AZUL_SUAVE = "#1B2440", "#3B4BCC", "#E8EBFB"
FUNDO, TEXTO, MUDO, LINHA = "#F3F4FA", "#111827", "#6B7790", "#E6E9F2"
VERDE, AMBAR, VERMELHO = "#15803D", "#B45309", "#B91C1C"
# tons dos postos tarifarios (fundos suaves) e das marcas
POSTO_TOM = {"fora_ponta": "#E6F4EC", "intermediario": "#FFF1D6", "ponta": "#FBE0DE"}
POSTO_MARCA = {"fora_ponta": "#2E9B5F", "intermediario": "#D9962B", "ponta": "#D64545"}
POSTO_NOME = {"fora_ponta": "Fora de ponta", "intermediario": "Intermediário", "ponta": "Ponta"}

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
:root {{ --navy:{NAVY}; --azul:{AZUL}; --azul-suave:{AZUL_SUAVE}; --fundo:{FUNDO}; --texto:{TEXTO};
        --mudo:{MUDO}; --linha:{LINHA}; --verde:{VERDE}; --ambar:{AMBAR}; --vermelho:{VERMELHO}; }}
html, body, .stApp, [data-testid="stAppViewContainer"], button, input, select, textarea {{
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif !important; }}
.stApp {{ background: var(--fundo); color: var(--texto); }}

/* ---------- cabecalho fixo (branco) ---------- */
[data-testid="stHeader"] {{ background: transparent; height: 72px; }}
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"] {{ display: none !important; }}
.cab-app {{ position: fixed; top: 0; left: 0; right: 0; height: 72px; z-index: 999970; background: #fff;
  border-bottom: 1px solid var(--linha); display: flex; align-items: center; justify-content: space-between;
  padding: 0 28px; gap: 16px; }}
.cab-app .nome {{ font-size: 1.3rem; font-weight: 700; letter-spacing: -.01em; line-height: 1.2; }}
.cab-app .desc {{ font-size: .8rem; color: var(--mudo); line-height: 1.3; }}
.cab-app .resumo {{ background: var(--azul-suave); color: #2B3AB0; font-weight: 600; font-size: .85rem;
  border-radius: 999px; padding: 8px 18px; white-space: nowrap; }}
.cab-app .resumo i {{ font-style: normal; opacity: .45; margin: 0 .5em; }}

/* ---------- menu lateral (azul-marinho) ---------- */
section[data-testid="stSidebar"] {{ top: 72px; height: calc(100vh - 72px); background: var(--navy); border: 0; }}
section[data-testid="stSidebar"] > div {{ background: var(--navy); }}
[data-testid="stSidebarHeader"] {{ height: 1.6rem; padding: 0 .6rem; margin-bottom: .6rem; }}
[data-testid="stSidebarHeader"] button, [data-testid="stSidebarCollapseButton"] button {{ color: #9FB0D9; }}
[data-testid="stSidebarNav"] {{ padding: 0 .5rem 0; }}
[data-testid="stSidebarNavSeparator"], [data-testid="stSidebarNav"] + div hr {{ display: none; }}
[data-testid="stSidebarNavLink"] {{ color: #C3CCE6 !important; border-radius: 10px; padding: .6rem .85rem;
  margin-bottom: 4px; font-weight: 500; }}
[data-testid="stSidebarNavLink"] * {{ color: inherit !important; }}
[data-testid="stSidebarNavLink"]:hover {{ background: rgba(255,255,255,.07); }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: var(--azul); color: #fff !important; font-weight: 600; }}
.rodape-menu {{ position: fixed; bottom: 18px; left: 22px; font-size: .75rem; color: #8F9BBB; line-height: 1.45; }}
.rodape-menu b {{ color: #C3CCE6; font-weight: 600; }}

/* ---------- area principal ---------- */
[data-testid="stMainBlockContainer"] {{ padding: 6.2rem 2rem 3rem; max-width: 1320px; }}
h1.pag-titulo {{ font-size: 1.65rem; font-weight: 700; letter-spacing: -.02em; margin: 0 0 .15rem; padding: 0; }}
[data-testid="stMarkdownContainer"] p.pag-desc {{ color: var(--mudo); margin: 0 0 1.1rem; font-size: .95rem; max-width: 70ch; line-height: 1.5; }}

div[class*="st-key-painel"] {{ background: #fff; border: 1px solid rgba(16,24,40,.05); border-radius: 16px;
  box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 6px 20px rgba(16,24,40,.05); padding: 1.15rem 1.3rem 1.25rem; gap: .7rem; }}
[data-testid="stMarkdownContainer"] p.p-titulo {{ font-size: 1.02rem; font-weight: 650; letter-spacing: -.01em; margin: 0; line-height: 1.3; }}
[data-testid="stMarkdownContainer"] p.p-sub, [data-testid="stMarkdownContainer"] div.p-sub {{ font-size: .82rem; color: var(--mudo); margin: .15rem 0 0; line-height: 1.45; }}
.rotulo {{ font-size: .78rem; color: var(--mudo); }}

/* ---------- indicadores (secundarios) ---------- */
.kpis {{ display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 12px; margin: 0 0 1.1rem; }}
.kpi {{ background: #fff; border-radius: 14px; padding: .7rem 1rem; box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 4px 14px rgba(16,24,40,.04);
  border: 1px solid rgba(16,24,40,.04); min-height: 74px; }}
.kpi .v {{ font-size: 1.35rem; font-weight: 700; color: #2B3AB0; letter-spacing: -.02em; line-height: 1.25; }}
.kpi .v.sem {{ color: #A8B1C6; font-weight: 600; }}
.kpi .v.ok {{ color: var(--verde); }}
.kpi .d {{ font-size: .76rem; color: var(--mudo); line-height: 1.35; }}
.kpi .d.ok {{ color: var(--verde); font-weight: 600; }}
@media (max-width: 900px) {{ .kpis {{ grid-template-columns: repeat(2, minmax(0,1fr)); }} }}

/* ---------- tabelas ---------- */
.tabela-wrap {{ overflow-x: auto; }}
table.tab {{ width: 100%; border-collapse: collapse; font-size: .88rem; border: 0 !important; }}
table.tab td, table.tab th {{ border-left: 0 !important; border-right: 0 !important; border-top: 0 !important; }}
table.tab td.nw {{ white-space: nowrap; }}
table.tab th {{ text-align: left; font-weight: 600; font-size: .74rem; color: var(--mudo); padding: .5rem .6rem;
  border-bottom: 1px solid var(--linha); white-space: nowrap; }}
table.tab td {{ padding: .62rem .6rem; border-bottom: 1px solid #F0F2F8; vertical-align: middle; }}
table.tab tr:last-child td {{ border-bottom: 0; }}
table.tab td.num, table.tab th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
.pill {{ display: inline-block; padding: .18rem .6rem; border-radius: 999px; font-weight: 650; font-size: .85rem;
  background: var(--azul-suave); color: #2B3AB0; font-variant-numeric: tabular-nums; }}
.mudo {{ color: var(--mudo); font-size: .76rem; display: block; line-height: 1.3; }}
.tag {{ display: inline-block; padding: .1rem .5rem; border-radius: 6px; font-size: .72rem; font-weight: 600; }}
.tag.amb {{ background: #FFF1D6; color: #8A4B08; }}
.tag.vrd {{ background: #E3F5EA; color: #166534; }}
.tag.cnz {{ background: #EEF0F6; color: #4A5470; }}

/* linhas de equipamentos (com botoes) */
div[class*="st-key-linha"] {{ border-bottom: 1px solid #F0F2F8; padding: .1rem 0; gap: 0; }}
div[class*="st-key-linha"]:last-child {{ border-bottom: 0; }}
div[class*="st-key-cab-eq"] {{ border-bottom: 1px solid var(--linha); padding-bottom: .1rem; }}
.celula {{ font-size: .88rem; line-height: 1.3; }}
.lbl-m {{ display: none; }}
.celula b {{ font-weight: 600; }}

/* barra 24 h */
.b24 {{ position: relative; height: 12px; border-radius: 6px; overflow: hidden; background: #EEF0F6; min-width: 120px; }}
.b24 span.f {{ position: absolute; top: 0; bottom: 0; }}
.b24 span.j {{ position: absolute; top: 2px; bottom: 2px; background: var(--azul); border-radius: 4px; opacity: .9; }}
.b24-esc {{ display: flex; justify-content: space-between; font-size: .66rem; color: var(--mudo); margin-top: 2px; }}

/* legenda e estados vazios */
.legenda {{ display: flex; flex-wrap: wrap; gap: .4rem 1.1rem; font-size: .78rem; color: #3E4863; margin: .1rem 0 .2rem; }}
.legenda .q {{ display: inline-block; width: 11px; height: 11px; border-radius: 3px; margin-right: .38rem; vertical-align: -1px; }}
.vazio {{ border: 1.5px dashed #CBD2E6; border-radius: 12px; padding: 1.1rem 1.2rem; background: #FAFBFE; color: #4A5470; font-size: .9rem; }}
.vazio b {{ color: var(--texto); }}
.alerta {{ border-radius: 12px; padding: .8rem 1rem; margin-bottom: .5rem; font-size: .9rem; line-height: 1.45; }}
.alerta.erro {{ background: #FDECEC; color: #7F1D1D; border: 1px solid #F6CACA; }}
.alerta.aviso {{ background: #FFF6E0; color: #7A4A06; border: 1px solid #F3DFAE; }}
.alerta.ok {{ background: #E8F6EE; color: #14532D; border: 1px solid #C4E8D2; }}
.alerta.info {{ background: #EEF1FD; color: #26338F; border: 1px solid #D5DBF7; }}

/* execucao */
[data-testid="stMarkdownContainer"] p.acao-titulo {{ font-size: 1.1rem; font-weight: 650; margin: 0; }}
.passos {{ display: flex; flex-wrap: wrap; gap: .3rem .5rem; margin: .55rem 0 .7rem; font-size: .74rem; color: var(--mudo); }}
.passos span {{ background: #F1F3F9; border-radius: 999px; padding: .12rem .6rem; }}

/* resumo financeiro */
.eco-grande {{ font-size: 2rem; font-weight: 700; color: var(--verde); letter-spacing: -.02em; line-height: 1.1; }}
.eco-grande.neutro {{ color: #4A5470; }}
.cmp-linha {{ display: grid; grid-template-columns: 6.2rem 1fr 5.5rem; align-items: center; gap: .7rem; font-size: .84rem; margin: .38rem 0; }}
.cmp-linha .trilho {{ background: #EEF0F6; border-radius: 6px; height: 14px; overflow: hidden; }}
.cmp-linha .barra {{ height: 100%; border-radius: 6px; }}
.cmp-linha .val {{ text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }}

/* explicacoes */
ul.expl {{ list-style: none; padding: 0; margin: 0; }}
ul.expl li {{ display: flex; gap: .65rem; padding: .5rem 0; border-bottom: 1px solid #F0F2F8; font-size: .9rem; line-height: 1.45; }}
ul.expl li:last-child {{ border-bottom: 0; }}
ul.expl .m {{ display: block; flex: 0 0 8px; width: 8px; height: 8px; border-radius: 50%; margin-top: .5rem; }}
ul.expl .mk-ok {{ background: #2E9B5F; }} ul.expl .mk-info {{ background: #9AA6C6; }} ul.expl .mk-alerta {{ background: #D9962B; }}

/* ---------- widgets ---------- */
.stButton > button, [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"] {{ border-radius: 10px; font-weight: 600; }}
[data-testid="stBaseButton-primary"] {{ background: var(--azul); border-color: var(--azul); color: #fff; }}
[data-testid="stBaseButton-primary"]:hover {{ background: #2F3DB0; border-color: #2F3DB0; }}
[data-testid="stBaseButton-secondary"] {{ background: #fff; border: 1px solid #D5DAEA; color: #1F2A55; }}
[data-testid="stBaseButton-tertiary"] {{ color: #5A6785; }}
[data-testid="stBaseButton-tertiary"]:hover {{ color: var(--azul); background: var(--azul-suave); }}
div[data-baseweb="select"] > div, div[data-baseweb="input"] > div, [data-testid="stNumberInputContainer"] {{ border-radius: 10px; }}
div[class*="st-key-acao"] {{ background: linear-gradient(0deg, #fff, #fff); }}
[data-testid="stDialog"] div[role="dialog"] {{ border-radius: 16px; }}
[data-testid="stStatus"] {{ border-radius: 12px; }}
@media (max-width: 640px) {{
  div[class*="st-key-cab-eq"] {{ display: none; }}
  .lbl-m {{ display: inline; color: var(--mudo); margin-right: .5rem; font-size: .78rem; }}
  div[class*="st-key-linha"] {{ padding: .6rem 0; gap: .15rem; }}
  div[class*="st-key-linha"] [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] {{ flex-direction: row; flex-wrap: nowrap; }}
  div[class*="st-key-linha"] [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] > div {{ min-width: 0; width: auto; flex: 0 0 auto; }}
}}
@media (max-width: 768px) {{
  .cab-app {{ padding-left: 64px; padding-right: 12px; }}
  .cab-app .resumo, .cab-app .desc {{ display: none; }}
  [data-testid="stMainBlockContainer"] {{ padding: 5.6rem 1rem 2rem; }}
  .cmp-linha {{ grid-template-columns: 5rem 1fr 4.6rem; }}
}}
@media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; animation: none !important; }} }}
</style>
"""


# ------------------------------------------------------------ formatacao (pt-BR)
def num(v: float, casas: int = 2) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def rs(v) -> str:
    return "—" if v is None else f"R$ {num(v)}"


def hhmm(minutos: int | None) -> str:
    return "—" if minutos is None else f"{minutos // 60:02d}:{minutos % 60:02d}"


# ------------------------------------------------------------ componentes HTML
def cabecalho(nome_cenario: str, n_equip: int, limite_w: int | None) -> str:
    lim = f"{num(limite_w, 0)} W" if limite_w else "sem limite"
    return ("<div class='cab-app'><div><div class='nome'>Planejamento Energético</div>"
            "<div class='desc'>Sistema de planejamento e otimização do consumo energético residencial</div></div>"
            f"<div class='resumo'>{escape(nome_cenario)}<i>•</i>{n_equip} equipamento{'s' if n_equip != 1 else ''}"
            f"<i>•</i>limite {lim}</div></div>")


def titulo_pagina(titulo: str, descricao: str) -> str:
    return f"<h1 class='pag-titulo'>{escape(titulo)}</h1><p class='pag-desc'>{escape(descricao)}</p>"


def titulo_painel(titulo: str, sub: str | None = None) -> str:
    return f"<p class='p-titulo'>{escape(titulo)}</p>" + (f"<p class='p-sub'>{escape(sub)}</p>" if sub else "")


def kpi(rotulo: str, valor: str, detalhe: str = "", tom: str = "") -> str:
    """tom: '' (azul), 'sem' (aguardando), 'ok' (verde)."""
    return (f"<div class='kpi'><div class='d'>{escape(rotulo)}</div><div class='v {tom}'>{valor}</div>"
            f"<div class='d {'ok' if tom == 'ok' else ''}'>{detalhe}</div></div>")


def faixa_de_postos(faixas: list[dict]) -> list[tuple[str, int, int]]:
    """Segmentos (posto, ini, fim) cobrindo as 24 h: faixas dos dados + fora de ponta no restante."""
    segs, cursor = [], 0
    for f in sorted(faixas, key=lambda f: f["ini_min"]):
        if f["ini_min"] > cursor:
            segs.append(("fora_ponta", cursor, f["ini_min"]))
        segs.append((f["posto"], f["ini_min"], f["fim_min"]))
        cursor = f["fim_min"]
    if cursor < 1440:
        segs.append(("fora_ponta", cursor, 1440))
    return segs


def barra_24h(faixas: list[dict], janela: tuple[int, int] | None = None, escala: bool = True) -> str:
    """Barra de 24 h com os postos tarifarios ao fundo e, opcionalmente, a janela permitida em destaque."""
    partes = "".join(f"<span class='f' style='left:{a / 14.4:.2f}%;width:{(b - a) / 14.4:.2f}%;background:{POSTO_TOM[p]}'></span>"
                     for p, a, b in faixa_de_postos(faixas))
    if janela:
        partes += f"<span class='j' style='left:{janela[0] / 14.4:.2f}%;width:{(janela[1] - janela[0]) / 14.4:.2f}%'></span>"
    esc = "".join(f"<span>{h}h</span>" for h in (0, 6, 12, 18, 24)) if escala else ""
    return f"<div class='b24'>{partes}</div>" + (f"<div class='b24-esc'>{esc}</div>" if escala else "")


def legenda_postos(faixas: list[dict]) -> str:
    itens = []
    for posto in ("fora_ponta", "intermediario", "ponta"):
        trechos = [f"{hhmm(a)}–{hhmm(b)}" for p, a, b in faixa_de_postos(faixas) if p == posto]
        itens.append(f"<span><span class='q' style='background:{POSTO_TOM[posto]};outline:1px solid {POSTO_MARCA[posto]}55'></span>"
                     f"{POSTO_NOME[posto]} {' e '.join(trechos)}</span>")
    return "<div class='legenda'>" + "".join(itens) + "</div>"


def alerta(tipo: str, texto: str) -> str:
    return f"<div class='alerta {tipo}'>{texto}</div>"
