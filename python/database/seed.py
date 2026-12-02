"""Carga inicial: catalogo, tarifas/bandeiras de EXEMPLO e residencia de demonstracao."""
from __future__ import annotations

from pathlib import Path

from . import store
from ..data import aneel, inmetro
from ..data.inmetro import potencia_de_referencia_w

DATASETS = Path(__file__).resolve().parents[2] / "datasets"
FONTE_ANEEL = "ANEEL Dados Abertos - tarifas homologadas (Tarifa de Aplicacao, B1 residencial)"
FONTE_EXEMPLO = "ILUSTRATIVO - valores de exemplo (NAO oficiais)"


def carregar_dados_base(conn) -> dict:
    cat = inmetro.ler_catalogo_csv(DATASETS / "catalogo_equipamentos.csv")
    # remove itens genericos antigos que foram substituidos por dados reais do PBE
    novos = {(c["tipo"], c["fabricante"], c["modelo"]) for c in cat}
    with store._LOCK:
        antigo = conn.ler("catalogo.json", [])
        conn.gravar("catalogo.json", [c for c in antigo
                                      if c["fabricante"] != "GENERICO" or (c["tipo"], c["fabricante"], c["modelo"]) in novos])
    # Tarifas OFICIAIS (ANEEL Dados Abertos, Tarifa de Aplicacao, B1 residencial):
    # Equatorial PA (REH 3.608/2026) e CEEE-D (REH 3.619/2026).
    tar = aneel.ler_tarifas(DATASETS / "tarifas_aneel_B1_residencial.csv", unidade_preco="R$/MWh",
                            fonte=FONTE_ANEEL)
    return {"catalogo": store.inserir_catalogo(conn, cat),
            "tarifas": store.inserir_tarifas(conn, tar)}


def criar_residencia_demo(conn) -> int:
    """Exemplo de referencia da especificacao (secao 4), Tarifa Branca, limite 8 kW."""
    rid = store.criar_residencia(conn, "Residência de demonstração", distribuidora="EQUATORIAL PA",
                              modalidade="branca", limite_potencia_w=8000)
    por_tipo = {r["tipo"]: r for r in store.buscar_catalogo(conn)}   # um item por tipo (catalogo pequeno)
    ger = por_tipo["geladeira"]
    store.adicionar_uso(conn, rid, "geladeira", "Geladeira", round(potencia_de_referencia_w(dict(ger)), 1),
                     "fixo", catalogo_id=ger["id"])
    # (tipo, rotulo, nome, janela ini-fim em min, habitual em min)
    for tipo, rotulo, nome, ini, fim, hab in [
        ("maquina_lavar", "maquina_lavar", "Máquina de lavar", 8 * 60, 22 * 60, 16 * 60),
        ("ar_condicionado", "ar_condicionado", "Ar-condicionado", 15 * 60, 23 * 60, 16 * 60),
        ("chuveiro", "chuveiro", "Chuveiro elétrico", 16 * 60, 21 * 60, 17 * 60),
    ]:
        it = por_tipo[tipo]
        store.adicionar_uso(conn, rid, rotulo, nome, it["potencia_w"], it["categoria"],
                         duracao_min=it["duracao_tipica_min"], janela_ini_min=ini,
                         janela_fim_min=fim, habitual_inicio_min=hab, catalogo_id=it["id"])
    return rid


# ---------------------------------------------------------------- cenario de planejamento
# Valores ILUSTRATIVOS (nao sao tarifas oficiais): servem so para a primeira execucao.
TARIFA_BRANCA_ILUSTRATIVA = {"fora_ponta": 0.60, "intermediario": 0.95, "ponta": 1.45}
FAIXAS_ILUSTRATIVAS = [{"posto": "intermediario", "ini_min": 17 * 60, "fim_min": 18 * 60},
                       {"posto": "ponta", "ini_min": 18 * 60, "fim_min": 21 * 60},
                       {"posto": "intermediario", "ini_min": 21 * 60, "fim_min": 22 * 60}]


def garantir_cenario_planejamento(conn) -> int:
    """Id do cenario usado pela interface de planejamento; cria um de demonstracao se nao existir.
    Nao altera residencias antigas (cargas fixas, varios meses etc. ficam preservadas nos arquivos)."""
    for r in store.listar_residencias(conn):
        if r.get("cenario_planejamento"):
            return r["id"]
    rid = store.criar_residencia(conn, "Cenário de demonstração", modalidade="branca", limite_potencia_w=6000)
    store.atualizar_residencia(conn, rid, cenario_planejamento=True, tarifa_ilustrativa=True,
                               tarifa_branca=dict(TARIFA_BRANCA_ILUSTRATIVA), faixas=list(FAIXAS_ILUSTRATIVAS))
    # (rotulo, nome, potencia W, duracao min, janela ini h, janela fim h, habitual h:min)
    for rot, nome, w, dur, ini, fim, hab in [
        ("chuveiro", "Chuveiro elétrico", 5500, 30, 16 * 60, 22 * 60, 18 * 60),
        ("maquina_lavar", "Máquina de lavar", 1000, 90, 8 * 60, 22 * 60, 19 * 60),
        ("ferro", "Ferro de passar", 1200, 60, 9 * 60, 21 * 60, 19 * 60 + 30),
        ("ar_condicionado", "Ar-condicionado", 1100, 180, 15 * 60, 23 * 60, 18 * 60 + 30),
    ]:
        store.adicionar_uso(conn, rid, rot, nome, w, "flexivel", duracao_min=dur, janela_ini_min=ini,
                            janela_fim_min=fim, dias=("util",), habitual_inicio_min=hab)
    return rid
