"""Testes de integracao Python <-> Prolog, dados e validacao independente.

O "oraculo" (forca bruta em Python, aritmetica exata com Fraction) existe SOMENTE
nos testes, para conferir que o motor Prolog acha o otimo correto. Ele nao faz
parte do sistema.
"""
import itertools
import random
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest

from python import cli
from python.data import aneel, inmetro
from python.database import seed, store
from python.services import mensal, cenario, prolog_service
from python.services.prolog_service import ErroEntrada, ErroMotor, executar

RAIZ = Path(__file__).resolve().parents[1]
FIX = RAIZ / "tests" / "fixtures"


# ======================================================== suite Prolog (plunit)
def test_suite_plunit_passa():
    proc = subprocess.run(
        [prolog_service.localizar_swipl(), "-q", "-g", "run_tests", "-t", "halt", str(RAIZ / "tests/prolog/test_motor.pl")],
        capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stdout + proc.stderr


# ============================================================ oraculo independente
def _f(x):
    return Fraction(str(x))


def _preco_slot(req, slot):
    base_cfg = req["tarifa"]
    if req["modalidade"] == "convencional":
        base = _f(base_cfg["convencional"])
    else:
        b = base_cfg["branca"]
        if "faixas" in base_cfg:
            fx = [(f["posto"], f["ini_min"] // 30, f["fim_min"] // 30) for f in base_cfg["faixas"]]
        else:
            pi, pf = base_cfg.get("ponta_ini_min", 1080) // 30, base_cfg.get("ponta_fim_min", 1260) // 30
            fx = [("ponta", pi, pf), ("intermediario", pi - 2, pi), ("intermediario", pf, pf + 2)]
        base = _f(b["fora_ponta"])
        if req["dia"] == "util":
            for posto, i, f in fx:
                if i <= slot < f:
                    base = _f(b[posto])
    return base + _f(req.get("bandeira_adicional", 0))


def _w(x):
    """Arredondamento do motor (Prolog round/1: meio-ponto para cima)."""
    return int(x + 0.5)


def oraculo(req):
    """(custo_otimo_programavel_RS, tuple_de_inicios) ou None se infactivel."""
    eqs = sorted((e for e in req["equipamentos"] if e["categoria"] != "fixo"
                  and req["dia"] in e.get("dias", ["util", "fim_semana"])), key=lambda e: e["id"])
    fixa = sum(_w(e["potencia_w"]) for e in req["equipamentos"] if e["categoria"] == "fixo")
    lim = req.get("limite_potencia_w")
    efetivo = None if lim is None else lim - fixa
    pares = {frozenset(p) for p in req.get("incompativeis", [])}
    precos = [_preco_slot(req, s) for s in range(48)]
    dom, dur = [], []
    for e in eqs:
        d = -(-e["duracao_min"] // 30)
        lo = -(-e["janela_ini_min"] // 30)
        hi = min(e["janela_fim_min"] // 30, 48)
        dur.append(d)
        dom.append(range(lo, hi - d + 1))
    melhor = None
    for starts in itertools.product(*dom):
        carga = [0] * 48
        ok = True
        for e, s, d in zip(eqs, starts, dur):
            for sl in range(s, s + d):
                carga[sl] += _w(e["potencia_w"])
        if efetivo is not None and any(c > efetivo for c in carga):
            continue
        for (i, a), (j, b) in itertools.combinations(enumerate(eqs), 2):
            if frozenset((a["id"], b["id"])) in pares and starts[i] < starts[j] + dur[j] and starts[j] < starts[i] + dur[i]:
                ok = False
                break
        if not ok:
            continue
        custo = sum(Fraction(_w(e["potencia_w"]), 1000) * Fraction(1, 2) * precos[sl]
                    for e, s, d in zip(eqs, starts, dur) for sl in range(s, s + d))
        if melhor is None or (custo, starts) < melhor:
            melhor = (custo, starts)
    if efetivo is not None and efetivo < 0:
        return None
    return melhor


def cenario_aleatorio(seed_):
    r = random.Random(seed_)
    mod = r.choice(["convencional", "branca"])
    eqs = [{"id": "geladeira", "potencia_w": 150, "categoria": "fixo"}]
    for i in range(r.randint(2, 4)):
        dur = r.randint(1, 5)
        ini = r.randint(0, 40)
        comp = dur - 1 if r.random() < 0.06 else dur + r.randint(0, 9)   # as vezes janela < duracao
        eqs.append({"id": f"t{i}", "potencia_w": r.choice([300, 900, 1000, 2000, 3500, 5500]),
                    "categoria": "flexivel", "duracao_min": 30 * dur,
                    "janela_ini_min": 30 * ini, "janela_fim_min": 30 * min(48, ini + max(comp, 1))})
    ids = [e["id"] for e in eqs if e["categoria"] != "fixo"]
    inc = [list(r.sample(ids, 2))] if r.random() < 0.3 else []
    return {"dia": r.choice(["util", "fim_semana"]), "modalidade": mod,
            "tarifa": {"convencional": 0.80,
                       "branca": {"fora_ponta": 0.65, "intermediario": 0.95, "ponta": 1.40}},
            "bandeira_adicional": r.choice([0, 0.01885, 0.04463]),
            "limite_potencia_w": r.choice([None, 3000, 4500, 6000, 8000]),
            "equipamentos": eqs, "incompativeis": inc}


@pytest.mark.parametrize("semente", range(24))
@pytest.mark.parametrize("motor", ["clpfd", "puro"])
def test_motor_confere_com_oraculo_independente(semente, motor):
    req = cenario_aleatorio(semente)
    esperado = oraculo(req)
    resp = executar({**req, "motor": motor}, timeout=120)
    if esperado is None:
        assert resp["status"] == "infactivel", resp
        return
    assert resp["status"] == "ok", resp
    custo, starts = esperado
    assert resp["custo_programavel_rs"] == pytest.approx(float(custo), abs=1e-9)
    ids = sorted(p["id"] for p in resp["programacao"])
    obtido = tuple(next(p for p in resp["programacao"] if p["id"] == i)["inicio_slot"] for i in ids)
    assert obtido == starts                     # inclusive o desempate lexicografico


def test_cenarios_aleatorios_cobrem_ok_e_infactivel():
    status = {executar({**cenario_aleatorio(s), "motor": "clpfd"})["status"] for s in range(24)}
    assert status == {"ok", "infactivel"}


# ================================================================ integracao basica
REF = {
    "dia": "util", "modalidade": "branca",
    "tarifa": {"branca": {"fora_ponta": 0.65, "intermediario": 0.95, "ponta": 1.40}},
    "limite_potencia_w": 7000,
    "equipamentos": [
        {"id": "geladeira", "potencia_w": 150, "categoria": "fixo"},
        {"id": "maquina_lavar", "potencia_w": 1000, "categoria": "flexivel", "duracao_min": 120,
         "janela_ini_min": 480, "janela_fim_min": 1320},
        {"id": "ar_condicionado", "potencia_w": 900, "categoria": "limitado", "duracao_min": 240,
         "janela_ini_min": 1080, "janela_fim_min": 1380},
        {"id": "chuveiro", "potencia_w": 5500, "categoria": "limitado", "duracao_min": 30,
         "janela_ini_min": 1140, "janela_fim_min": 1260},
    ],
}


def test_exemplo_de_referencia_via_python():
    r = executar(REF)
    assert r["status"] == "ok"
    assert {p["id"]: p["inicio"] for p in r["programacao"]} == {
        "ar_condicionado": "19:00", "chuveiro": "19:00", "maquina_lavar": "08:00"}
    assert r["custo_programavel_rs"] == pytest.approx(9.11)
    assert r["custo_interno"] == 18_220_000_000


def test_reprodutibilidade():
    assert executar(REF)["programacao"] == executar(REF)["programacao"]


def test_infactivel_traz_diagnostico():
    r = executar({**REF, "limite_potencia_w": 6000})
    assert r["status"] == "infactivel"
    assert sorted(x.split("(")[-1].rstrip(")") for x in r["conflito_minimal"]) == ["ar_condicionado", "chuveiro"]
    assert any("limite de potencia" in t for t in r["relaxamentos_que_resolvem"])


def test_erro_de_entrada():
    with pytest.raises(ErroEntrada):
        executar({**REF, "modalidade": "xpto"})
    with pytest.raises(ErroEntrada):
        executar({**REF, "equipamentos": [{"id": "x", "potencia_w": -5, "categoria": "flexivel"}]})


def test_swipl_ausente(monkeypatch):
    monkeypatch.setenv("SWIPL", "/nao/existe/swipl")
    prolog_service.limpar_cache()                 # o cache devolveria a resposta de antes
    with pytest.raises(ErroMotor):
        executar(REF)


def test_timeout_do_motor_puro_em_instancia_grande():
    eqs = [{"id": f"t{i}", "potencia_w": 500, "categoria": "flexivel", "duracao_min": 60,
            "janela_ini_min": 0, "janela_fim_min": 1440} for i in range(9)]
    req = {"motor": "puro", "dia": "util", "modalidade": "convencional",
           "tarifa": {"convencional": 0.8}, "equipamentos": eqs}
    with pytest.raises(ErroMotor, match="tempo limite"):
        executar(req, timeout=1)
    # o mesmo problema e resolvido instantaneamente pelo CLP(FD)
    assert executar({**req, "motor": "clpfd"}, timeout=30)["status"] == "ok"


def test_python_nao_contem_solver():
    proibidos = ("ortools", "pulp", "scipy", "itertools", "cvxpy", "z3", "constraint")
    for arq in (RAIZ / "python").rglob("*.py"):
        txt = arq.read_text(encoding="utf-8")
        for p in proibidos:
            assert f"import {p}" not in txt and f"from {p}" not in txt, f"{arq}: {p}"


# ============================================================== importadores de dados
def test_aneel_tarifas_filtra_e_normaliza():
    regs = aneel.ler_tarifas(FIX / "tarifas_exemplo_ILUSTRATIVO.csv",
                             unidade_preco="R$/MWh", distribuidora="EXEMPLO")
    por = {(r["modalidade"], r["posto"]): r for r in regs}
    assert len(regs) == 4                       # descarta B3, linha em R$/kW e baixa renda
    assert por[("convencional", "unico")]["preco_kwh"] == pytest.approx(0.80)
    assert por[("branca", "fora_ponta")]["preco_kwh"] == pytest.approx(0.65)
    assert por[("branca", "intermediario")]["preco_kwh"] == pytest.approx(0.95)
    assert por[("branca", "ponta")]["preco_kwh"] == pytest.approx(1.40)
    assert por[("branca", "ponta")]["te_kwh"] == pytest.approx(0.33)
    assert all(r["vigencia_ini"] == "2026-01-01" and r["vigencia_fim"] == "2026-12-31" for r in regs)


def test_aneel_unidade_e_obrigatoria_e_validada():
    with pytest.raises(ValueError):
        aneel.ler_tarifas(FIX / "tarifas_exemplo_ILUSTRATIVO.csv", unidade_preco="reais")
    with pytest.raises(TypeError):
        aneel.ler_tarifas(FIX / "tarifas_exemplo_ILUSTRATIVO.csv")      # sem unidade
    # a mesma coluna interpretada em outra unidade muda o numero: o parametro importa
    kwh = aneel.ler_tarifas(FIX / "tarifas_exemplo_ILUSTRATIVO.csv", unidade_preco="R$/kWh")
    assert kwh[0]["preco_kwh"] == pytest.approx(800.0)


def test_aneel_bandeiras():
    regs = aneel.ler_bandeiras(FIX / "bandeiras_exemplo_ILUSTRATIVO.csv", "R$/MWh")
    d = {r["competencia"]: (r["bandeira"], r["adicional_kwh"]) for r in regs}
    assert d["2026-10"] == ("verde", 0.0)
    assert d["2026-11"][0] == "amarela" and d["2026-11"][1] == pytest.approx(0.01885)
    assert d["2026-12"][0] == "vermelha_p1" and d["2026-12"][1] == pytest.approx(0.04463)


def test_aneel_csv_virgula_e_data_brasileira(tmp_path):
    f = tmp_path / "t.csv"
    f.write_text("SigAgente,DscSubGrupo,DscModalidadeTarifaria,DscSubClasse,NomPostoTarifario,"
                 "DscUnidadeTerciaria,VlrTUSD,VlrTE,DatInicioVigencia,DatFimVigencia\n"
                 'X,B1,Convencional,Residencial,Não se aplica,MWh,"480,50","320,25",01/01/2026,31/12/2026\n',
                 encoding="utf-8")
    [r] = aneel.ler_tarifas(f, "R$/MWh")
    assert r["preco_kwh"] == pytest.approx(0.80075) and r["vigencia_ini"] == "2026-01-01"


def test_inmetro_catalogo_e_potencia_media():
    regs = inmetro.ler_catalogo_csv(RAIZ / "datasets/catalogo_equipamentos.csv")
    gel = next(r for r in regs if r["tipo"] == "geladeira")
    assert gel["categoria"] == "fixo" and "PBE" in gel["fonte"]
    assert inmetro.potencia_de_referencia_w(gel) == pytest.approx(44 * 1000 / 720)
    assert inmetro.potencia_de_referencia_w(next(r for r in regs if r["tipo"] == "chuveiro")) == 5500


def test_inmetro_pbe_aliases_e_virgula_decimal(tmp_path):
    f = tmp_path / "pbe.csv"
    f.write_text("Marca;Modelo;Consumo (kWh/mês);Classe\n"
                 "ACME;GL-400;45,5;A\n"
                 "ACME;SEM-DADO;;B\n", encoding="utf-8")
    regs = inmetro.ler_pbe_csv(f, tipo="geladeira", categoria="fixo")
    assert len(regs) == 1                        # linha sem dado utilizavel e ignorada
    assert regs[0]["fabricante"] == "ACME" and regs[0]["consumo_kwh_mes"] == 45.5
    assert regs[0]["fonte"] == "INMETRO/PBE"


# ====================================================================== banco/cenario
@pytest.fixture()
def conn(tmp_path):
    c = store.conectar(str(tmp_path / "dados"))
    store.inicializar(c)
    seed.carregar_dados_base(c)
    return c


def test_tarifas_oficiais_carregadas_e_conferidas_com_o_site(conn):
    t = {(r["distribuidora"], r["modalidade"], r["posto"]): r for r in store.listar_tarifas(conn)}
    assert all("ANEEL" in r["fonte"] for r in t.values())
    # valores do site da CEEE-D (REH 3.619/2026) e da Equatorial PA (REH 3.608/2026)
    assert t[("CEEE-D", "convencional", "unico")]["preco_kwh"] == pytest.approx(1.00431)
    assert t[("CEEE-D", "branca", "ponta")]["preco_kwh"] == pytest.approx(1.97025)
    assert t[("CEEE-D", "branca", "intermediario")]["preco_kwh"] == pytest.approx(1.29645)
    assert t[("CEEE-D", "branca", "fora_ponta")]["preco_kwh"] == pytest.approx(0.84037)
    assert t[("EQUATORIAL PA", "convencional", "unico")]["preco_kwh"] == pytest.approx(1.04322)
    assert t[("EQUATORIAL PA", "branca", "ponta")]["preco_kwh"] == pytest.approx(2.18303)


def test_cenario_a_partir_do_banco_reproduz_o_exemplo(conn):
    rid = seed.criar_residencia_demo(conn)
    req, meta = cenario.montar_requisicao(conn, rid, "util", "2026-11", bandeira="amarela")
    assert req["modalidade"] == "branca" and req["limite_potencia_w"] == 8000
    assert req["tarifa"]["branca"] == pytest.approx({"fora_ponta": 0.84514, "intermediario": 1.41108, "ponta": 2.18303})
    assert req["tarifa"]["faixas"] == [{"posto": "intermediario", "ini_min": 840, "fim_min": 930},
                                       {"posto": "ponta", "ini_min": 930, "fim_min": 1080}]
    assert req["bandeira_adicional"] == pytest.approx(0.01885)
    assert any("aproximado" in a for a in meta["avisos"]) and any("arredondado" in a for a in meta["avisos"])
    r = executar(req)
    assert r["status"] == "ok" and r["economia"]["rs"] > 0
    # bandeira: so soma ao custo (kWh programaveis), nao muda horarios
    r0 = executar({**req, "bandeira_adicional": 0.0})
    assert [p["inicio"] for p in r["programacao"]] == [p["inicio"] for p in r0["programacao"]]
    assert r["custo_programavel_rs"] - r0["custo_programavel_rs"] == pytest.approx(
        r["consumo_programavel_kwh"] * 0.01885)


def test_vigencia_usa_hoje_no_mes_atual_e_fim_do_mes_nos_demais():
    from datetime import date
    assert cenario.data_de_referencia("2026-11") == (
        date.today().isoformat() if date.today().strftime("%Y-%m") == "2026-11" else "2026-11-30")
    assert cenario.data_de_referencia("2027-02") == "2027-02-28"


def test_vigencia_novembro_pega_tarifa_nova_da_ceee(conn):
    rid = store.criar_residencia(conn, "R", "CEEE-D", "convencional", None)
    req, _ = cenario.montar_requisicao(conn, rid, "util", "2026-12")          # apos 22/11/2026
    assert req["tarifa"]["convencional"] == pytest.approx(1.00431)


def test_quantidade_e_incompatibilidade_expandem(conn):
    rid = store.criar_residencia(conn, "R", "EQUATORIAL PA", "convencional", 6000)
    store.adicionar_uso(conn, rid, "ventilador", "Ventilador", 80, "limitado", 120, 480, 1320, quantidade=2)
    store.adicionar_uso(conn, rid, "tv", "TV", 100, "limitado", 120, 480, 1320)
    store.adicionar_incompatibilidade(conn, rid, "ventilador", "tv")
    req, _ = cenario.montar_requisicao(conn, rid, "util", "2026-11")
    assert [e["id"] for e in req["equipamentos"]] == ["ventilador_1", "ventilador_2", "tv"]
    assert sorted(map(tuple, req["incompativeis"])) == [("ventilador_1", "tv"), ("ventilador_2", "tv")]
    assert executar(req)["status"] == "ok"


def test_dados_ausentes(conn):
    rid = store.criar_residencia(conn, "R", "OUTRA", "branca", None)
    with pytest.raises(cenario.DadosAusentes):
        cenario.montar_requisicao(conn, rid, "util", "2026-11")
    rid2 = store.criar_residencia(conn, "R2", "EQUATORIAL PA", "convencional", None)
    with pytest.raises(cenario.DadosAusentes):
        cenario.montar_requisicao(conn, rid2, "util", "2030-01")       # muito alem da vigencia (>12 meses)
    with pytest.raises(cenario.DadosAusentes):
        cenario.montar_requisicao(conn, rid2, "util", "2026-11", bandeira="roxa")


def test_sem_bandeira_informada_gera_aviso(conn):
    rid = seed.criar_residencia_demo(conn)
    req, meta = cenario.montar_requisicao(conn, rid, "util", "2026-11")
    assert req["bandeira_adicional"] == 0 and any("nao informada" in a for a in meta["avisos"])


def test_avisa_duracao_nao_multipla_de_30(conn):
    rid = store.criar_residencia(conn, "R", "EQUATORIAL PA", "convencional", None)
    store.adicionar_uso(conn, rid, "chuv", "Chuveiro", 5500, "limitado", 20, 0, 1440)
    _, meta = cenario.montar_requisicao(conn, rid, "util", "2026-11")
    assert any("30 min" in a for a in meta["avisos"])


# ===================================================================== CLI
def test_cli_ponta_a_ponta(tmp_path, capsys):
    dbp = str(tmp_path / "dados")
    assert cli.main(["--dados", dbp, "init"]) == 0
    assert cli.main(["--dados", dbp, "planejar", "--mes", "2026-11"]) == 0
    saida = capsys.readouterr().out
    assert "Programacao otima" in saida and "Economia" in saida and "aproximado" in saida
    assert "kWh no dia por posto" in saida
    assert cli.main(["--dados", dbp, "planejar", "--mes", "2026-11", "--motor", "puro"]) == 0


def test_cli_erro_amigavel(tmp_path, capsys):
    dbp = str(tmp_path / "dados")
    cli.main(["--dados", dbp, "init"])
    assert cli.main(["--dados", dbp, "planejar", "--mes", "2030-01"]) == 1
    assert "Erro:" in capsys.readouterr().err


# ================================================== regressao: threads do Streamlit
def test_armazenamento_da_interface_funciona_em_threads_diferentes(tmp_path, monkeypatch):
    import threading
    from python.interface import app
    monkeypatch.setattr(app, "DADOS_DIR", str(tmp_path / "thr"))
    erros, n = [], []

    def usar():
        try:
            c = app.conexao()
            n.append(len(store.listar_residencias(c)))
        except Exception as e:              # noqa: BLE001
            erros.append(e)

    for _ in range(3):                      # cada "interacao" roda em uma thread nova
        t = threading.Thread(target=usar)
        t.start(); t.join()
    assert not erros, erros
    assert n == [1, 1, 1]


# ============================================================ armazenamento JSON
def test_json_gravacao_atomica_sem_temporarios(conn):
    store.criar_residencia(conn, "A")
    nomes = [p.name for p in conn.pasta.iterdir()]
    assert not any(n.endswith(".tmp") for n in nomes)
    assert {"catalogo.json", "tarifas.json", "residencias.json"} <= set(nomes)


def test_json_falha_na_gravacao_nao_corrompe_arquivo(conn, monkeypatch):
    rid = store.criar_residencia(conn, "A")
    antes = conn.caminho("residencias.json").read_bytes()
    monkeypatch.setattr(store.json, "dump", lambda *a, **k: (_ for _ in ()).throw(OSError("disco cheio")))
    with pytest.raises(OSError):
        store.atualizar_residencia(conn, rid, nome="B")
    monkeypatch.undo()
    assert conn.caminho("residencias.json").read_bytes() == antes
    assert not [p for p in conn.pasta.iterdir() if p.name.endswith(".tmp")]


def test_json_validacoes_que_o_sql_fazia(conn):
    rid = store.criar_residencia(conn, "A", "EXEMPLO")
    store.adicionar_uso(conn, rid, "x", "X", 100, "flexivel", 60, 0, 1440)
    with pytest.raises(store.ErroDados):                      # rotulo duplicado
        store.adicionar_uso(conn, rid, "x", "X", 100, "flexivel", 60, 0, 1440)
    with pytest.raises(store.ErroDados):                      # categoria invalida
        store.adicionar_uso(conn, rid, "y", "Y", 100, "turbo", 60, 0, 1440)
    with pytest.raises(store.ErroDados):                      # potencia nao positiva
        store.adicionar_uso(conn, rid, "z", "Z", 0, "flexivel", 60, 0, 1440)
    with pytest.raises(store.ErroDados):                      # quantidade
        store.adicionar_uso(conn, rid, "w", "W", 10, "flexivel", 60, 0, 1440, quantidade=0)
    with pytest.raises(store.ErroDados):
        store.criar_residencia(conn, "B", modalidade="xpto")
    with pytest.raises(store.ErroDados):
        store.atualizar_residencia(conn, rid, campo_inexistente=1)
    with pytest.raises(store.ErroDados):                      # residencia inexistente
        store.adicionar_uso(conn, 999, "k", "K", 10, "flexivel", 60, 0, 1440)


def test_json_unicidade_substitui_em_vez_de_duplicar(conn):
    n_cat = len(store.buscar_catalogo(conn))
    seed.carregar_dados_base(conn)                            # recarregar nao duplica
    assert len(store.buscar_catalogo(conn)) == n_cat
    assert len(store.listar_tarifas(conn)) == 8
    ids = [c["id"] for c in store.buscar_catalogo(conn)]
    assert len(set(ids)) == len(ids)


def test_json_tarifa_vigente_escolhe_a_mais_recente(conn):
    base = dict(distribuidora="D", subgrupo="B1", modalidade="convencional", posto="unico",
                te_kwh=0.1, tusd_kwh=0.1, fonte="teste")
    store.inserir_tarifas(conn, [
        {**base, "preco_kwh": 0.50, "vigencia_ini": "2025-01-01", "vigencia_fim": None},
        {**base, "preco_kwh": 0.60, "vigencia_ini": "2026-06-01", "vigencia_fim": None},
        {**base, "preco_kwh": 0.70, "vigencia_ini": "2024-01-01", "vigencia_fim": "2024-12-31"}])
    v = lambda d: store.tarifa_vigente(conn, "D", "B1", "convencional", "unico", d)
    assert v("2026-11-15")["preco_kwh"] == 0.60
    assert v("2025-12-15")["preco_kwh"] == 0.50
    assert v("2024-06-15")["preco_kwh"] == 0.70
    assert v("2023-06-15") is None


def test_json_arquivo_corrompido_da_erro_claro(conn):
    conn.caminho("residencias.json").write_text("{ nao e json", encoding="utf-8")
    with pytest.raises(store.ErroDados, match="residencias.json"):
        store.listar_residencias(conn)


def test_json_editavel_a_mao_e_acentos_preservados(conn):
    rid = store.criar_residencia(conn, "Residência São João", "EXEMPLO")
    txt = conn.caminho("residencias.json").read_text(encoding="utf-8")
    assert "Residência São João" in txt                       # sem \u00e9
    assert store.obter_residencia(conn, rid)["nome"] == "Residência São João"


def test_json_normaliza_inteiros(conn):
    rid = store.criar_residencia(conn, "A")
    store.adicionar_uso(conn, rid, "x", "X", 100, "flexivel", 120.0, 480.0, 1320.0, quantidade=2.0)
    u = store.listar_usos(conn, rid)[0]
    assert (u["duracao_min"], u["janela_ini_min"], u["quantidade"]) == (120, 480, 2)
    assert all(isinstance(u[k], int) for k in ("duracao_min", "janela_ini_min", "janela_fim_min"))
    with pytest.raises(store.ErroDados):
        store.adicionar_uso(conn, rid, "y", "Y", 100, "flexivel", 90.5, 0, 1440)


def test_localizar_swipl_usa_pastas_padrao_do_windows(tmp_path, monkeypatch):
    falso = tmp_path / "swipl.exe"
    falso.write_text("")
    monkeypatch.delenv("SWIPL", raising=False)
    monkeypatch.setenv("PATH", "")                            # nao esta no PATH
    monkeypatch.setattr(prolog_service, "_candidatos_windows", lambda: [tmp_path / "x", falso])
    assert prolog_service.localizar_swipl() == str(falso)
    monkeypatch.setattr(prolog_service, "_candidatos_windows", lambda: [])
    with pytest.raises(ErroMotor, match="Add swipl to the system PATH"):
        prolog_service.localizar_swipl()


def test_variavel_swipl_invalida_da_erro_claro(monkeypatch):
    monkeypatch.setenv("SWIPL", "/nao/existe/swipl")
    with pytest.raises(ErroMotor, match="aponta para"):
        prolog_service.localizar_swipl()


# ============================================== consumo por posto, mes e impacto
FAIXAS_PA = [{"posto": "intermediario", "ini_min": 840, "fim_min": 930},
             {"posto": "ponta", "ini_min": 930, "fim_min": 1080}]


def test_postos_vem_das_faixas_e_consumo_por_posto_fecha():
    req = {**REF, "tarifa": {**REF["tarifa"], "faixas": FAIXAS_PA}}
    r = executar(req)
    c = r["consumo_por_posto_kwh"]
    assert sum(c.values()) == pytest.approx(r["consumo_programavel_kwh"] + r["consumo_fixo_kwh"])
    # fixo (geladeira) atravessa o dia: 5 slots de ponta e 3 de intermediario a cada 30 min
    fixo_w = sum(e["potencia_w"] for e in req["equipamentos"] if e["categoria"] == "fixo")
    assert c["ponta"] >= fixo_w * 5 / 2000 - 1e-9 and c["intermediario"] >= fixo_w * 3 / 2000 - 1e-9


def test_faixas_sobrepostas_sao_rejeitadas():
    ruim = [{"posto": "ponta", "ini_min": 900, "fim_min": 1080},
            {"posto": "intermediario", "ini_min": 1000, "fim_min": 1100}]
    with pytest.raises(Exception):
        executar({**REF, "tarifa": {**REF["tarifa"], "faixas": ruim}})


def test_oraculo_com_faixas_concorda_com_os_dois_motores():
    req = {**REF, "tarifa": {**REF["tarifa"], "faixas": FAIXAS_PA}}
    custo, _ = oraculo(req)
    for motor in ("clpfd", "puro"):
        assert executar({**req, "motor": motor})["custo_programavel_rs"] == pytest.approx(float(custo))


def test_contar_dias():
    assert mensal.contar_dias("2026-11") == {"util": 21, "fim_semana": 9}
    assert mensal.contar_dias("2026-11", ("2026-11-20",)) == {"util": 20, "fim_semana": 10}


def test_custo_recalculado_em_python_bate_com_o_do_motor(conn):
    rid = seed.criar_residencia_demo(conn)
    req, _ = cenario.montar_requisicao(conn, rid, "util", "2026-11", bandeira="vermelha_p1")
    r = executar(req)
    assert mensal.custo_do_dia(req, r["consumo_por_posto_kwh"], req["bandeira_adicional"]) == pytest.approx(
        r["custo_total_rs"], rel=1e-6)


def test_estimar_mes_e_bandeiras(conn):
    rid = seed.criar_residencia_demo(conn)
    r = mensal.estimar_mes(conn, rid, "2026-11", "amarela")
    assert r["problemas"] == [] and r["dias"] == {"util": 21, "fim_semana": 9}
    assert sum(r["kwh_por_posto"].values()) == pytest.approx(r["kwh_total"])
    cb = r["custo_por_bandeira_rs"]
    assert cb["verde"] < cb["amarela"] < cb["vermelha_p1"] < cb["vermelha_p2"]
    assert cb["amarela"] - cb["verde"] == pytest.approx(r["kwh_total"] * 0.01885)
    assert r["custo_rs"] == cb["amarela"]


def test_impacto_de_novo_aparelho(conn):
    rid = seed.criar_residencia_demo(conn)
    tv = mensal.aparelho_extra("tv", "TV", 100, 240, janela_ini_min=19 * 60, janela_fim_min=23 * 60)
    r = mensal.impacto_novo_aparelho(conn, rid, "2026-11", tv, "verde")
    assert r["delta"]["kwh_total"] == pytest.approx(0.1 * 4 * 30)           # 100 W x 4 h x 30 dias
    assert r["delta"]["kwh_por_posto"]["fora_ponta"] == pytest.approx(12.0)  # fora da ponta (19-23h)
    d = r["delta"]["custo_por_bandeira_rs"]
    assert d["verde"] == pytest.approx(12.0 * 0.84514) and d["amarela"] > d["verde"]


def test_impacto_sem_solucao_nao_inventa_diferenca(conn):
    rid = seed.criar_residencia_demo(conn)
    ruim = mensal.aparelho_extra("ac", "AC", 1000, 480, janela_ini_min=20 * 60, janela_fim_min=22 * 60)
    r = mensal.impacto_novo_aparelho(conn, rid, "2026-11", ruim, "verde")
    assert r["delta"] is None and r["depois"]["problemas"]


def test_importador_real_confere_com_prints_do_site():
    regs = aneel.ler_tarifas(RAIZ / "datasets/tarifas_aneel_B1_residencial.csv", "R$/MWh")
    assert len(regs) == 8                       # 2 distribuidoras x (1 convencional + 3 postos)


# ============================================== auditoria independente dos calculos
def test_tarifas_do_csv_batem_com_os_documentos_da_distribuidora(conn):
    """Valores do PDF 'EQTL-PA Tabela Agencias' (REH 3.608/2026) e dos prints da CEEE-D (REH 3.619/2026)."""
    t = {(r["distribuidora"], r["modalidade"], r["posto"]): r["preco_kwh"] for r in store.listar_tarifas(conn)}
    esperado = {("EQUATORIAL PA", "convencional", "unico"): 1.04322, ("EQUATORIAL PA", "branca", "ponta"): 2.18303,
                ("EQUATORIAL PA", "branca", "intermediario"): 1.41108, ("EQUATORIAL PA", "branca", "fora_ponta"): 0.84514,
                ("CEEE-D", "convencional", "unico"): 1.00431, ("CEEE-D", "branca", "ponta"): 1.97025,
                ("CEEE-D", "branca", "intermediario"): 1.29645, ("CEEE-D", "branca", "fora_ponta"): 0.84037}
    for k, v in esperado.items():
        assert t[k] == pytest.approx(v, abs=1e-9), k


@pytest.mark.parametrize("bandeira", ["verde", "amarela", "vermelha_p1", "vermelha_p2"])
def test_mes_confere_com_calculo_independente(conn, bandeira):
    """Recalcula o mes com o oraculo (forca bruta, fracoes) e formulas simples, sem usar o motor nem mensal.py."""
    rid = seed.criar_residencia_demo(conn)
    r = mensal.estimar_mes(conn, rid, "2026-11", bandeira)
    dias = mensal.contar_dias("2026-11")
    custo = Fraction(0)
    kwh_total = Fraction(0)
    for tipo, n in dias.items():
        req, _ = cenario.montar_requisicao(conn, rid, tipo, "2026-11", bandeira=bandeira)
        prog, _o = oraculo(req)[0], None
        fixa_w = sum(_w(e["potencia_w"]) for e in req["equipamentos"] if e["categoria"] == "fixo")
        fixo = sum(Fraction(fixa_w, 1000) * Fraction(1, 2) * _preco_slot(req, s) for s in range(48))
        custo += n * (prog + fixo)
        ativos = [e for e in req["equipamentos"] if e["categoria"] != "fixo" and tipo in e["dias"]]
        kwh_dia = sum(Fraction(_w(e["potencia_w"]) * -(-e["duracao_min"] // 30), 2000) for e in ativos)
        kwh_total += n * (kwh_dia + Fraction(fixa_w * 24, 1000))
    assert r["custo_por_bandeira_rs"][bandeira] == pytest.approx(float(custo), abs=1e-6)
    assert r["kwh_total"] == pytest.approx(float(kwh_total), abs=1e-9)


def test_decomposicao_explicada_soma_o_custo_do_motor(conn):
    from python.services import explicar
    rid = seed.criar_residencia_demo(conn)
    req, _ = cenario.montar_requisicao(conn, rid, "util", "2026-11", bandeira="amarela")
    r = executar(req)
    for p in r["programacao"]:
        linhas = explicar.decompor_custo(req, p["inicio_slot"], p["duracao_slots"], p["potencia_w"])
        assert sum(x["rs"] for x in linhas) == pytest.approx(p["custo_rs"], abs=1e-6)
        assert sum(x["kwh"] for x in linhas) == pytest.approx(p["energia_kwh"], abs=1e-9)
    por_posto = explicar.kwh_programavel_por_posto(r["programacao"], req)
    assert sum(por_posto.values()) == pytest.approx(r["consumo_programavel_kwh"], abs=1e-9)


def test_resumo_em_texto_cita_cada_aparelho(conn):
    from python.services import explicar
    rid = seed.criar_residencia_demo(conn)
    req, _ = cenario.montar_requisicao(conn, rid, "util", "2026-11")
    r = executar(req)
    texto = " ".join(explicar.resumo_em_texto(r, req))
    assert all(p["nome"] in texto for p in r["programacao"])


def test_catalogo_traz_so_dados_usados_pelo_calculo(conn):
    cat = {c["tipo"]: c for c in store.buscar_catalogo(conn)}
    assert cat["geladeira"]["consumo_kwh_mes"] == 44.0 and cat["ar_condicionado"]["potencia_w"] == 1065
    # campos descritivos sem uso no calculo foram removidos do cadastro
    assert not ({"classe_eficiencia", "capacidade", "data_atualizacao"} & set(cat["geladeira"]))
    assert all("PBE" in c["fonte"] or "n\u00e3o consta" in c["fonte"].lower() or "estimativa" in c["fonte"].lower()
               or "pot\u00eancia t\u00edpica" in c["fonte"].lower() for c in cat.values())


# ----------------------------------------------------------- versao final (melhorias)
def test_fora_da_vigencia_usa_tarifa_proxima_com_aviso(conn):
    rid = seed.criar_residencia_demo(conn)
    req, meta = cenario.montar_requisicao(conn, rid, "util", "2026-08", bandeira="verde")
    assert any("fora da vigencia" in a for a in meta["avisos"])
    assert req["tarifa"]["branca"]["fora_ponta"] == 0.84514


def test_precos_sem_ruido_de_ponto_flutuante(conn):
    rid = seed.criar_residencia_demo(conn)
    req, _ = cenario.montar_requisicao(conn, rid, "util", "2026-11", bandeira="verde")
    for v in req["tarifa"]["branca"].values():
        assert v == round(v, 5)


def test_cache_devolve_copia_igual_sem_novo_subprocesso(monkeypatch):
    prolog_service.limpar_cache()
    a = executar(REF)
    monkeypatch.setenv("SWIPL", "/nao/existe/swipl")         # se chamasse o swipl, falharia
    b = executar(REF)
    assert a == b and a is not b


def test_estado_salvo_gera_o_mesmo_resultado():
    prolog_service.limpar_cache()
    com = executar(REF)
    prolog_service.limpar_cache()
    prolog_service._USAR_ESTADO = False
    try:
        sem = executar(REF)
    finally:
        prolog_service._USAR_ESTADO = True
    com.pop('estatisticas'); sem.pop('estatisticas')      # tempo/inferencias variam
    assert com == sem

