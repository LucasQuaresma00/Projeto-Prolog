"""Interface Streamlit: painel de gestao de energia residencial (motor em Prolog).

    python -m streamlit run python/interface/app.py

Variavel de ambiente ENERGIA_DADOS define a pasta dos arquivos JSON (padrao: dados).
Organizacao: menu lateral (7 paginas) + cabecalho de contexto (residencia, mes, bandeira).
O Python so prepara dados e exibe; toda decisao vem do motor Prolog.
"""
from __future__ import annotations

import os
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import altair as alt
import pandas as pd
import streamlit as st

from python.data.bandeiras import ADICIONAL_KWH
from python.database import seed, store
from python.services import cenario, explicar, mensal, prolog_service

DADOS_DIR = os.environ.get("ENERGIA_DADOS", "dados")
ERROS = (prolog_service.ErroMotor, cenario.DadosAusentes, store.ErroDados, ValueError)

CATEGORIAS = {"flexivel": "Programável", "fixo": "Carga fixa"}      # "limitado" (legado) é tratado como programável
POSTO_NOME = {"ponta": "Ponta", "intermediario": "Intermediário", "fora_ponta": "Fora ponta"}
BANDEIRA_NOME = {"verde": "Verde", "amarela": "Amarela", "vermelha_p1": "Vermelha P1", "vermelha_p2": "Vermelha P2"}
AZUL, VERDE, AMBAR, VERMELHO = "#3B82F6", "#22C55E", "#F59E0B", "#EF4444"
COR_POSTO = {"Ponta": VERMELHO, "Intermediário": AMBAR, "Fora ponta": VERDE}
BANDEIRA_ICONE = {"verde": "🟢", "amarela": "🟡", "vermelha_p1": "🔴", "vermelha_p2": "🟣"}
BANDEIRA_COR = {"verde": VERDE, "amarela": AMBAR, "vermelha_p1": VERMELHO, "vermelha_p2": "#A855F7"}


def icone_de(*textos: str) -> str:
    """Icone Material conforme o tipo/nome do aparelho."""
    t = " ".join(x.lower() for x in textos if x)
    for chaves, icone in (("geladeira frigobar refriger", "kitchen"), ("ar_cond ar-cond split", "ac_unit"),
                          ("lav", "local_laundry_service"), ("chuveiro", "shower"), ("ventilador", "mode_fan"),
                          ("tv telev", "tv"), ("lamp", "lightbulb")):
        if any(c in t for c in chaves.split()):
            return icone
    return "power"


# ----------------------------------------------------------------- utilitarios
def hhmm_para_min(txt: str) -> int:
    h, m = txt.strip().split(":")
    return int(h) * 60 + int(m)


def min_para_hhmm(m: int | None) -> str:
    return "—" if m is None else f"{m // 60:02d}:{m % 60:02d}"


def rs(v) -> str:
    return "n/d" if v is None else f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def num(v: float, casas: int = 2) -> str:
    """Numero no formato brasileiro (virgula decimal)."""
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def kwh(v) -> str:
    return f"{v:,.1f} kWh".replace(",", "X").replace(".", ",").replace("X", ".")


def conexao():
    """Armazenamento JSON sem estado em memoria (cada operacao le do disco)."""
    conn = store.conectar(DADOS_DIR)
    store.inicializar(conn)
    if not store.listar_residencias(conn):
        seed.carregar_dados_base(conn)
        seed.criar_residencia_demo(conn)
    return conn


def cartao(rotulo: str, valor: str, detalhe: str | None = None, cor: str | None = None) -> None:
    """Indicador em cartao (borda simples, sem efeitos)."""
    with st.container(border=True):
        st.caption(rotulo)
        st.markdown(f"<div style='font-size:1.7rem;font-weight:600;color:{cor or 'inherit'}'>{valor}</div>",
                    unsafe_allow_html=True)
        if detalhe:
            st.caption(detalhe)


def titulo(texto: str, subtitulo: str, icone: str) -> None:
    st.markdown(f"## :material/{icone}: {texto}")
    st.caption(subtitulo)


def avisos_e_fontes(avisos: list[str], fontes: list[str] | None = None) -> None:
    if not avisos and not fontes:
        return
    with st.expander(f"Avisos e fontes dos dados ({len(avisos)} aviso(s))"):
        for a in avisos:
            st.warning(a, icon=":material/warning:")
        for f in fontes or []:
            st.markdown(f"- {f}")


def postos_do_intervalo(req: dict, ini_slot: int, dur_slots: int) -> str:
    """Rotulo de exibicao: postos tarifarios cobertos pelo uso (dados vindos do cenario)."""
    if req["modalidade"] == "convencional":
        return "Preço único"
    faixas = req["tarifa"].get("faixas", []) if req["dia"] == "util" else []
    achados: list[str] = []
    for s in range(ini_slot, ini_slot + dur_slots):
        posto = "fora_ponta"
        for f in faixas:
            if f["ini_min"] // 30 <= s < f["fim_min"] // 30:
                posto = f["posto"]
        if POSTO_NOME[posto] not in achados:
            achados.append(POSTO_NOME[posto])
    return " → ".join(achados)


# ------------------------------------------------------------------- cabecalho
def _meses_disponiveis() -> list[str]:
    """Meses AAAA-MM oferecidos no seletor: 6 antes e 12 depois do mes atual."""
    hoje = date.today()
    base = hoje.year * 12 + hoje.month - 1
    return [f"{(base + k) // 12}-{(base + k) % 12 + 1:02d}" for k in range(-6, 13)]


MESES_PT = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
            "outubro", "novembro", "dezembro"]


def _mes_legivel(aaaa_mm: str) -> str:
    a, m = aaaa_mm.split("-")
    return f"{MESES_PT[int(m) - 1].capitalize()} de {a}"


def cabecalho(conn) -> dict:
    """Seletores de contexto (residencia, mes, bandeira) na barra lateral; devolve o contexto."""
    residencias = store.listar_residencias(conn)
    with st.sidebar:
        st.markdown("**Contexto**")
        rid = st.selectbox("Residência", [r["id"] for r in residencias], key="rid",
                           format_func=lambda i: next(r["nome"] for r in residencias if r["id"] == i))
        meses = _meses_disponiveis()
        mes = st.selectbox("Mês", meses, index=meses.index(date.today().strftime("%Y-%m")), key="mes",
                           format_func=_mes_legivel)
        bandeira = st.selectbox("Bandeira do mês", list(ADICIONAL_KWH), key="bandeira",
                                format_func=lambda b: f"{BANDEIRA_ICONE[b]} {BANDEIRA_NOME[b]} (+R$ {num(ADICIONAL_KWH[b], 5)}/kWh)")
    res = store.obter_residencia(conn, rid)
    return {"rid": rid, "res": res, "mes": mes, "bandeira": bandeira,
            "motor": "clpfd"}


def faixa_contexto(ctx: dict) -> None:
    """Uma linha de resumo do contexto no topo de cada pagina."""
    res = ctx["res"]
    lim = f"{res['limite_potencia_w']} W" if res["limite_potencia_w"] else "sem limite"
    st.caption(f":material/home: **{res['nome']}** · {res['distribuidora']} · Tarifa {res['modalidade']} · "
               f":material/calendar_month: {_mes_legivel(ctx['mes'])} · "
               f"{BANDEIRA_ICONE[ctx['bandeira']]} Bandeira {BANDEIRA_NOME[ctx['bandeira']].lower()} · "
               f":material/bolt: limite {lim}")


def donut_postos(kwh_posto: dict) -> None:
    """Barra unica 100% com a divisao do consumo por posto + indicadores (kWh e %).
    (Substitui a rosca: fatias pequenas de ponta/intermediario ficam legiveis.)"""
    total = sum(kwh_posto.values()) or 1.0
    df = pd.DataFrame({"Posto": [POSTO_NOME[p] for p in mensal.POSTOS],
                       "kWh": [kwh_posto[p] for p in mensal.POSTOS]})
    df["Parcela"] = df["kWh"] / total
    barra = alt.Chart(df).mark_bar(height=26, cornerRadius=4).encode(
        x=alt.X("Parcela:Q", stack="normalize", axis=None),
        color=alt.Color("Posto:N", legend=None, scale=alt.Scale(domain=list(COR_POSTO), range=list(COR_POSTO.values()))),
        order=alt.Order("Posto:N", sort="descending"),
        tooltip=["Posto", alt.Tooltip("kWh:Q", format=".1f"), alt.Tooltip("Parcela:Q", format=".1%")]
    ).properties(height=40)
    st.altair_chart(barra, width="stretch")
    cols = st.columns(3)
    for col, (_, l) in zip(cols, df.iterrows()):
        col.markdown(f"<span style='color:{COR_POSTO[l['Posto']]}'>●</span> **{l['Posto']}**", unsafe_allow_html=True)
        col.markdown(f"<div style='font-size:1.25rem;font-weight:600'>{num(l['Parcela'] * 100, 1)}%</div>",
                     unsafe_allow_html=True)
        col.caption(f"{num(l['kWh'], 1)} kWh")


# ---------------------------------------------------------------- visao geral
def pagina_visao_geral(conn, ctx):
    titulo("Visão geral", "Estimativa do mês com cada dia programado nos melhores horários.", "home")
    try:
        r = mensal.estimar_mes(conn, ctx["rid"], ctx["mes"], ctx["bandeira"], ctx["motor"])
    except ERROS as e:
        st.error(str(e))
        return
    for p in r["problemas"]:
        st.error(f"Sem solução em dia {p['dia']}: {p['mensagem']} " + " ".join(p["causas"]))
        return
    c1, c2, c3 = st.columns(3)
    with c1:
        cartao("Consumo previsto no mês", kwh(r["kwh_total"]))
    with c2:
        cartao("Custo estimado", rs(r["custo_rs"]),
               f"{BANDEIRA_ICONE[ctx['bandeira']]} Bandeira {BANDEIRA_NOME[ctx['bandeira']].lower()}")
    with c3:
        if r["economia_rs"] is not None:
            cartao("Economia possível no mês", rs(r["economia_rs"]), "seguindo o plano, vs. horário habitual", VERDE)
        else:
            cartao("Economia possível no mês", "n/d", "informe o horário habitual dos aparelhos")
    esq, dir_ = st.columns(2)
    with esq:
        with st.container(border=True):
            st.markdown("**Consumo por posto tarifário**")
            if ctx["res"]["modalidade"] == "branca":
                donut_postos(r["kwh_por_posto"])
            else:
                st.caption("Na tarifa convencional o preço não varia por horário; não há consumo por posto.")
                st.metric("Consumo total", kwh(r["kwh_total"]))
    with dir_:
        with st.container(border=True):
            st.markdown("**Custo do mês por bandeira**")
            df = pd.DataFrame({"Bandeira": [BANDEIRA_NOME[b] for b in r["custo_por_bandeira_rs"]],
                               "Custo estimado": [rs(v) for v in r["custo_por_bandeira_rs"].values()]})
            df["Bandeira"] = [f"{BANDEIRA_ICONE[b]} {BANDEIRA_NOME[b]}" for b in r["custo_por_bandeira_rs"]]
            st.dataframe(df, hide_index=True, width="stretch")
            st.caption(f"{r['dias']['util']} dias úteis + {r['dias']['fim_semana']} fins de semana · "
                       "energia (TE + TUSD + bandeira), sem tributos; não substitui a fatura.")
    avisos_e_fontes(r["avisos"])


# ---------------------------------------------------------------- equipamentos
@st.dialog("Adicionar equipamento", width="large")
def dialogo_novo_uso(conn, rid: int):
    cat = store.buscar_catalogo(conn)
    escolha = st.selectbox("Partir de um item do catálogo (opcional)", ["Manual"] + [c["modelo"] for c in cat])
    item = next((c for c in cat if c["modelo"] == escolha), None)
    padrao = cenario.uso_a_partir_do_catalogo(item) if item else {}
    if item:
        with st.container(border=True):
            st.markdown(f"**:material/{icone_de(item['tipo'], item['modelo'])}: {item['fabricante']} {item['modelo']}**")
    c1, c2 = st.columns(2)
    rotulo = c1.text_input("Rótulo (sem espaços)", (item or {}).get("tipo", ""))
    nome = c2.text_input("Nome", padrao.get("nome", ""))
    c3, c4 = st.columns(2)
    categoria = c3.segmented_control("Categoria", list(CATEGORIAS), format_func=CATEGORIAS.get,
                                     default=padrao.get("categoria", "flexivel")) or "flexivel"
    pot = float(c4.number_input("Potência (W)", min_value=1, value=int(padrao.get("potencia_w", 1000) or 1000), step=10, format="%d"))
    dur = ini = fim = hab = qtd = None
    if categoria != "fixo":
        c5, c6, c7 = st.columns(3)
        dur = c5.number_input("Duração (min)", min_value=1, value=int(padrao.get("duracao_min") or 60))
        ini = c6.text_input("Janela: início", "08:00")
        fim = c7.text_input("Janela: fim", "22:00")
        c8, c9 = st.columns(2)
        qtd = c8.number_input("Quantidade", min_value=1, value=1)
        hab = c9.text_input("Início habitual (opcional)", "", help="Usado para calcular a economia")
        try:
            a_, b_ = hhmm_para_min(ini), hhmm_para_min(fim)
            st.markdown(faixa_24h(a_, b_), unsafe_allow_html=True)
        except ValueError:
            st.caption("Informe a janela no formato HH:MM.")
    else:
        st.caption("Carga fixa fica ligada o dia todo; não precisa de duração nem de janela.")
    if st.button("Adicionar", type="primary"):
        try:
            store.adicionar_uso(conn, rid, rotulo.strip(), nome.strip() or rotulo.strip(), pot, categoria,
                                duracao_min=int(dur) if dur else None,
                                janela_ini_min=hhmm_para_min(ini) if ini else None,
                                janela_fim_min=hhmm_para_min(fim) if fim else None,
                                quantidade=int(qtd or 1),
                                habitual_inicio_min=hhmm_para_min(hab) if hab and hab.strip() else None,
                                catalogo_id=item["id"] if item else None)
            st.rerun()
        except (store.ErroDados, ValueError) as e:
            st.error(f"Não foi possível adicionar: {e}")


def faixa_24h(ini_min: int, fim_min: int) -> str:
    """Barra HTML de 24 h com a janela permitida destacada."""
    esq, larg = ini_min / 1440 * 100, max(fim_min - ini_min, 0) / 1440 * 100
    marcas = "".join(f"<span>{h}h</span>" for h in (0, 6, 12, 18, 24))
    return (f"<div style='position:relative;height:10px;background:#374151;border-radius:5px;margin-top:6px'>"
            f"<div style='position:absolute;left:{esq:.1f}%;width:{larg:.1f}%;height:10px;background:{AZUL};"
            f"border-radius:5px'></div></div><div style='display:flex;justify-content:space-between;"
            f"font-size:.7rem;color:#9CA3AF'>{marcas}</div>")


def cartao_equipamento(conn, u: dict, item: dict | None) -> None:
    ic = icone_de(item["tipo"] if item else "", u["rotulo"], u["nome"])
    with st.container(border=True):
        st.markdown(f"**:material/{ic}: {u['nome']}**" + (f" ×{u['quantidade']}" if u["quantidade"] > 1 else ""))
        st.markdown(f":blue-badge[{CATEGORIAS.get(u['categoria'], 'Programável')}]")
        if u["categoria"] == "fixo":
            kwh_dia = u["potencia_w"] * 24 / 1000
            st.caption(f"{num(u['potencia_w'], 0)} W médios · ligada o dia todo · {num(kwh_dia, 2)} kWh/dia")
            st.markdown(faixa_24h(0, 1440), unsafe_allow_html=True)
        else:
            st.caption(f"{num(u['potencia_w'], 0)} W · {u['duracao_min']} min por uso · "
                       f"{u['dias'].replace('util', 'dias úteis').replace('fim_semana', 'fim de semana').replace(',', ' e ')}")
            st.markdown(faixa_24h(u["janela_ini_min"], u["janela_fim_min"]), unsafe_allow_html=True)
            st.caption(f"Janela permitida: {min_para_hhmm(u['janela_ini_min'])}–{min_para_hhmm(u['janela_fim_min'])}")
        if st.button("Remover", key=f"rm{u['id']}", icon=":material/delete:", type="tertiary"):
            store.remover_uso(conn, u["id"])
            st.rerun()


def pagina_equipamentos(conn, ctx):
    c1, c2 = st.columns([4, 1], vertical_alignment="center")
    with c1:
        titulo("Equipamentos", "Aparelhos da residência e a janela de horário em que cada um pode ser usado.", "power")
    if c2.button("Adicionar", icon=":material/add:", type="primary", width="stretch"):
        dialogo_novo_uso(conn, ctx["rid"])
    usos = store.listar_usos(conn, ctx["rid"])
    catalogo = {c["id"]: c for c in store.buscar_catalogo(conn)}
    f1, f2 = st.columns([1, 2])
    filtro = f1.segmented_control("Tipo", ["Todos", "Programáveis", "Carga fixa"], default="Todos",
                                  label_visibility="collapsed")
    busca = f2.text_input("Buscar", placeholder="Buscar equipamento…", label_visibility="collapsed")
    linhas = [u for u in usos
              if (filtro in (None, "Todos") or (filtro == "Carga fixa") == (u["categoria"] == "fixo"))
              and busca.lower() in u["nome"].lower()]
    if not linhas:
        st.info("Nenhum equipamento encontrado. Use **Adicionar** para cadastrar.")
        return
    potencia_total = sum(u["potencia_w"] * u["quantidade"] for u in linhas)
    st.caption(f"{len(linhas)} equipamento(s) · potência instalada somada: {num(potencia_total, 0)} W "
               "(nem todos ligam ao mesmo tempo; o limite da casa é aplicado no planejamento).")
    for i in range(0, len(linhas), 3):
        cols = st.columns(3)
        for col, u in zip(cols, linhas[i:i + 3]):
            with col:
                cartao_equipamento(conn, u, catalogo.get(u.get("catalogo_id")))


# -------------------------------------------------------------------- planejar
def grafico_linha_do_tempo(resp: dict, req: dict):
    """Linha do tempo de 24 h: 1a linha = tarifa ao longo do dia; abaixo, o uso de cada aparelho."""
    faixa_nome = "Tarifa ao longo do dia"
    ordem = [faixa_nome] + [p["nome"] for p in resp["programacao"]]
    faixas = req["tarifa"].get("faixas", []) if req["modalidade"] == "branca" and req["dia"] == "util" else []
    # segmentos do dia: ponta/intermediario (dados) e o restante fora ponta (calculado so p/ exibir)
    segs, cursor = [], 0
    for f in sorted(faixas, key=lambda f: f["ini_min"]):
        if f["ini_min"] > cursor:
            segs.append(("Fora ponta", cursor, f["ini_min"]))
        segs.append((POSTO_NOME[f["posto"]], f["ini_min"], f["fim_min"]))
        cursor = f["fim_min"]
    if cursor < 1440:
        segs.append(("Fora ponta", cursor, 1440))
    nome_leg = "Preço único" if req["modalidade"] == "convencional" else None
    if nome_leg:
        segs = [("Fora ponta", 0, 1440)]
    tarifa = pd.DataFrame([{"Linha": faixa_nome, "Posto": n, "ini": a / 60, "fim": b / 60} for n, a, b in segs])
    x = alt.X("ini:Q", title="Hora do dia", scale=alt.Scale(domain=[0, 24]), axis=alt.Axis(values=list(range(0, 25, 3))))
    y = alt.Y("Linha:N", title=None, sort=ordem, axis=alt.Axis(labelLimit=200, labelOverlap=False))
    fundo = alt.Chart(tarifa).mark_bar(size=20, cornerRadius=2).encode(
        x=x, x2="fim:Q", y=y,
        color=alt.Color("Posto:N", scale=alt.Scale(domain=list(COR_POSTO), range=list(COR_POSTO.values())),
                        legend=alt.Legend(title=None, orient="top")),
        tooltip=["Posto", alt.Tooltip("ini:Q", title="de (h)"), alt.Tooltip("fim:Q", title="até (h)")])
    usos = pd.DataFrame([{"Linha": p["nome"], "ini": p["inicio_slot"] / 2,
                          "fim": (p["inicio_slot"] + p["duracao_slots"]) / 2,
                          "Horário": f"{p['inicio']}–{p['fim']}"} for p in resp["programacao"]])
    barras = alt.Chart(usos).mark_bar(size=22, cornerRadius=3, color=AZUL).encode(
        x=x, x2="fim:Q", y=y, tooltip=["Linha", "Horário"])
    return fundo + barras


def pagina_planejar(conn, ctx):
    titulo("Planejar consumo", "Melhor horário de cada aparelho em um dia, com o menor custo.", "calendar_month")
    c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
    dia = c1.segmented_control("Tipo de dia", ["util", "fim_semana"], default="util",
                               format_func=lambda d: "Dia útil" if d == "util" else "Fim de semana / feriado") or "util"
    if c2.button("Planejar", icon=":material/play_arrow:", type="primary", width="stretch"):
        try:
            req, meta = cenario.montar_requisicao(conn, ctx["rid"], dia, ctx["mes"], ctx["motor"], None,
                                                  ctx["bandeira"])
            with st.spinner("Calculando o melhor plano…"):
                resp = prolog_service.executar(req, timeout=60)
            st.session_state["plano"] = (resp, meta, req)
        except ERROS as e:
            st.session_state.pop("plano", None)
            st.error(str(e))
            return
    if "plano" not in st.session_state:
        st.info("Escolha o tipo de dia e clique em **Planejar**.")
        return
    resp, meta, req = st.session_state["plano"]
    try:
        atual, _ = cenario.montar_requisicao(conn, ctx["rid"], dia, ctx["mes"], ctx["motor"], None, ctx["bandeira"])
        if atual != req:
            st.warning("Este resultado é de outro contexto (dia, mês, bandeira, limite ou aparelhos mudaram). "
                       "Clique em **Planejar** para atualizar.", icon=":material/update:")
    except ERROS:
        pass
    if resp["status"] == "infactivel":
        st.error(resp["mensagem"], icon=":material/error:")
        for t in resp["causas_diretas"]:
            st.markdown(f"- {t}")
        if resp["conflito_minimal"]:
            st.markdown("**Conjunto minimal em conflito** (minimal por inclusão): " + "; ".join(resp["conflito_minimal"]))
        for t in resp["relaxamentos_que_resolvem"]:
            st.info(t, icon=":material/lightbulb:")
        avisos_e_fontes(meta["avisos"], meta["fontes"])
        return
    eco = resp["economia"]
    k1, k2, k3 = st.columns(3)
    with k1:
        cartao("Custo do dia (otimizado)", rs(resp["custo_total_rs"]), "inclui cargas fixas")
    with k2:
        if eco and eco["rs"] is not None and eco["rs"] > 0:
            cartao("Economia vs. uso habitual", rs(eco["rs"]),
                   f"{num(eco['percentual_sobre_custo_programavel'], 1)}% do custo programável", VERDE)
        else:
            cartao("Economia vs. uso habitual", rs(eco["rs"]) if eco and eco["rs"] is not None else "n/d",
                   (eco or {}).get("mensagem", ""))
    with k3:
        cp = resp["consumo_por_posto_kwh"]
        cartao("Consumo do dia", kwh(sum(cp.values())),
               f"ponta {num(cp['ponta'])} · interm. {num(cp['intermediario'])} · fora {num(cp['fora_ponta'])} kWh")
    with st.container(border=True):
        st.markdown("**Resumo**")
        for linha in explicar.resumo_em_texto(resp, req):
            st.markdown(f"- {linha}")
    with st.container(border=True):
        st.markdown("**Programação de 24 horas**")
        if resp["programacao"]:
            st.altair_chart(grafico_linha_do_tempo(resp, req), width="stretch",
                            height=50 * (len(resp["programacao"]) + 1) + 70)
        tabela = pd.DataFrame([{
            "Equipamento": p["nome"], "Início": p["inicio"], "Fim": p["fim"],
            "Duração": f"{p['duracao_slots'] * 30} min",
            "Posto tarifário": postos_do_intervalo(req, p["inicio_slot"], p["duracao_slots"]),
            "Energia": f"{num(p['energia_kwh'])} kWh", "Custo": rs(p["custo_rs"])} for p in resp["programacao"]])
        st.dataframe(tabela, hide_index=True, width="stretch")
    hab_ = resp.get("habitual")
    if hab_ and hab_.get("programacao"):
        with st.container(border=True):
            st.markdown("**Custo por aparelho: horário habitual × plano otimizado**")
            custo_hab = {p["id"]: p["custo_rs"] for p in hab_["programacao"]}
            df_c = pd.DataFrame([{"Equipamento": p["nome"], "Plano": nome_, "R$": v}
                                 for p in resp["programacao"]
                                 for nome_, v in (("Habitual", custo_hab.get(p["id"], 0.0)), ("Otimizado", p["custo_rs"]))])
            st.altair_chart(alt.Chart(df_c).mark_bar(cornerRadius=3).encode(
                y=alt.Y("Equipamento:N", title=None, axis=alt.Axis(labelLimit=200)),
                yOffset="Plano:N", x=alt.X("R$:Q", title="R$ no dia"),
                color=alt.Color("Plano:N", scale=alt.Scale(domain=["Habitual", "Otimizado"], range=["#9CA3AF", AZUL]),
                                legend=alt.Legend(title=None, orient="top")),
                tooltip=["Equipamento", "Plano", alt.Tooltip("R$:Q", format=".2f")]
            ).properties(height=40 * len(resp["programacao"]) + 60), width="stretch")
    with st.expander("Como o custo foi calculado"):
        st.markdown("Energia em kWh = potência (W) × tempo (h) ÷ 1000. Custo em R$ = kWh × (tarifa do posto + bandeira), "
                    "somado a cada intervalo de 30 min.")
        for p in resp["programacao"]:
            linhas = explicar.decompor_custo(req, p["inicio_slot"], p["duracao_slots"], p["potencia_w"])
            partes = " + ".join(f"{num(l['kwh'], 3)} kWh × R$ {num(l['preco_kwh'], 5)} ({explicar.POSTO_NOME[l['posto']]})"
                                for l in linhas)
            st.markdown(f"- **{p['nome']}**: {num(p['potencia_w'], 0)} W durante {p['duracao_slots'] * 30} min = {partes} "
                        f"= **{rs(sum(l['rs'] for l in linhas))}**")
        st.caption(f"Bandeira incluída no preço: + R$ {num(req.get('bandeira_adicional', 0), 5)}/kWh. "
                   "Sem tributos; é uma estimativa, não a fatura.")
    hab = resp.get("habitual")
    if hab and not hab["valida"]:
        st.warning("O horário habitual informado viola restrições: " + " ".join(hab["violacoes"]), icon=":material/warning:")
    if resp["alternativas_descartadas"]:
        with st.expander("Por que horários mais baratos foram descartados"):
            for d in resp["alternativas_descartadas"]:
                st.write(f"**{d['equipamento']}** às {d['inicio']} ({rs(d['custo_rs'])}): " + " ".join(d["motivos"]))
    avisos_e_fontes(meta["avisos"], meta["fontes"])
    st.caption(resp["observacao"])


# --------------------------------------------------------------- consumo mensal
def pagina_consumo_mensal(conn, ctx):
    titulo("Consumo mensal e novo aparelho", "Quanto um aparelho novo acrescenta ao consumo e à conta do mês.",
           "bar_chart")
    with st.container(border=True):
        st.markdown("**Simular novo aparelho**")
        c1, c2, c3, c4 = st.columns(4)
        nome = c1.text_input("Nome", "Novo aparelho")
        pot = float(c2.number_input("Potência (W)", min_value=1, value=1000, step=50, format="%d"))
        dur = c3.number_input("Duração por uso (min)", min_value=1, value=60, step=15, format="%d")
        qtd = c4.number_input("Quantidade", min_value=1, value=1, step=1, format="%d")
        c5, c6, c7 = st.columns(3)
        ini = c5.text_input("Janela: início", "00:00")
        fim = c6.text_input("Janela: fim", "24:00")
        dias = c7.multiselect("Dias de uso", ["util", "fim_semana"], default=["util", "fim_semana"],
                              format_func=lambda d: "Dias úteis" if d == "util" else "Fins de semana")
        calcular = st.button("Calcular impacto", icon=":material/calculate:", type="primary")
    if not calcular:
        return
    try:
        if not dias:
            raise ValueError("escolha ao menos um tipo de dia")
        rotulo = re.sub(r"\W+", "_", nome.strip().lower()) or "novo"
        extra = mensal.aparelho_extra(rotulo, nome.strip() or rotulo, pot, int(dur), int(qtd),
                                      hhmm_para_min(ini), hhmm_para_min(fim), tuple(dias))
        r = mensal.impacto_novo_aparelho(conn, ctx["rid"], ctx["mes"], extra, ctx["bandeira"], ctx["motor"])
    except ERROS as e:
        st.error(str(e))
        return
    if r["delta"] is None:
        for p in r["antes"]["problemas"] + r["depois"]["problemas"]:
            st.error(f"Sem solução ({p['dia']}): {p['mensagem']} " + " ".join(p["causas"]), icon=":material/error:")
        return
    b = ctx["bandeira"]
    a, d, delta = r["antes"], r["depois"], r["delta"]
    k1, k2, k3 = st.columns(3)
    with k1:
        cartao("Cenário atual", rs(a["custo_por_bandeira_rs"][b]), "estimativa mensal")
    with k2:
        cartao("Com o novo aparelho", rs(d["custo_por_bandeira_rs"][b]), "estimativa mensal")
    with k3:
        cartao("Acréscimo estimado", f"+ {rs(delta['custo_por_bandeira_rs'][b])}",
               f"{kwh(delta['kwh_total'])} a mais no mês", AMBAR)
    e, f = st.columns(2)
    with e:
        with st.container(border=True):
            st.markdown("**Onde o novo aparelho consome (por posto)**")
            linhas = [{"Posto": POSTO_NOME[p], "Acréscimo no mês": f"+ {kwh(delta['kwh_por_posto'][p])}"}
                      for p in mensal.POSTOS if delta["kwh_por_posto"][p] > 0.05]
            if linhas:
                st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")
            else:
                st.caption("Sem acréscimo relevante de consumo.")
    with f:
        with st.container(border=True):
            st.markdown("**Acréscimo por bandeira**")
            linhas = [{"Bandeira": f"{BANDEIRA_ICONE[x]} {BANDEIRA_NOME[x]}",
                       "Acréscimo no mês": f"+ {rs(delta['custo_por_bandeira_rs'][x])}"} for x in ADICIONAL_KWH]
            st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")
    st.caption(f"{a['dias']['util']} dias úteis + {a['dias']['fim_semana']} fins de semana (feriados não considerados). "
               "Cada dia é programado nos melhores horários. Sem tributos.")
    avisos_e_fontes(a["avisos"])


# ---------------------------------------------------------------- comparar tarifas
def pagina_comparar(conn, ctx):
    titulo("Comparar tarifas", "Qual modalidade é mais vantajosa para esta residência.", "balance")
    custos, avisos = {}, []
    try:
        from concurrent.futures import ThreadPoolExecutor
        mods = ("convencional", "branca")
        with ThreadPoolExecutor(max_workers=2) as ex:     # as duas modalidades sao independentes
            resultados = list(ex.map(lambda m: mensal.estimar_mes(conn, ctx["rid"], ctx["mes"], ctx["bandeira"],
                                                                  ctx["motor"], modalidade=m), mods))
        for mod, r in zip(mods, resultados):
            if r["problemas"]:
                st.error(f"Sem solução na modalidade {mod}: {r['problemas'][0]['mensagem']}")
                return
            custos[mod] = r["custo_rs"]
            avisos += [x for x in r["avisos"] if x not in avisos]
    except ERROS as e:
        st.error(str(e))
        return
    melhor = min(custos, key=custos.get)
    pior = max(custos, key=custos.get)
    dif = custos[pior] - custos[melhor]
    nomes = {"convencional": "Tarifa Convencional", "branca": "Tarifa Branca"}
    c1, c2 = st.columns(2)
    for col, mod in ((c1, "convencional"), (c2, "branca")):
        with col:
            with st.container(border=True):
                st.caption(nomes[mod] + ("  ·  :green[mais vantajosa]" if mod == melhor and dif > 0.005 else ""))
                st.markdown(f"<div style='font-size:1.9rem;font-weight:600;color:"
                            f"{VERDE if mod == melhor and dif > 0.005 else 'inherit'}'>{rs(custos[mod])}</div>",
                            unsafe_allow_html=True)
                st.caption("estimativa mensal" + (" · preço único por kWh" if mod == "convencional"
                                                  else " · preço por posto tarifário"))
    if dif > 0.005:
        pct = 100 * dif / custos[pior]
        st.success(f"A {nomes[melhor]} custaria cerca de {rs(dif)} a menos por mês ({pct:.1f}%) "
                   f"com a bandeira {BANDEIRA_NOME[ctx['bandeira']].lower()}.", icon=":material/check_circle:")
    else:
        st.info("As duas modalidades têm custo praticamente igual para esta residência.")
    df = pd.DataFrame({"Modalidade": [nomes[m] for m in custos], "Custo mensal (R$)": list(custos.values())})
    with st.container(border=True):
        st.altair_chart(alt.Chart(df).mark_bar(cornerRadius=3, size=60).encode(
            x=alt.X("Modalidade:N", title=None, sort=["Tarifa Convencional", "Tarifa Branca"], axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Custo mensal (R$):Q", title="R$ no mês"),
            color=alt.Color("Modalidade:N", legend=None, scale=alt.Scale(
                domain=list(nomes.values()), range=["#9CA3AF", AZUL]))).properties(height=240), width="stretch")
    with st.expander("Tarifas usadas e vigência"):
        data_ref = cenario.data_de_referencia(ctx["mes"])
        linhas = []
        for mod, postos in (("convencional", ["unico"]), ("branca", ["fora_ponta", "intermediario", "ponta"])):
            for p in postos:
                t = store.tarifa_vigente(conn, ctx["res"]["distribuidora"], "B1", mod, p, data_ref)
                if t:
                    linhas.append({"Modalidade": mod.capitalize(), "Posto": POSTO_NOME.get(p, "Único"),
                                   "R$/kWh": num(t["preco_kwh"], 5), "Vigência": f"{t['vigencia_ini']} a {t['vigencia_fim']}",
                                   "Fonte": t["fonte"]})
        st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")
    st.caption("Consumo e custo estimados para o mês, com cada dia programado nos melhores horários; sem tributos.")
    avisos_e_fontes(avisos)


# --------------------------------------------------------------------- catalogo
def pagina_catalogo(conn, ctx):
    titulo("Catálogo", "Valores de referência para preencher os equipamentos.", "menu_book")
    f1, f2 = st.columns([2, 1])
    busca = f1.text_input("Buscar", placeholder="Buscar equipamento…", label_visibility="collapsed")
    itens = [{**i, "categoria": "fixo" if i["categoria"] == "fixo" else "flexivel"}      # legado: limitado = programavel
             for i in store.buscar_catalogo(conn, busca or None)]
    cats = sorted({i["categoria"] for i in itens})
    cat = f2.segmented_control("Categoria", ["Todas"] + cats, default="Todas", label_visibility="collapsed",
                               format_func=lambda c: CATEGORIAS.get(c, c))
    if cat not in (None, "Todas"):
        itens = [i for i in itens if i["categoria"] == cat]
    if not itens:
        st.info("Nenhum item encontrado.")
        return
    for i in range(0, len(itens), 3):
        for col, it in zip(st.columns(3), itens[i:i + 3]):
            with col, st.container(border=True):
                st.markdown(f"**:material/{icone_de(it['tipo'], it['modelo'])}: {it['fabricante']} {it['modelo']}**")
                st.markdown(f":blue-badge[{CATEGORIAS.get(it['categoria'], it['categoria'])}]")
                ref = (f"{num(it['potencia_w'], 0)} W" if it["potencia_w"] else f"{num(it['consumo_kwh_mes'], 1)} kWh/mês")
                st.markdown(f"<div style='font-size:1.4rem;font-weight:600'>{ref}</div>", unsafe_allow_html=True)
                if it["duracao_tipica_min"]:
                    st.caption(f"Uso típico: {it['duracao_tipica_min']} min por vez")
                with st.expander("Fonte"):
                    st.caption(it["fonte"])
    st.caption(f"{len(itens)} item(ns). Itens de exemplo, não a base completa do PBE/INMETRO; confira a etiqueta do aparelho.")


# ------------------------------------------------------------------ configuracoes
def pagina_configuracoes(conn, ctx):
    titulo("Configurações da residência", "Distribuidora, tarifa e limite de potência.", "settings")
    res = ctx["res"]
    dist = sorted({t["distribuidora"] for t in store.listar_tarifas(conn)} | {res["distribuidora"]})
    with st.container(border=True):
        c1, c2 = st.columns(2)
        distribuidora = c1.selectbox("Distribuidora", dist, index=dist.index(res["distribuidora"]))
        modalidade = c2.selectbox("Modalidade tarifária", ["convencional", "branca"],
                                  index=["convencional", "branca"].index(res["modalidade"]),
                                  format_func=str.capitalize)
        limite = st.number_input("Limite de potência simultânea (W; 0 = sem limite)", min_value=0,
                                 value=int(res["limite_potencia_w"] or 0), step=500,
                                 help="Soma máxima dos aparelhos ligados ao mesmo tempo (capacidade do disjuntor).")
        if st.button("Salvar", icon=":material/save:", type="primary"):
            store.atualizar_residencia(conn, ctx["rid"], distribuidora=distribuidora, modalidade=modalidade,
                                       limite_potencia_w=limite or None)
            st.success("Configurações salvas.")
            st.rerun()


# ------------------------------------------------------------------------ main
def pagina():
    st.set_page_config(page_title="Planejamento Energético", page_icon=":material/bolt:", layout="wide")
    st.markdown("<style>.block-container{padding-top:2.2rem}</style>", unsafe_allow_html=True)
    conn = conexao()
    ctx = cabecalho(conn)

    def com(fn):
        def pagina_com_contexto():
            faixa_contexto(ctx)
            fn(conn, ctx)
        return pagina_com_contexto

    paginas = [
        st.Page(com(pagina_visao_geral), title="Visão geral", icon=":material/home:", default=True),
        st.Page(com(pagina_equipamentos), title="Equipamentos", icon=":material/power:", url_path="equipamentos"),
        st.Page(com(pagina_planejar), title="Planejar consumo", icon=":material/calendar_month:", url_path="planejar"),
        st.Page(com(pagina_consumo_mensal), title="Consumo mensal", icon=":material/bar_chart:", url_path="consumo-mensal"),
        st.Page(com(pagina_comparar), title="Comparar tarifas", icon=":material/balance:", url_path="comparar-tarifas"),
        st.Page(com(pagina_catalogo), title="Catálogo", icon=":material/menu_book:", url_path="catalogo"),
        st.Page(com(pagina_configuracoes), title="Configurações", icon=":material/settings:", url_path="configuracoes"),
    ]
    with st.sidebar:
        st.markdown("### :material/bolt: Planejamento Energético")
    st.navigation(paginas).run()
    st.sidebar.caption("Motor lógico: SWI-Prolog (CLP(FD))")


if __name__ == "__main__":
    pagina()
