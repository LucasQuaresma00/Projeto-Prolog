"""Interface de linha de comando.

    python -m python.cli init                      # cria a pasta dados/ (JSON) e carrega dados de exemplo
    python -m python.cli catalogo [--busca TERMO]
    python -m python.cli planejar [--residencia 1] [--dia util] [--mes 2026-11] [--motor clpfd]
    python -m python.cli mes [--residencia 1] [--mes 2026-11] [--bandeira amarela]
    python -m python.cli impacto --rotulo tv --nome TV --potencia 120 --duracao 240 [--janela 18:00-23:00] [--qtd 1]
    python -m python.cli cenario arquivo.json [--motor puro]   # cenario JSON direto, sem pasta de dados
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from .database import seed, store
from .data.bandeiras import ADICIONAL_KWH
from .services import cenario, mensal, prolog_service

DIAS = {"util": "dia util", "fim_semana": "fim de semana/feriado"}


def fmt_rs(v) -> str:
    return "n/d" if v is None else f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar(resp: dict, meta: dict | None = None) -> str:
    L: list[str] = []
    if resp["status"] == "infactivel":
        L.append("SEM SOLUCAO: " + resp["mensagem"])
        for t in resp.get("causas_diretas", []):
            L.append(f"  - {t}")
        if resp.get("conflito_minimal"):
            L.append("  Conjunto minimal em conflito (minimal por inclusao, nao necessariamente o menor): " + "; ".join(resp["conflito_minimal"]))
        for t in resp.get("relaxamentos_que_resolvem", []):
            L.append(f"  > {t}")
    else:
        est = resp["estatisticas"]
        L.append(f"Programacao otima (motor {est['motor']}, {est['tempo_ms']} ms, "
                 f"{est['inferencias']:,} inferencias)")
        L.append(f"{'Equipamento':<26}{'Inicio':>8}{'Fim':>8}{'kWh':>8}{'Custo':>12}")
        for p in resp["programacao"]:
            L.append(f"{p['nome'][:25]:<26}{p['inicio']:>8}{p['fim']:>8}"
                     f"{p['energia_kwh']:>8.2f}{fmt_rs(p['custo_rs']):>12}")
        L.append(f"Custo programavel : {fmt_rs(resp['custo_programavel_rs'])}  "
                 f"({resp['consumo_programavel_kwh']:.2f} kWh)")
        L.append(f"Carga fixa        : {fmt_rs(resp['custo_fixo_rs'])}  "
                 f"({resp['consumo_fixo_kwh']:.2f} kWh)")
        L.append(f"Total estimado    : {fmt_rs(resp['custo_total_rs'])}")
        cp = resp["consumo_por_posto_kwh"]
        L.append("kWh no dia por posto: " + ", ".join(f"{k} {v:.2f}" for k, v in cp.items()))
        hab = resp.get("habitual")
        if hab:
            L.append("")
            L.append(f"Programacao habitual: {fmt_rs(hab['custo_programavel_rs'])} "
                     f"({'valida' if hab['valida'] else 'VIOLA restricoes'})")
            for v in hab["violacoes"]:
                L.append(f"  ! {v}")
            L.append(f"Economia: {resp['economia']['mensagem']}")
            if resp["economia"]["rs"] is not None:
                L.append(f"  {fmt_rs(resp['economia']['rs'])} "
                         f"({resp['economia']['percentual_sobre_custo_programavel']:.1f}% do custo programavel)")
        if resp["alternativas_descartadas"]:
            L.append("")
            L.append("Alternativas mais baratas descartadas:")
            for d in resp["alternativas_descartadas"]:
                L.append(f"  - {d['equipamento']} as {d['inicio']} ({fmt_rs(d['custo_rs'])}): "
                         + " ".join(d["motivos"]))
    for a in (meta or {}).get("avisos", []):
        L.append(f"[aviso] {a}")
    L.append("Estimativa de energia (TE+TUSD+bandeira); sem tributos ou outras cobrancas.")
    return "\n".join(L)


def cmd_init(a):
    conn = store.conectar(a.dados)
    store.inicializar(conn)
    n = seed.carregar_dados_base(conn)
    rid = seed.criar_residencia_demo(conn) if not store.listar_residencias(conn) else None
    print(f"Pasta de dados {a.dados}: {n}" + (f"; residencia de demonstracao id={rid}" if rid else ""))


def cmd_catalogo(a):
    conn = store.conectar(a.dados)
    for r in store.buscar_catalogo(conn, termo=a.busca):
        pot = f"{r['potencia_w']:.0f} W" if r["potencia_w"] else f"{r['consumo_kwh_mes']} kWh/mes"
        print(f"[{r['id']}] {r['tipo']:<16}{r['modelo']:<46}{pot:<14}{r['categoria']:<9}fonte: {r['fonte']}")


def cmd_planejar(a):
    conn = store.conectar(a.dados)
    mes = a.mes or date.today().strftime("%Y-%m")
    req, meta = cenario.montar_requisicao(conn, a.residencia, a.dia, mes, a.motor, a.modalidade, a.bandeira)
    resp = prolog_service.executar(req, timeout=a.timeout)
    print(json.dumps(resp, ensure_ascii=False, indent=2) if a.json else formatar(resp, meta))


def _tabela_mes(r: dict) -> list[str]:
    k = r["kwh_por_posto"]
    L = [f"Mes {r['mes']}: {r['dias']['util']} dias uteis + {r['dias']['fim_semana']} fins de semana/feriados",
         "Consumo: " + ", ".join(f"{p} {k[p]:.1f} kWh" for p in mensal.POSTOS)
         + f"  | total {r['kwh_total']:.1f} kWh ({r['percentual_ponta']:.1f}% na ponta)",
         "Custo do mes por bandeira (TE+TUSD+bandeira, sem tributos):"]
    for b, v in r["custo_por_bandeira_rs"].items():
        L.append(f"  {b:<12}{fmt_rs(v):>14}" + ("   <- selecionada" if b == r["bandeira"] else ""))
    for pr in r["problemas"]:
        L.append(f"[SEM SOLUCAO no dia {pr['dia']}] {pr['mensagem']}")
    L += [f"[aviso] {x}" for x in r["avisos"]]
    return L


def cmd_mes(a):
    conn = store.conectar(a.dados)
    mes = a.mes or date.today().strftime("%Y-%m")
    r = mensal.estimar_mes(conn, a.residencia, mes, a.bandeira, a.motor, tuple(a.feriado or ()))
    print("\n".join(_tabela_mes(r)))


def cmd_impacto(a):
    conn = store.conectar(a.dados)
    mes = a.mes or date.today().strftime("%Y-%m")
    ini, fim = (0, 1440)
    if a.janela:
        (h1, m1), (h2, m2) = (tuple(map(int, x.split(":"))) for x in a.janela.split("-"))
        ini, fim = h1 * 60 + m1, h2 * 60 + m2
    extra = mensal.aparelho_extra(a.rotulo, a.nome or a.rotulo, a.potencia, a.duracao, a.qtd, ini, fim,
                                  tuple(a.dias.split(",")), "fixo" if a.fixo else "flexivel")
    r = mensal.impacto_novo_aparelho(conn, a.residencia, mes, extra, a.bandeira, a.motor, tuple(a.feriado or ()))
    d = r["delta"]
    if d is None:
        for pr in r["antes"]["problemas"] + r["depois"]["problemas"]:
            print(f"[SEM SOLUCAO, dia {pr['dia']}] {pr['mensagem']} " + " ".join(pr["causas"]))
        return
    print(f"Impacto de '{a.nome or a.rotulo}' em {mes}:")
    print("  kWh a mais: " + ", ".join(f"{p} {d['kwh_por_posto'][p]:+.1f}" for p in mensal.POSTOS)
          + f"  | total {d['kwh_total']:+.1f} kWh")
    for b, v in d["custo_por_bandeira_rs"].items():
        print(f"  {b:<12}{fmt_rs(v):>12} a mais por mes")
    for pr in r["depois"]["problemas"]:
        print(f"[SEM SOLUCAO com o aparelho, dia {pr['dia']}] {pr['mensagem']}")
    print("\nMes ANTES:"); print("\n".join("  " + x for x in _tabela_mes(r["antes"])))


def cmd_cenario(a):
    with open(a.arquivo, encoding="utf-8") as f:
        req = json.load(f)
    if a.motor:
        req["motor"] = a.motor
    resp = prolog_service.executar(req, timeout=a.timeout)
    print(json.dumps(resp, ensure_ascii=False, indent=2) if a.json else formatar(resp))


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m python.cli", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dados", default="dados", help="pasta com os arquivos JSON (padrao: dados)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init").set_defaults(f=cmd_init)
    c = sub.add_parser("catalogo"); c.add_argument("--busca"); c.set_defaults(f=cmd_catalogo)
    pl = sub.add_parser("planejar")
    pl.add_argument("--residencia", type=int, default=1)
    pl.add_argument("--dia", choices=list(DIAS), default="util")
    pl.add_argument("--mes", help="AAAA-MM (padrao: mes atual)")
    pl.add_argument("--motor", choices=["clpfd", "puro"], default="clpfd")
    pl.add_argument("--modalidade", choices=["convencional", "branca"])
    pl.add_argument("--timeout", type=float, default=60)
    pl.add_argument("--json", action="store_true")
    pl.set_defaults(f=cmd_planejar)
    BAND = list(ADICIONAL_KWH)
    pl.add_argument("--bandeira", choices=BAND)
    me = sub.add_parser("mes")
    me.add_argument("--residencia", type=int, default=1); me.add_argument("--mes")
    me.add_argument("--bandeira", choices=BAND); me.add_argument("--motor", choices=["clpfd", "puro"], default="clpfd")
    me.add_argument("--feriado", action="append", help="AAAA-MM-DD (repita para varios)")
    me.set_defaults(f=cmd_mes)
    im = sub.add_parser("impacto")
    im.add_argument("--residencia", type=int, default=1); im.add_argument("--mes")
    im.add_argument("--rotulo", required=True); im.add_argument("--nome")
    im.add_argument("--potencia", type=float, required=True); im.add_argument("--duracao", type=int, default=60)
    im.add_argument("--qtd", type=int, default=1); im.add_argument("--janela", help="HH:MM-HH:MM")
    im.add_argument("--dias", default="util,fim_semana"); im.add_argument("--fixo", action="store_true")
    im.add_argument("--bandeira", choices=BAND); im.add_argument("--motor", choices=["clpfd", "puro"], default="clpfd")
    im.add_argument("--feriado", action="append"); im.set_defaults(f=cmd_impacto)
    ce = sub.add_parser("cenario"); ce.add_argument("arquivo")
    ce.add_argument("--motor", choices=["clpfd", "puro"]); ce.add_argument("--timeout", type=float, default=60)
    ce.add_argument("--json", action="store_true"); ce.set_defaults(f=cmd_cenario)
    a = p.parse_args(argv)
    try:
        a.f(a)
    except (prolog_service.ErroMotor, cenario.DadosAusentes, store.ErroDados) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
