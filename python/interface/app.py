"""Interface Streamlit: Planejamento Energetico (Tarifa Branca + CLP(FD) em Prolog).

    python -m streamlit run python/interface/app.py

Variavel de ambiente ENERGIA_DADOS define a pasta dos arquivos JSON (padrao: dados).
Navegacao: Planejamento | Equipamentos | Configuracoes.
O Python so prepara dados e exibe; toda a otimizacao (variaveis, restricoes, custos, menor custo)
acontece no motor Prolog. A interface anterior (7 paginas) foi preservada em `app_legado.py`.
"""
from __future__ import annotations

import os
import re
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st

from python.database import seed, store
from python.interface import estilo, graficos
from python.interface.estilo import hhmm, num, rs
from python.services import cenario, explicar, prolog_service

DADOS_DIR = os.environ.get("ENERGIA_DADOS", "dados")
TEMPOS = [hhmm(m) for m in range(0, 1441, 30)]          # 00:00 ... 24:00 (intervalos de 30 min)
SEM_HABITUAL = "Sem horário habitual"


# ----------------------------------------------------------------- utilitarios
def conexao():
    """Armazenamento JSON sem estado em memoria (cada operacao le do disco) + cenario de planejamento."""
    conn = store.conectar(DADOS_DIR)
    store.inicializar(conn)
    seed.garantir_cenario_planejamento(conn)
    return conn


def para_min(txt: str) -> int:
    h, m = txt.split(":")
    return int(h) * 60 + int(m)


def duracao_txt(m: int | None) -> str:
    if not m:
        return "—"
    return f"{m} min" if m < 60 else (f"{m // 60} h" if m % 60 == 0 else f"{m // 60} h {m % 60:02d}")


def slug(nome: str, usados: set[str]) -> str:
    base = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_") or "equipamento"
    r, i = base, 2
    while r in usados:
        r, i = f"{base}_{i}", i + 1
    return r


def html(texto: str) -> None:
    st.markdown(texto, unsafe_allow_html=True)


def avisar(msg: str) -> None:
    st.session_state["_toast"] = msg


def contexto(conn) -> dict:
    rid = seed.garantir_cenario_planejamento(conn)
    res = store.obter_residencia(conn, rid)
    usos = store.listar_usos(conn, rid)
    precos, faixas, ilustrativo = cenario.tarifa_e_faixas_do_cenario(res)
    return {"rid": rid, "res": res, "usos": usos, "precos": precos, "faixas": faixas, "ilustrativo": ilustrativo}


# ------------------------------------------------------------ equipamentos: dialogos
def _form_equipamento(conn, ctx, uso: dict | None) -> None:
    k = f"eq{uso['id'] if uso else 'novo'}"
    faixas = ctx["faixas"]
    nome = st.text_input("Nome do equipamento", value=uso["nome"] if uso else "", key=f"{k}_nome",
                         placeholder="Ex.: Máquina de lavar")
    c1, c2 = st.columns(2)
    pot = c1.number_input("Potência (W)", min_value=1, step=50, key=f"{k}_pot",
                          value=int(uso["potencia_w"]) if uso else 1000)
    dur = c2.number_input("Duração necessária (min)", min_value=1, step=30, key=f"{k}_dur",
                          value=int(uso["duracao_min"]) if uso and uso["duracao_min"] else 60,
                          help="O equipamento funciona de forma contínua, em um único período por dia.")
    ini0 = hhmm(uso["janela_ini_min"]) if uso and uso["janela_ini_min"] is not None else "08:00"
    fim0 = hhmm(uso["janela_fim_min"]) if uso and uso["janela_fim_min"] is not None else "22:00"
    c3, c4 = st.columns(2)
    ini = c3.selectbox("Início permitido", TEMPOS[:-1], index=TEMPOS.index(ini0), key=f"{k}_ini")
    fim = c4.selectbox("Fim permitido", TEMPOS[1:], index=TEMPOS[1:].index(fim0), key=f"{k}_fim")
    hab0 = hhmm(uso["habitual_inicio_min"]) if uso and uso["habitual_inicio_min"] is not None else SEM_HABITUAL
    hab = st.selectbox("Horário habitual de início (opcional)", [SEM_HABITUAL] + TEMPOS[:-1],
                       index=([SEM_HABITUAL] + TEMPOS[:-1]).index(hab0), key=f"{k}_hab",
                       help="Usado para comparar o plano recomendado com o que você faz hoje e calcular a economia.")
    a, b = para_min(ini), para_min(fim)
    erros: list[str] = []
    if not nome.strip():
        erros.append("Informe o nome do equipamento.")
    if a >= b:
        erros.append("O início permitido deve ser anterior ao fim permitido.")
    html(estilo.barra_24h(faixas, (a, b) if a < b else None))
    if a < b and dur > b - a:
        st.warning(f"A duração ({duracao_txt(dur)}) é maior que a janela ({duracao_txt(b - a)}). "
                   "Você pode salvar, mas o Prolog vai informar que não há solução.", icon=":material/warning:")
    if dur % 30:
        st.caption(f"O motor trabalha em intervalos de 30 min: {dur} min serão contados como {-(-dur // 30) * 30} min.")
    for e in erros:
        st.error(e, icon=":material/error:")
    if st.button("Salvar alterações" if uso else "Adicionar equipamento", type="primary", disabled=bool(erros), key=f"{k}_ok"):
        campos = dict(nome=nome.strip(), potencia_w=pot, duracao_min=int(dur), janela_ini_min=a, janela_fim_min=b,
                      habitual_inicio_min=None if hab == SEM_HABITUAL else para_min(hab))
        try:
            if uso:
                store.atualizar_uso(conn, uso["id"], **campos)
            else:
                rot = slug(nome, {u["rotulo"] for u in ctx["usos"]})
                store.adicionar_uso(conn, ctx["rid"], rot, campos["nome"], pot, "flexivel", duracao_min=campos["duracao_min"],
                                    janela_ini_min=a, janela_fim_min=b, dias=("util",),
                                    habitual_inicio_min=campos["habitual_inicio_min"])
            avisar("Equipamento salvo.")
            st.rerun()
        except (store.ErroDados, ValueError) as e:
            st.error(f"Não foi possível salvar: {e}")


@st.dialog("Adicionar equipamento", width="large")
def dialogo_adicionar(conn, ctx):
    _form_equipamento(conn, ctx, None)


@st.dialog("Editar equipamento", width="large")
def dialogo_editar(conn, ctx, uso_id: int):
    uso = next((u for u in ctx["usos"] if u["id"] == uso_id), None)
    if uso is None:
        st.error("Equipamento não encontrado.")
        return
    _form_equipamento(conn, ctx, uso)


@st.dialog("Remover equipamento")
def dialogo_remover(conn, uso_id: int, nome: str):
    st.write(f"Remover **{nome}** do cenário? Essa ação não pode ser desfeita.")
    c1, c2 = st.columns(2)
    if c1.button("Remover", type="primary", width="stretch", key=f"rm_ok{uso_id}"):
        store.remover_uso(conn, uso_id)
        avisar("Equipamento removido.")
        st.rerun()
    if c2.button("Cancelar", width="stretch", key=f"rm_no{uso_id}"):
        st.rerun()


# ------------------------------------------------------------ equipamentos: tabela
def tabela_equipamentos(conn, ctx, prefixo: str, detalhada: bool = False) -> None:
    """Listagem com editar/remover por linha. `detalhada` acrescenta a barra de 24 h da janela."""
    usos = ctx["usos"]
    if not usos:
        html(estilo.alerta("info", "<b>Nenhum equipamento cadastrado.</b> Adicione os aparelhos que você quer programar; "
                                   "cada um é uma tarefa independente no planejamento."))
        return
    larg = [2.6, 1.2, 1.2, 1.8, 1.2] + ([2.6] if detalhada else []) + [1.1]
    rotulos = ["Equipamento", "Potência", "Duração", "Janela permitida", "Habitual"] + (["Janela no dia"] if detalhada else []) + ["Ações"]
    with st.container(key=f"cab-eq-{prefixo}"):
        for col, r in zip(st.columns(larg), rotulos):
            col.markdown(f"<span class='rotulo'><b>{r}</b></span>", unsafe_allow_html=True)
    for u in usos:
        fixo = u["categoria"] == "fixo"
        with st.container(key=f"linha-{prefixo}-{u['id']}"):
            cols = st.columns(larg, vertical_alignment="center")
            nome = u["nome"] + (f" ×{u['quantidade']}" if u["quantidade"] > 1 else "")
            cols[0].markdown(f"<div class='celula'><b>{nome}</b>"
                             + (" <span class='tag cnz'>carga fixa</span>" if fixo else "") + "</div>", unsafe_allow_html=True)
            lm = lambda r: f"<span class='lbl-m'>{r}</span>"        # rotulo visivel so no celular (tabela empilhada)
            cols[1].markdown(f"<div class='celula'>{lm('Potência')}{num(u['potencia_w'], 0)} W</div>", unsafe_allow_html=True)
            cols[2].markdown(f"<div class='celula'>{lm('Duração')}{'24 h' if fixo else duracao_txt(u['duracao_min'])}</div>", unsafe_allow_html=True)
            cols[3].markdown(f"<div class='celula'>{lm('Janela permitida')}" + ("dia todo" if fixo else f"{hhmm(u['janela_ini_min'])}–{hhmm(u['janela_fim_min'])}") + "</div>",
                             unsafe_allow_html=True)
            cols[4].markdown(f"<div class='celula'>{lm('Habitual')}{hhmm(u['habitual_inicio_min']) if u['habitual_inicio_min'] is not None else '—'}</div>",
                             unsafe_allow_html=True)
            if detalhada:
                cols[5].markdown(estilo.barra_24h(ctx["faixas"], (0, 1440) if fixo else (u["janela_ini_min"], u["janela_fim_min"]), escala=False),
                                 unsafe_allow_html=True)
            ac = cols[-1].columns(2)
            if not fixo and ac[0].button("", key=f"ed-{prefixo}-{u['id']}", icon=":material/edit:", type="tertiary", help="Editar"):
                dialogo_editar(conn, ctx, u["id"])
            if ac[1].button("", key=f"rm-{prefixo}-{u['id']}", icon=":material/delete:", type="tertiary", help="Remover"):
                dialogo_remover(conn, u["id"], u["nome"])


# ------------------------------------------------------------ configuracoes
def formulario_configuracoes(conn, ctx, k: str) -> None:
    res, precos = ctx["res"], ctx["precos"]
    hs = cenario.horarios_dos_postos(ctx["faixas"]) or {"inter_ini": 1020, "ponta_ini": 1080, "ponta_fim": 1260, "inter_fim": 1320}
    c1, c2 = st.columns([2, 1])
    nome = c1.text_input("Nome do cenário", value=res["nome"], key=f"{k}_nome")
    limite = c2.number_input("Limite máximo de potência (W)", min_value=100, step=500, key=f"{k}_lim",
                             value=int(res["limite_potencia_w"] or 6000),
                             help="Soma máxima dos equipamentos ligados ao mesmo tempo (capacidade do disjuntor).")
    st.selectbox("Modalidade tarifária", ["Tarifa Branca"], disabled=True, key=f"{k}_mod",
                 help="O sistema trabalha com a Tarifa Branca: fora de ponta, intermediário e ponta.")
    st.markdown("**Postos tarifários**")
    t = TEMPOS

    def sel(rot, chave, col, op):
        return col.selectbox(rot, op, index=op.index(hhmm(hs[chave])), key=f"{k}_{chave}")

    c = st.columns([1.3, 1, 1, 1.1], vertical_alignment="bottom")
    c[0].markdown("**Ponta**")
    p_ini = sel("Início", "ponta_ini", c[1], t[:-1])
    p_fim = sel("Fim", "ponta_fim", c[2], t[1:])
    preco_p = c[3].number_input("Preço (R$/kWh)", min_value=0.0, step=0.01, format="%.5f", value=float(precos["ponta"]), key=f"{k}_pp")
    c = st.columns([1.3, 1, 1, 1.1], vertical_alignment="bottom")
    c[0].markdown("**Intermediário**")
    i_ini = sel("Começa às", "inter_ini", c[1], t[:-1])
    i_fim = sel("Termina às", "inter_fim", c[2], t[1:])
    preco_i = c[3].number_input("Preço (R$/kWh)", min_value=0.0, step=0.01, format="%.5f", value=float(precos["intermediario"]), key=f"{k}_pi")
    st.caption("O intermediário vai do horário de início até o começo da ponta e do fim da ponta até o horário de término.")
    c = st.columns([1.3, 2.1, 1.1], vertical_alignment="bottom")
    c[0].markdown("**Fora de ponta**")
    c[1].caption("Todos os demais horários")
    preco_f = c[2].number_input("Preço (R$/kWh)", min_value=0.0, step=0.01, format="%.5f", value=float(precos["fora_ponta"]), key=f"{k}_pf")

    erros, faixas = [], []
    try:
        faixas = cenario.faixas_dos_horarios(para_min(i_ini), para_min(p_ini), para_min(p_fim), para_min(i_fim))
    except ValueError as e:
        erros.append(f"Horários dos postos: {e}.")
    if min(preco_p, preco_i, preco_f) <= 0:
        erros.append("Os três preços devem ser maiores que zero.")
    if not nome.strip():
        erros.append("Informe o nome do cenário.")
    if faixas:
        html(estilo.barra_24h(faixas) + estilo.legenda_postos(faixas))
    if not erros and not (preco_f <= preco_i <= preco_p):
        st.warning("Normalmente fora de ponta ≤ intermediário ≤ ponta. Confira os preços.", icon=":material/warning:")
    for e in erros:
        st.error(e, icon=":material/error:")
    if st.button("Salvar configurações", type="primary", disabled=bool(erros), key=f"{k}_ok", icon=":material/save:"):
        store.atualizar_residencia(conn, ctx["rid"], nome=nome.strip(), limite_potencia_w=int(limite),
                                   tarifa_branca={"fora_ponta": preco_f, "intermediario": preco_i, "ponta": preco_p},
                                   faixas=faixas, tarifa_ilustrativa=False)
        avisar("Configurações salvas.")
        st.rerun()


@st.dialog("Configurações do cenário", width="large")
def dialogo_configuracoes(conn, ctx):
    formulario_configuracoes(conn, ctx, "cfgd")


def resumo_configuracoes(ctx) -> None:
    """Leitura rapida do cenario (somente exibicao)."""
    faixas, precos = ctx["faixas"], ctx["precos"]
    linhas = []
    for posto in ("fora_ponta", "intermediario", "ponta"):
        trechos = [f"{hhmm(a)}–{hhmm(b)}" for p, a, b in estilo.faixa_de_postos(faixas) if p == posto]
        marca = estilo.POSTO_MARCA[posto]
        horario = "demais horários" if posto == "fora_ponta" else "<br>".join(trechos) or "—"
        linhas.append(f"<tr><td class='nw'><span style='color:{marca}'>●</span> {estilo.POSTO_NOME[posto]}</td>"
                      f"<td class='nw'>{horario}</td><td class='num nw'>{rs(precos[posto])}</td></tr>")
    lim = ctx["res"]["limite_potencia_w"]
    html(f"<div class='celula'><span class='rotulo'></span>"
         f"<b style='font-size:1.25rem'>{num(lim, 0) + ' W' if lim else 'não definido'}</b></div>"
         f"<div class='celula'><span class='rotulo'></span><br><b>Tarifa Branca</b> "
         + "</div>"
         "<div class='tabela-wrap'><table class='tab'><tr><th>Posto</th><th>Horário</th><th class='num'>R$/kWh</th></tr>"
         + "".join(linhas) + "</table></div>" + estilo.barra_24h(faixas))


# ------------------------------------------------------------ otimizacao
def _montar_atual(conn, ctx):
    try:
        return cenario.montar_requisicao_cenario(conn, ctx["rid"])
    except (cenario.DadosAusentes, store.ErroDados, ValueError, KeyError, TypeError):
        return None, None


def executar_otimizacao(conn, ctx) -> None:
    """Valida -> prepara -> envia ao Prolog -> recebe -> guarda. Nenhum resultado e simulado."""
    ss = st.session_state
    ss.pop("plano", None)
    ss.pop("falha", None)
    with st.status("Otimizando horários…", expanded=True) as status:
        st.write("Validando equipamentos…")
        erros = cenario.validar_cenario(conn, ctx["rid"])
        if any(a == "equipamentos" for a, _ in erros):
            status.update(label="Dados inválidos", state="error")
            ss["falha"] = {"tipo": "dados", "mensagens": [m for a, m in erros if a == "equipamentos"], "onde": "Equipamentos"}
            return
        st.write("Validando configurações…")
        if erros:
            status.update(label="Dados inválidos", state="error")
            ss["falha"] = {"tipo": "dados", "mensagens": [m for _, m in erros], "onde": "Configurações"}
            return
        st.write("Preparando os dados do cenário…")
        req, meta = cenario.montar_requisicao_cenario(conn, ctx["rid"])
        st.write("Enviando o cenário (JSON) ao Prolog…")
        prolog_service.limpar_cache()                     # cada clique consulta o motor de fato
        t0 = time.perf_counter()
        try:
            st.write("Executando o motor CLP(FD)…")
            resp = prolog_service.executar(req, timeout=60)
        except prolog_service.ErroEntrada as e:
            status.update(label="O Prolog rejeitou os dados", state="error")
            ss["falha"] = {"tipo": "entrada", "mensagens": [str(e)]}
            return
        except prolog_service.ErroMotor as e:
            status.update(label="Falha ao executar o Prolog", state="error")
            ss["falha"] = {"tipo": "motor", "mensagens": [str(e)]}
            return
        except Exception as e:                            # noqa: BLE001 - falha inesperada: mostra em vez de quebrar a tela
            status.update(label="Erro inesperado", state="error")
            ss["falha"] = {"tipo": "interno", "mensagens": [f"{type(e).__name__}: {e}"]}
            return
        total = (time.perf_counter() - t0) * 1000
        st.write("Resultado recebido do Prolog.")
        ss["plano"] = {"req": req, "resp": resp, "meta": meta, "total_ms": total}
        if resp["status"] == "ok":
            status.update(label="Programação encontrada", state="complete", expanded=False)
        else:
            status.update(label="O Prolog não encontrou programação válida", state="error", expanded=False)


def painel_otimizacao(conn, ctx, req_atual: dict | None) -> None:
    ss = st.session_state
    lim = ctx["res"]["limite_potencia_w"]
    n = len([u for u in ctx["usos"] if u["categoria"] != "fixo"])
    with st.container(key="painel-acao"):
        c1, c2 = st.columns([3, 1.2], vertical_alignment="center")
        with c1:
            html("<p class='acao-titulo'>Encontrar a programação de menor custo</p>"
                 f"<p class='p-sub'>O Prolog define o horário de início de cada um dos {n} equipamentos, respeitando a janela, "
                 f"a duração e o limite de {num(lim, 0) if lim else '—'} W, e escolhe a combinação mais barata na Tarifa Branca.</p>"
                 "<div class='passos'><span>Validar</span><span>Preparar dados</span><span>Enviar ao Prolog</span>"
                 "<span>Executar CLP(FD)</span><span>Receber resultado</span><span>Atualizar tela</span></div>")
        clicou = c2.button("Otimizar horários", type="primary", icon=":material/bolt:", width="stretch", key="btn-otimizar")
        if clicou:
            executar_otimizacao(conn, ctx)
        falha = ss.get("falha")
        if falha:
            titulos = {"dados": f"Corrija os dados ({falha.get('onde', '')}) antes de otimizar:",
                       "entrada": "O motor Prolog recusou o cenário:",
                       "motor": "Não foi possível executar o motor Prolog:",
                       "interno": "Erro inesperado na execução:"}
            itens = "".join(f"<li>{m}</li>" for m in falha["mensagens"])
            html(estilo.alerta("erro", f"<b>{titulos[falha['tipo']]}</b><ul style='margin:.3rem 0 0 1.1rem;padding:0'>{itens}</ul>"))
        elif "plano" in ss:
            p = ss["plano"]
            plano_atual = req_atual is not None and p["req"] == req_atual    # relido APOS o clique: um clique basta
            est = p["resp"].get("estatisticas", {})
            sufixo = f" · CLP(FD) {est.get('tempo_ms', '?')} ms" if est else ""
            if not plano_atual:
                html(estilo.alerta("aviso", "Equipamentos ou configurações mudaram depois da última otimização. "
                                            "Clique em <b>Otimizar horários</b> para atualizar o resultado."))
            elif p["resp"]["status"] == "ok":
                html(f"<p class='p-sub'>Última execução válida{sufixo}.</p>")
            else:
                html("<p class='p-sub'>Última execução: sem solução para as restrições atuais.</p>")
        else:
            html("<p class='p-sub'>Nenhuma otimização executada ainda. Os resultados aparecem abaixo depois do primeiro clique.</p>")


# ------------------------------------------------------------ resultados
def _kpis(ctx, plano_ok: dict | None, desatualizado: bool) -> str:
    n = len([u for u in ctx["usos"] if u["categoria"] != "fixo"])
    lim = ctx["res"]["limite_potencia_w"]
    sem_hab = any(u["habitual_inicio_min"] is None for u in ctx["usos"] if u["categoria"] != "fixo")
    k1 = estilo.kpi("Equipamentos cadastrados", str(n), "programáveis no dia")
    k2 = estilo.kpi("Limite de potência", f"{num(lim, 0)} W" if lim else "—", "simultânea máxima")
    if plano_ok and not desatualizado:
        r = plano_ok["resp"]
        hab = r.get("habitual")
        eco = r.get("economia") or {}
        ch = hab["custo_programavel_rs"] if hab else None
        k3 = estilo.kpi("Custo habitual estimado", rs(ch), "por dia útil" if ch is not None else "sem horário habitual completo",
                        "" if ch is not None else "sem")
        d = (f"economia de {rs(eco['rs'])} ({num(eco['percentual_sobre_custo_programavel'], 1)}%)"
             if eco.get("rs") else "por dia útil")
        k4 = estilo.kpi("Custo otimizado", rs(r["custo_programavel_rs"]), d, "ok" if eco.get("rs") else "")
    else:
        espera = "resultado desatualizado: otimize de novo" if desatualizado else (
            "informe o horário habitual dos equipamentos" if sem_hab else "calculado pelo Prolog ao otimizar")
        k3 = estilo.kpi("Custo habitual estimado", "—", espera, "sem")
        k4 = estilo.kpi("Custo otimizado", "—", "resultado desatualizado: otimize de novo" if desatualizado else "aguardando otimização", "sem")
    return f"<div class='kpis'>{k1}{k2}{k3}{k4}</div>"


def painel_resumo_financeiro(r: dict) -> None:
    hab, eco = r.get("habitual"), r.get("economia") or {}
    ch = hab["custo_programavel_rs"] if hab else None
    co = r["custo_programavel_rs"]
    with st.container(key="painel-financeiro"):
        c1, c2 = st.columns([1, 1.5], vertical_alignment="center")
        with c1:
            html(estilo.titulo_painel("Resumo financeiro", "Estimativa para um dia útil"))
            if eco.get("rs") is not None:
                html(f"<div class='eco-grande'>{rs(eco['rs'])}</div>"
                     f"<div class='p-sub'>de economia · {num(eco['percentual_sobre_custo_programavel'], 1)}% do custo habitual</div>")
            else:
                html("<div class='eco-grande neutro'>—</div><div class='p-sub'>Economia não calculada</div>")
        with c2:
            topo = max(x for x in (ch, co) if x is not None) or 1
            linhas = ""
            if ch is not None:
                linhas += (f"<div class='cmp-linha'><span>Habitual</span><div class='trilho'><div class='barra' style='width:{ch / topo * 100:.1f}%;background:#98A2BC'></div></div>"
                           f"<span class='val'>{rs(ch)}</span></div>")
            linhas += (f"<div class='cmp-linha'><span>Otimizado</span><div class='trilho'><div class='barra' style='width:{co / topo * 100:.1f}%;background:{estilo.AZUL}'></div></div>"
                       f"<span class='val'>{rs(co)}</span></div>")
            html(linhas)
        if eco.get("rs") is None:
            motivo = eco.get("mensagem") or "Economia não calculada."
            if hab and not hab["valida"]:
                motivo = "O horário habitual não é válido: " + " ".join(hab["violacoes"])
            elif hab is None:
                motivo = "Informe o horário habitual de todos os equipamentos para comparar com o plano recomendado."
            html(estilo.alerta("aviso", motivo))
        elif eco["rs"] == 0:
            html(estilo.alerta("info", eco.get("mensagem", "")))


def painel_programacao(r: dict, req: dict) -> None:
    hab = {p["id"]: p for p in ((r.get("habitual") or {}).get("programacao") or [])}
    linhas = ""
    for p in sorted(r["programacao"], key=lambda p: (p["inicio_slot"], p["nome"])):
        h = hab.get(p["id"])
        ant = f"<span class='mudo'>habitual {h['inicio']}</span>" if h else ""
        linhas += (f"<tr><td><b>{p['nome']}</b></td><td><span class='pill'>{p['inicio']}</span>{ant}</td><td>{p['fim']}</td>"
                   f"<td>{duracao_txt(p['duracao_slots'] * 30)}</td><td class='num'>{num(p['energia_kwh'])} kWh</td>"
                   f"<td class='num'>{rs(p['custo_rs'])}</td></tr>")
    linhas += (f"<tr><td colspan='4'><b>Total do dia</b></td><td class='num'><b>{num(r['consumo_programavel_kwh'])} kWh</b></td>"
               f"<td class='num'><b>{rs(r['custo_programavel_rs'])}</b></td></tr>")
    with st.container(key="painel-programacao"):
        html(estilo.titulo_painel("Programação recomendada", "Horários encontrados pelo Prolog para cada equipamento")
             + "<div class='tabela-wrap'><table class='tab'><tr><th>Equipamento</th><th>Início recomendado</th><th>Fim</th>"
               "<th>Duração</th><th class='num'>Energia</th><th class='num'>Custo</th></tr>" + linhas + "</table></div>"
             + "<p class='p-sub'>Duração contada em intervalos de 30 min (arredondada para cima).</p>")


def _legenda_tempo(req: dict, com_rec: bool) -> str:
    itens = [f"<span><span class='q' style='background:{estilo.AZUL}'></span>Recomendado pelo Prolog</span>"] if com_rec else []
    itens += [f"<span><span class='q' style='background:{graficos.CINZA}'></span>Horário habitual</span>",
              f"<span><span class='q' style='background:{estilo.AZUL}22;outline:1px solid {estilo.AZUL}55'></span>Janela permitida</span>"]
    return estilo.legenda_postos(req["tarifa"]["faixas"]) + "<div class='legenda'>" + "".join(itens) + "</div>"


def painel_linha_do_tempo(req: dict, r: dict | None) -> None:
    with st.container(key="painel-tempo"):
        html(estilo.titulo_painel("Linha do tempo de 24 horas",
                                  "Cada equipamento em sua linha, sobre os postos tarifários do dia" if r else
                                  "Janelas permitidas e horários habituais; a recomendação do Prolog aparece aqui depois de otimizar")
             + _legenda_tempo(req, r is not None))
        st.altair_chart(graficos.linha_do_tempo(req, r), theme=None, width="stretch")


def painel_potencia(req: dict, r: dict | None) -> None:
    lim = req.get("limite_potencia_w")
    with st.container(key="painel-potencia"):
        titulo_pot = estilo.titulo_painel("Potência simultânea", "Soma dos equipamentos ligados em cada intervalo de 30 min, contra o limite configurado")
        if not r:
            html(titulo_pot + "<div class='vazio'>Aguardando otimização. O gráfico mostrará a potência usada em cada intervalo e destacará "
                 "qualquer momento em que o limite seja ultrapassado.</div>")
        else:
            html(titulo_pot)
            curva = explicar.curva_potencia(r["programacao"])
            pico, onde = explicar.picos(curva)
            partes = [f"<span class='tag vrd'>Pico recomendado: {num(pico, 0)} W</span> <span class='mudo' style='display:inline'>{onde}</span>"]
            hab = (r.get("habitual") or {}).get("programacao")
            if hab:
                ph, oh = explicar.picos(explicar.curva_potencia(hab))
                if lim and ph > lim:
                    partes.append(f" <span class='tag amb'>Habitual excede o limite: {num(ph, 0)} W ({oh})</span>")
                else:
                    partes.append(f" <span class='tag cnz'>Pico habitual: {num(ph, 0)} W</span>")
            leg = (f"<span><span class='q' style='background:{estilo.AZUL}'></span>Recomendado</span>"
                   f"<span><span class='q' style='background:{graficos.CINZA}'></span>Habitual</span>"
                   f"<span><span class='q' style='background:{graficos.AMBAR_LIMITE}'></span>Limite</span>"
                   f"<span><span class='q' style='background:{estilo.VERMELHO}66'></span>Habitual acima do limite</span>")
            html("<div>" + "".join(partes) + "</div><div class='legenda'>" + leg + "</div>")
        st.altair_chart(graficos.grafico_potencia(req, r), theme=None, width="stretch")


def painel_explicacao(r: dict, req: dict) -> None:
    itens = explicar.explicar_resultado(r, req)
    lis = "".join(f"<li><span class='m mk-{i['tipo']}'></span><span>{i['texto']}</span></li>" for i in itens)
    with st.container(key="painel-explicacao"):
        html(estilo.titulo_painel("Por que esse plano", "Leitura objetiva do que o Prolog devolveu") + f"<ul class='expl'>{lis}</ul>")


def resultado_infactivel(r: dict) -> None:
    with st.container(key="painel-sem-solucao"):
        html(estilo.titulo_painel("Sem programação possível", "O Prolog verificou as restrições e não encontrou nenhuma combinação válida")
             + estilo.alerta("erro", f"<b>{r['mensagem']}</b>"))
        if r.get("causas_diretas"):
            html("<p class='p-titulo' style='margin-top:.6rem'>Causas identificadas</p><ul class='expl'>"
                 + "".join(f"<li><span class='m mk-alerta'></span><span>{t}</span></li>" for t in r["causas_diretas"]) + "</ul>")
        if r.get("conflito_minimal"):
            html("<p class='p-titulo'>Conjunto mínimo em conflito</p><p class='p-sub'>Este conjunto já basta para tornar o cenário impossível: "
                 + "; ".join(r["conflito_minimal"]) + ". É mínimo por inclusão (nenhum item pode ser retirado sem desfazer o conflito "
                 "dentro dele); pode haver outros conjuntos em conflito.</p>")
        if r.get("relaxamentos_que_resolvem"):
            html("<p class='p-titulo' style='margin-top:.6rem'>O que pode resolver</p><ul class='expl'>"
                 + "".join(f"<li><span class='m mk-ok'></span><span>{t}</span></li>" for t in r["relaxamentos_que_resolvem"]) + "</ul>")


def secao_resultados(conn, ctx, req_atual: dict | None) -> None:
    ss = st.session_state
    plano = ss.get("plano")
    if req_atual is None:
        return
    if plano is None:
        with st.container(key="painel-programacao"):
            html(estilo.titulo_painel("Programação recomendada", "Horários encontrados pelo Prolog para cada equipamento")
                 + "<div class='vazio'><b>Ainda não há programação.</b> Revise os equipamentos e as configurações e clique em "
                   "<b>Otimizar horários</b>. O Prolog vai preencher esta tabela com o início, o fim, a energia e o custo de cada equipamento.</div>")
        painel_linha_do_tempo(req_atual, None)
        painel_potencia(req_atual, None)
        return
    desatualizado = plano["req"] != req_atual
    r, req = plano["resp"], plano["req"]
    if r["status"] != "ok":
        resultado_infactivel(r)
        painel_linha_do_tempo(req, None)
        return
    painel_resumo_financeiro(r)
    painel_programacao(r, req)
    painel_linha_do_tempo(req, r)
    painel_potencia(req, r)
    painel_explicacao(r, req)
    if plano["meta"]["avisos"]:
        with st.expander("Avisos sobre os dados"):
            for a in plano["meta"]["avisos"]:
                st.warning(a, icon=":material/info:")
    st.caption(r["observacao"])


# ------------------------------------------------------------ paginas
def pagina_planejamento(conn, ctx) -> None:
    ss = st.session_state
    req_atual, _ = _montar_atual(conn, ctx)
    plano = ss.get("plano")
    desatualizado = bool(plano and (req_atual is None or plano["req"] != req_atual))
    html(estilo.titulo_pagina("Planejamento Energético",
                              "Organize os horários de funcionamento dos equipamentos e encontre uma programação mais econômica."))
    kpis = st.empty()
    esq, dir_ = st.columns([5, 3], gap="medium")
    with esq:
        with st.container(key="painel-equip"):
            a, b = st.columns([3, 1.3], vertical_alignment="center")
            a.markdown(estilo.titulo_painel("Equipamentos cadastrados", "Cada aparelho é uma tarefa independente, usada uma vez ao dia"),
                       unsafe_allow_html=True)
            if b.button("Adicionar", icon=":material/add:", type="secondary", width="stretch", key="add-plan"):
                dialogo_adicionar(conn, ctx)
            tabela_equipamentos(conn, ctx, "plan")
    with dir_:
        with st.container(key="painel-config"):
            a, b = st.columns([2, 1.3], vertical_alignment="center")
            a.markdown(estilo.titulo_painel("Configurações do cenário", "Limite e Tarifa Branca"), unsafe_allow_html=True)
            if b.button("Editar", icon=":material/tune:", type="secondary", width="stretch", key="edit-cfg"):
                dialogo_configuracoes(conn, ctx)
            resumo_configuracoes(ctx)
    painel_otimizacao(conn, ctx, req_atual)
    plano = ss.get("plano")                                   # pode ter acabado de ser calculado
    desatualizado = bool(plano and (req_atual is None or plano["req"] != req_atual))
    plano_ok = plano if plano and plano["resp"]["status"] == "ok" else None
    kpis.markdown(_kpis(ctx, plano_ok, desatualizado), unsafe_allow_html=True)
    if req_atual is None:
        html(estilo.alerta("erro", "Não foi possível montar o cenário com os dados atuais. Revise equipamentos e configurações."))
        return
    secao_resultados(conn, ctx, req_atual)


def pagina_equipamentos(conn, ctx) -> None:
    html(estilo.titulo_pagina("Equipamentos", "Cadastre os aparelhos, a janela em que cada um pode funcionar e o horário em que você costuma usá-lo."))
    with st.container(key="painel-equip-lista"):
        a, b = st.columns([3, 1.2], vertical_alignment="center")
        n = len(ctx["usos"])
        a.markdown(estilo.titulo_painel("Equipamentos cadastrados", f"{n} equipamento{'s' if n != 1 else ''} no cenário"), unsafe_allow_html=True)
        if b.button("Adicionar equipamento", icon=":material/add:", type="primary", width="stretch", key="add-eq"):
            dialogo_adicionar(conn, ctx)
        tabela_equipamentos(conn, ctx, "eq", detalhada=True)
        html(estilo.legenda_postos(ctx["faixas"]))
        st.caption("A barra azul mostra a janela permitida; as cores de fundo são os postos tarifários. "
                   "Se o horário habitual estiver preenchido em todos os equipamentos, o planejamento calcula a economia.")


def pagina_configuracoes(conn, ctx) -> None:
    html(estilo.titulo_pagina("Configurações", "Limite de potência, tarifas da Tarifa Branca e horários dos postos tarifários."))
    with st.container(key="painel-cfg-form"):
        if ctx["ilustrativo"]:
            html(estilo.alerta("aviso", "<b>Valores ilustrativos.</b> Os preços e horários abaixo são apenas um ponto de partida e "
                                        "<b>não são tarifas oficiais</b>. Substitua pelos dados da sua distribuidora e salve."))
        formulario_configuracoes(conn, ctx, "cfgp")


# ------------------------------------------------------------------------ main
def pagina():
    st.set_page_config(page_title="Planejamento Energético", page_icon=":material/bolt:", layout="wide")
    st.markdown(estilo.CSS, unsafe_allow_html=True)
    conn = conexao()
    ctx = contexto(conn)
    n_prog = len([u for u in ctx["usos"] if u["categoria"] != "fixo"])
    st.markdown(estilo.cabecalho(ctx["res"]["nome"], n_prog, ctx["res"]["limite_potencia_w"]), unsafe_allow_html=True)
    st.sidebar.markdown("<div class='rodape-menu'><b>Planejamento Energético</b><br>Otimização com Prolog (CLP(FD))</div>",
                        unsafe_allow_html=True)
    if "_toast" in st.session_state:
        st.toast(st.session_state.pop("_toast"), icon=":material/check_circle:")
    paginas = [
        st.Page(lambda: pagina_planejamento(conn, ctx), title="Planejamento", icon=":material/event_note:", default=True),
        st.Page(lambda: pagina_equipamentos(conn, ctx), title="Equipamentos", icon=":material/devices:", url_path="equipamentos"),
        st.Page(lambda: pagina_configuracoes(conn, ctx), title="Configurações", icon=":material/tune:", url_path="configuracoes"),
    ]
    st.navigation(paginas).run()


if __name__ == "__main__":
    pagina()
