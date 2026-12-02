"""Testes da reformulacao (cenario unico, Tarifa Branca configuravel, interface de 3 paginas).
Usam o motor Prolog real; o Prolog nao foi alterado."""
from pathlib import Path

import pytest

from python.database import seed, store
from python.interface import estilo
from python.services import cenario, explicar, prolog_service


RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture
def cx(tmp_path):
    conn = store.conectar(str(tmp_path / "dados"))
    store.inicializar(conn)
    rid = seed.garantir_cenario_planejamento(conn)
    return conn, rid


def otimizar(conn, rid):
    req, meta = cenario.montar_requisicao_cenario(conn, rid)
    prolog_service.limpar_cache()
    return req, prolog_service.executar(req)


# ------------------------------------------------------------------ dados
def test_cenario_padrao_e_idempotente_e_nao_mexe_em_residencias_antigas(tmp_path):
    conn = store.conectar(str(tmp_path / "d"))
    antigo = store.criar_residencia(conn, "Antiga", modalidade="convencional", limite_potencia_w=3000)
    r1 = seed.garantir_cenario_planejamento(conn)
    r2 = seed.garantir_cenario_planejamento(conn)
    assert r1 == r2 != antigo
    assert store.obter_residencia(conn, antigo)["modalidade"] == "convencional"
    assert len(store.listar_residencias(conn)) == 2


def test_cenario_inicial_e_marcado_como_ilustrativo(cx):
    conn, rid = cx
    req, meta = cenario.montar_requisicao_cenario(conn, rid)
    assert any("ILUSTRATIVAS" in a for a in meta["avisos"])
    assert req["modalidade"] == "branca" and req["dia"] == "util"
    assert all(e["categoria"] != "fixo" for e in req["equipamentos"])


def test_atualizar_uso_valida_e_persiste(cx):
    conn, rid = cx
    uid = store.listar_usos(conn, rid)[0]["id"]
    store.atualizar_uso(conn, uid, nome="Novo nome", potencia_w=900, habitual_inicio_min=None)
    u = next(u for u in store.listar_usos(conn, rid) if u["id"] == uid)
    assert (u["nome"], u["potencia_w"], u["habitual_inicio_min"]) == ("Novo nome", 900, None)
    with pytest.raises(store.ErroDados):
        store.atualizar_uso(conn, uid, potencia_w=0)
    with pytest.raises(store.ErroDados):
        store.atualizar_uso(conn, 9999, nome="x")
    with pytest.raises(store.ErroDados):
        store.atualizar_uso(conn, uid, categoria="fixo")


def test_horarios_dos_postos_ida_e_volta():
    fx = cenario.faixas_dos_horarios(1020, 1080, 1260, 1320)
    assert cenario.horarios_dos_postos(fx) == {"inter_ini": 1020, "ponta_ini": 1080, "ponta_fim": 1260, "inter_fim": 1320}
    assert [f["posto"] for f in cenario.faixas_dos_horarios(1080, 1080, 1260, 1260)] == ["ponta"]   # sem intermediario
    with pytest.raises(ValueError):
        cenario.faixas_dos_horarios(1100, 1080, 1260, 1320)


def test_validacao_de_dados_antes_do_motor(cx):
    conn, rid = cx
    assert cenario.validar_cenario(conn, rid) == []
    store.atualizar_residencia(conn, rid, tarifa_branca={"fora_ponta": 0, "intermediario": 1, "ponta": 2})
    assert any("preço" in m for _, m in cenario.validar_cenario(conn, rid))
    store.atualizar_residencia(conn, rid, tarifa_branca={"fora_ponta": 1, "intermediario": 1, "ponta": 2},
                               faixas=[{"posto": "ponta", "ini_min": 600, "fim_min": 900},
                                       {"posto": "intermediario", "ini_min": 800, "fim_min": 1000}])
    assert any("sobrepor" in m for _, m in cenario.validar_cenario(conn, rid))
    for u in store.listar_usos(conn, rid):
        store.remover_uso(conn, u["id"])
    assert cenario.validar_cenario(conn, rid)[0][0] == "equipamentos"


# ------------------------------------------------------------------ cenarios com o motor real
def test_cenario_viavel_resultado_vem_do_prolog(cx):
    conn, rid = cx
    req, r = otimizar(conn, rid)
    assert r["status"] == "ok"
    assert len(r["programacao"]) == 4
    assert r["economia"]["rs"] > 0 and r["custo_programavel_rs"] < r["habitual"]["custo_programavel_rs"]
    curva = explicar.curva_potencia(r["programacao"])
    assert max(curva) <= req["limite_potencia_w"]
    # o custo exibido na soma da tabela confere com o total do motor
    assert sum(p["custo_rs"] for p in r["programacao"]) == pytest.approx(r["custo_programavel_rs"], abs=1e-6)


def test_alterar_limite_muda_o_resultado(cx):
    conn, rid = cx
    _, folgado = otimizar(conn, rid)
    store.atualizar_residencia(conn, rid, limite_potencia_w=5500)
    _, apertado = otimizar(conn, rid)
    assert apertado["status"] == "ok"
    assert apertado["custo_programavel_rs"] >= folgado["custo_programavel_rs"] - 1e-9
    assert max(explicar.curva_potencia(apertado["programacao"])) <= 5500


def test_precos_e_horarios_editados_chegam_ao_motor(cx):
    conn, rid = cx
    store.atualizar_residencia(conn, rid, tarifa_branca={"fora_ponta": 0.5, "intermediario": 0.7, "ponta": 3.0},
                               faixas=cenario.faixas_dos_horarios(960, 1020, 1200, 1260), tarifa_ilustrativa=False)
    req, r = otimizar(conn, rid)
    assert req["tarifa"]["branca"] == {"fora_ponta": 0.5, "intermediario": 0.7, "ponta": 3.0}
    assert {f["posto"]: (f["ini_min"], f["fim_min"]) for f in req["tarifa"]["faixas"] if f["posto"] == "ponta"}["ponta"] == (1020, 1200)
    assert r["status"] == "ok"


def test_cenario_sem_solucao_traz_diagnostico_do_prolog(cx):
    conn, rid = cx
    store.atualizar_residencia(conn, rid, limite_potencia_w=1000)          # chuveiro de 5500 W nunca cabe
    _, r = otimizar(conn, rid)
    assert r["status"] == "infactivel"
    assert r["causas_diretas"] and r["conflito_minimal"]


def test_habitual_invalido_nao_gera_economia_e_aparece_nas_explicacoes(cx):
    conn, rid = cx
    uid = {u["rotulo"]: u["id"] for u in store.listar_usos(conn, rid)}
    store.atualizar_uso(conn, uid["ar_condicionado"], habitual_inicio_min=18 * 60)   # 5500 + 1100 W > 6000 W as 18:00
    req, r = otimizar(conn, rid)
    assert r["status"] == "ok" and r["habitual"]["valida"] is False
    assert r["economia"]["rs"] is None
    textos = [i["texto"] for i in explicar.explicar_resultado(r, req)]
    assert any("habitual viola" in t for t in textos)
    assert any("Limite de potência respeitado" in t for t in textos)


def test_habitual_apos_meia_noite_nao_gera_comparacao_de_custo(cx):
    conn, rid = cx
    for u in store.listar_usos(conn, rid):
        store.remover_uso(conn, u["id"])
    store.adicionar_uso(conn, rid, "ar", "Ar-condicionado", 1000, "flexivel", duracao_min=240, janela_ini_min=900,
                        janela_fim_min=1440, dias=("util",), habitual_inicio_min=23 * 60)
    req, r = otimizar(conn, rid)
    assert r["status"] == "ok" and r["habitual"]["valida"] is False and r["habitual"]["custo_programavel_rs"] is None
    textos = " ".join(i["texto"] for i in explicar.explicar_resultado(r, req))
    assert "ultrapassa a meia-noite" in textos and "custo do aparelho cai" not in textos


def test_sem_habitual_completo_nao_inventa_economia(cx):
    conn, rid = cx
    store.atualizar_uso(conn, store.listar_usos(conn, rid)[0]["id"], habitual_inicio_min=None)
    _, r = otimizar(conn, rid)
    assert r["habitual"] is None and r["status"] == "ok"


def test_equipamento_acima_de_janela_curta_e_infactivel(cx):
    conn, rid = cx
    store.adicionar_uso(conn, rid, "forno", "Forno", 2000, "flexivel", duracao_min=240,
                        janela_ini_min=600, janela_fim_min=660, dias=("util",))
    _, r = otimizar(conn, rid)
    assert r["status"] == "infactivel"


def test_curva_e_picos():
    prog = [{"inicio_slot": 2, "duracao_slots": 2, "potencia_w": 1000}, {"inicio_slot": 3, "duracao_slots": 2, "potencia_w": 500}]
    c = explicar.curva_potencia(prog)
    assert c[2:5] == [1000, 1500, 500] and explicar.picos(c) == (1500, "01:30–02:00")


# ------------------------------------------------------------------ comunicacao com o Prolog
def test_swipl_ausente_vira_erro_tratavel(cx, monkeypatch):
    conn, rid = cx
    req, _ = cenario.montar_requisicao_cenario(conn, rid)
    monkeypatch.setenv("SWIPL", "/nao/existe/swipl")
    prolog_service.limpar_cache()
    with pytest.raises(prolog_service.ErroMotor):
        prolog_service.executar(req)
    prolog_service.limpar_cache()


def test_motor_rejeita_dados_invalidos_com_erro_de_entrada(cx):
    conn, rid = cx
    req, _ = cenario.montar_requisicao_cenario(conn, rid)
    req["equipamentos"][0]["potencia_w"] = -5
    prolog_service.limpar_cache()
    with pytest.raises(prolog_service.ErroEntrada):
        prolog_service.executar(req)


# ------------------------------------------------------------------ interface (AppTest)
def _app(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("ENERGIA_DADOS", str(tmp_path / "ui"))
    at = AppTest.from_file(str(RAIZ / "python" / "interface" / "app.py"), default_timeout=60)
    return at.run()


def test_interface_abre_sem_excecao_e_sem_resultado_inventado(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch)
    assert not at.exception
    corpo = " ".join(m.value for m in at.markdown)
    assert "Planejamento Energético" in corpo and "Ainda não há programação" in corpo
    assert "R$ 6,57" not in corpo and "plano" not in at.session_state


def test_interface_otimiza_e_exibe_o_retorno_real_do_motor(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch)
    next(b for b in at.button if b.label == "Otimizar horários").click()
    at.run()
    assert not at.exception
    plano = at.session_state["plano"]
    r = plano["resp"]
    assert r["status"] == "ok"
    corpo = " ".join(m.value for m in at.markdown)
    assert estilo.rs(r["custo_programavel_rs"]) in corpo
    assert estilo.rs(r["economia"]["rs"]) in corpo
    for p in r["programacao"]:
        assert p["inicio"] in corpo and p["nome"] in corpo
    assert "Resumo financeiro" in corpo and "Por que esse plano" in corpo


def test_interface_mostra_erro_de_dados_sem_chamar_o_prolog(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch)
    conn = store.conectar(str(tmp_path / "ui"))
    rid = seed.garantir_cenario_planejamento(conn)
    for u in store.listar_usos(conn, rid):
        store.remover_uso(conn, u["id"])
    at.run()
    next(b for b in at.button if b.label == "Otimizar horários").click()
    at.run()
    assert "plano" not in at.session_state and at.session_state["falha"]["tipo"] == "dados"


def test_interface_trata_falta_do_swipl(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch)
    monkeypatch.setenv("SWIPL", "/nao/existe/swipl")
    prolog_service.limpar_cache()
    next(b for b in at.button if b.label == "Otimizar horários").click()
    at.run()
    assert not at.exception and at.session_state["falha"]["tipo"] == "motor"
    prolog_service.limpar_cache()


def test_interface_sem_solucao(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch)
    conn = store.conectar(str(tmp_path / "ui"))
    store.atualizar_residencia(conn, seed.garantir_cenario_planejamento(conn), limite_potencia_w=1000)
    at.run()
    next(b for b in at.button if b.label == "Otimizar horários").click()
    at.run()
    assert not at.exception and at.session_state["plano"]["resp"]["status"] == "infactivel"
    assert "Sem programação possível" in " ".join(m.value for m in at.markdown)


def test_menu_so_tem_tres_itens_do_escopo_final():
    src = (RAIZ / "python" / "interface" / "app.py").read_text(encoding="utf-8")
    for fora in ("Consumo mensal", "Comparar tarifas", "Catálogo", "Histórico"):
        assert f'title="{fora}"' not in src
    assert src.count("st.Page(") == 3


def test_aviso_de_resultado_desatualizado_aparece_uma_vez_e_um_clique_basta(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch)
    next(b for b in at.button if b.label == "Otimizar horários").click()
    at.run()
    conn = store.conectar(str(tmp_path / "ui"))
    res = next(r for r in store.listar_residencias(conn) if r.get("cenario_planejamento"))
    uso = store.listar_usos(conn, res["id"])[0]
    store.atualizar_uso(conn, uso["id"], potencia_w=uso["potencia_w"] + 100)       # muda o cenario
    at.run()
    aviso = lambda: sum("mudaram depois da última otimização" in m.value or "versão anterior" in m.value for m in at.markdown)
    assert aviso() == 1                                                          # uma mensagem, nao duas
    next(b for b in at.button if b.label == "Otimizar horários").click()
    at.run()
    assert not at.exception and aviso() == 0                                     # um clique atualiza tudo
