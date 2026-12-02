"""Monta a requisicao JSON do motor a partir dos dados JSON (preparo de dados, sem decisao)."""
from __future__ import annotations

import calendar
from datetime import date

from ..database import store
from ..data import bandeiras as bdata, postos as pdata
from ..data.inmetro import potencia_de_referencia_w

SUBGRUPO = "B1"


class DadosAusentes(ValueError):
    """Faltam tarifas/dados nos arquivos JSON para montar o cenario."""


def _ids(rotulo: str, quantidade: int) -> list[str]:
    return [rotulo] if quantidade == 1 else [f"{rotulo}_{i}" for i in range(1, quantidade + 1)]


def data_de_referencia(mes_ref: str) -> str:
    """Data usada para escolher a tarifa vigente: hoje, se o mes e o atual; senao o ultimo dia do mes."""
    hoje = date.today()
    if mes_ref == hoje.strftime("%Y-%m"):
        return hoje.isoformat()
    a, m = map(int, mes_ref.split("-"))
    return date(a, m, calendar.monthrange(a, m)[1]).isoformat()


def _tarifa(conn, res, modalidade, posto, data_ref, mes_ref, meta):
    """Tarifa vigente; se o mes estiver fora da vigencia, usa a mais proxima (ate 12 meses) com aviso."""
    t = store.tarifa_vigente(conn, res["distribuidora"], SUBGRUPO, modalidade, posto, data_ref)
    if t is not None:
        return t
    t, dias = store.tarifa_proxima(conn, res["distribuidora"], SUBGRUPO, modalidade, posto, data_ref)
    if t is None:
        raise DadosAusentes(f"sem tarifa {modalidade} ({posto}) vigente em {mes_ref} para {res['distribuidora']}")
    aviso = (f"Mes {mes_ref} fora da vigencia das tarifas ({t['vigencia_ini']} a {t['vigencia_fim']}); "
             f"usada a tarifa mais proxima como aproximacao.")
    if aviso not in meta["avisos"]:
        meta["avisos"].append(aviso)
    return t


def _preco(t) -> float:
    return round(t["preco_kwh"], 5)           # evita ruido de ponto flutuante (TE + TUSD)


def _equipamentos(conn, residencia_id: int, meta: dict):
    """Equipamentos no formato do motor (um por unidade) + mapa rotulo -> ids; avisos em `meta`."""
    equipamentos, mapa = [], {}
    for u in store.listar_usos(conn, residencia_id):
        ids = _ids(u["rotulo"], u["quantidade"])
        mapa[u["rotulo"]] = ids
        for i in ids:
            e = {"id": i, "nome": u["nome"] if len(ids) == 1 else f"{u['nome']} ({i})",
                 "potencia_w": u["potencia_w"], "categoria": u["categoria"]}
            if u["categoria"] != "fixo":
                if u["duracao_min"] is None:
                    raise DadosAusentes(f"{u['rotulo']}: duracao nao informada")
                e.update(duracao_min=u["duracao_min"],
                         janela_ini_min=u["janela_ini_min"] if u["janela_ini_min"] is not None else 0,
                         janela_fim_min=u["janela_fim_min"] if u["janela_fim_min"] is not None else 1440,
                         dias=u["dias"].split(","))
                if u["habitual_inicio_min"] is not None:
                    e["habitual_inicio_min"] = u["habitual_inicio_min"]
            equipamentos.append(e)
        w_motor = int(u["potencia_w"] + 0.5)          # mesmo arredondamento do Prolog (round/1)
        if u["potencia_w"] != w_motor:
            meta["avisos"].append(f"{u['rotulo']}: {u['potencia_w']} W arredondado para {w_motor} W no motor.")
        if u["categoria"] != "fixo" and u["duracao_min"] % 30:
            meta["avisos"].append(f"{u['rotulo']}: duracao de {u['duracao_min']} min contada como "
                                  f"{-(-u['duracao_min'] // 30) * 30} min (slots de 30 min; custo/energia arredondados para cima).")
    return equipamentos, mapa


def montar_requisicao(conn, residencia_id: int, dia: str = "util", mes_ref: str | None = None,
                      motor: str = "clpfd", modalidade: str | None = None,
                      bandeira: str | None = None):
    """Retorna (requisicao, meta). `meta` traz fontes e avisos para exibicao."""
    res = store.obter_residencia(conn, residencia_id)
    if res is None:
        raise DadosAusentes(f"residencia {residencia_id} nao encontrada")
    mes_ref = mes_ref or date.today().strftime("%Y-%m")
    data_ref = data_de_referencia(mes_ref)
    mod = modalidade or res["modalidade"]
    meta = {"avisos": [], "fontes": []}

    if not res["distribuidora"]:
        raise DadosAusentes("residencia sem distribuidora definida")

    tarifa: dict = {}
    if mod == "convencional":
        t = _tarifa(conn, res, "convencional", "unico", data_ref, mes_ref, meta)
        tarifa["convencional"] = _preco(t)
        meta["fontes"].append(f"{t['fonte']} (vigencia {t['vigencia_ini']} a {t['vigencia_fim']})")
    else:
        postos = {}
        for posto in ("fora_ponta", "intermediario", "ponta"):
            t = _tarifa(conn, res, "branca", posto, data_ref, mes_ref, meta)
            postos[posto] = _preco(t)
            fonte = f"{t['fonte']} (vigencia {t['vigencia_ini']} a {t['vigencia_fim']})"
            if fonte not in meta["fontes"]:
                meta["fontes"].append(fonte)
        tarifa["branca"] = postos
        tarifa["faixas"], origem = pdata.faixas_de(res["distribuidora"], res.get("faixas"))
        meta["fontes"].append(f"Horarios de ponta: {origem}")
        if "aproximado" in origem or "confirme" in origem:
            meta["avisos"].append(f"Horarios de ponta/intermediario: {origem}.")

    if bandeira is not None:
        if bandeira not in bdata.ADICIONAL_KWH:
            raise DadosAusentes(f"bandeira invalida: {bandeira} (use {sorted(bdata.ADICIONAL_KWH)})")
        adicional = bdata.ADICIONAL_KWH[bandeira]
        meta["fontes"].append(f"Bandeira {bandeira}: {bdata.FONTE}")
    else:
        b = store.bandeira_do_mes(conn, mes_ref)
        if b is None:
            adicional = 0.0
            meta["avisos"].append(f"Bandeira de {mes_ref} nao informada: adicional considerado 0 (verde).")
        else:
            adicional = b["adicional_kwh"]
            meta["fontes"].append(f"Bandeira {b['bandeira']} em {mes_ref}: {b['fonte']}")
    for f in meta["fontes"]:
        if "ILUSTRATIVO" in f.upper():
            meta["avisos"].append("Dados tarifarios ILUSTRATIVOS: substitua pelos valores oficiais da ANEEL.")
            break

    equipamentos, mapa = _equipamentos(conn, residencia_id, meta)

    incompat = []
    for r in store.listar_incompatibilidades(conn, residencia_id):
        for a in mapa.get(r["rotulo_a"], []):
            for bb in mapa.get(r["rotulo_b"], []):
                incompat.append([a, bb])

    req = {"motor": motor, "dia": dia, "modalidade": mod, "tarifa": tarifa,
           "bandeira_adicional": adicional,
           "limite_potencia_w": res["limite_potencia_w"],
           "equipamentos": equipamentos, "incompativeis": incompat}
    return req, meta


def uso_a_partir_do_catalogo(item, **sobrescritas) -> dict:
    """Valores padrao de um item do catalogo para preencher um uso residencial."""
    base = {
        "nome": item["modelo"], "categoria": item["categoria"],
        "potencia_w": round(potencia_de_referencia_w(dict(item)), 1),
        "duracao_min": item["duracao_tipica_min"], "catalogo_id": item["id"],
    }
    base.update(sobrescritas)
    return base


# ------------------------------------------------------------------ cenario de planejamento
def tarifa_e_faixas_do_cenario(res: dict) -> tuple[dict, list[dict], bool]:
    """(precos Tarifa Branca, faixas, ilustrativo?) do cenario, com os padroes ilustrativos como reserva."""
    from ..database import seed
    precos = res.get("tarifa_branca") or seed.TARIFA_BRANCA_ILUSTRATIVA
    faixas = res.get("faixas") or seed.FAIXAS_ILUSTRATIVAS
    faixas = [f if isinstance(f, dict) else {"posto": f[0], "ini_min": f[1], "fim_min": f[2]} for f in faixas]
    return dict(precos), faixas, bool(res.get("tarifa_ilustrativa", not res.get("tarifa_branca")))


def validar_cenario(conn, residencia_id: int) -> list[tuple[str, str]]:
    """Validacao de DADOS (formato e faixas de valores) antes de chamar o motor. Nao decide nada sobre
    viabilidade: ausencia de solucao e diagnosticada pelo Prolog.
    Devolve [(area, mensagem)], area in {"equipamentos", "configuracoes"}."""
    res = store.obter_residencia(conn, residencia_id)
    if res is None:
        return [("configuracoes", f"Cenário {residencia_id} não encontrado.")]
    erros: list[tuple[str, str]] = []
    usos = [u for u in store.listar_usos(conn, residencia_id) if u["categoria"] != "fixo"]
    if not usos:
        erros.append(("equipamentos", "Cadastre ao menos um equipamento antes de otimizar."))
    for u in usos:
        n = u["nome"]
        if not u["potencia_w"] or u["potencia_w"] <= 0:
            erros.append(("equipamentos", f"{n}: a potência deve ser maior que zero."))
        if not u["duracao_min"] or u["duracao_min"] <= 0:
            erros.append(("equipamentos", f"{n}: informe a duração."))
        ini, fim = u["janela_ini_min"], u["janela_fim_min"]
        if ini is None or fim is None or not (0 <= ini < fim <= 1440):
            erros.append(("equipamentos", f"{n}: a janela permitida é inválida (o início deve ser anterior ao fim)."))
    lim = res.get("limite_potencia_w")
    if not lim or lim <= 0:
        erros.append(("configuracoes", "Defina o limite máximo de potência em Configurações."))
    precos, faixas, _ = tarifa_e_faixas_do_cenario(res)
    for posto in ("fora_ponta", "intermediario", "ponta"):
        if not precos.get(posto) or precos[posto] <= 0:
            erros.append(("configuracoes", f"O preço do posto {posto.replace('_', ' ')} deve ser maior que zero."))
    ordenadas = sorted(faixas, key=lambda f: f["ini_min"])
    for f in ordenadas:
        if not (0 <= f["ini_min"] < f["fim_min"] <= 1440):
            erros.append(("configuracoes", "Há um horário de posto tarifário inválido."))
    for a, b in zip(ordenadas, ordenadas[1:]):
        if b["ini_min"] < a["fim_min"]:
            erros.append(("configuracoes", "Os horários dos postos tarifários não podem se sobrepor."))
    return erros


def horarios_dos_postos(faixas: list[dict]) -> dict:
    """Faixas do motor -> {inter_ini, ponta_ini, ponta_fim, inter_fim} (minutos), para o formulario.
    Intermediario = trecho antes da ponta + trecho depois dela; o restante e fora de ponta."""
    ponta = next((f for f in faixas if f["posto"] == "ponta"), None)
    if ponta is None:
        return {}
    ini = next((f["ini_min"] for f in faixas if f["posto"] == "intermediario" and f["fim_min"] == ponta["ini_min"]),
               ponta["ini_min"])
    fim = next((f["fim_min"] for f in faixas if f["posto"] == "intermediario" and f["ini_min"] == ponta["fim_min"]),
               ponta["fim_min"])
    return {"inter_ini": ini, "ponta_ini": ponta["ini_min"], "ponta_fim": ponta["fim_min"], "inter_fim": fim}


def faixas_dos_horarios(inter_ini: int, ponta_ini: int, ponta_fim: int, inter_fim: int) -> list[dict]:
    """Inverso de `horarios_dos_postos`; trechos de tamanho zero nao viram faixa."""
    if not (0 <= inter_ini <= ponta_ini < ponta_fim <= inter_fim <= 1440):
        raise ValueError("use: início do intermediário ≤ início da ponta < fim da ponta ≤ fim do intermediário")
    fx = []
    if inter_ini < ponta_ini:
        fx.append({"posto": "intermediario", "ini_min": inter_ini, "fim_min": ponta_ini})
    fx.append({"posto": "ponta", "ini_min": ponta_ini, "fim_min": ponta_fim})
    if ponta_fim < inter_fim:
        fx.append({"posto": "intermediario", "ini_min": ponta_fim, "fim_min": inter_fim})
    return fx


def montar_requisicao_cenario(conn, residencia_id: int):
    """Requisicao do motor para o cenario de planejamento: dia util, Tarifa Branca com precos e
    horarios definidos pelo usuario, sem bandeira. So prepara dados; a decisao e do Prolog."""
    res = store.obter_residencia(conn, residencia_id)
    if res is None:
        raise DadosAusentes(f"cenario {residencia_id} nao encontrado")
    precos, faixas, ilustrativo = tarifa_e_faixas_do_cenario(res)
    meta = {"avisos": [], "fontes": []}
    if ilustrativo:
        meta["avisos"].append("Tarifas ILUSTRATIVAS (não oficiais): ajuste em Configurações para a sua distribuidora.")
    equipamentos, mapa = _equipamentos(conn, residencia_id, meta)
    incompat = [[a, b] for r in store.listar_incompatibilidades(conn, residencia_id)
                for a in mapa.get(r["rotulo_a"], []) for b in mapa.get(r["rotulo_b"], [])]
    req = {"motor": "clpfd", "dia": "util", "modalidade": "branca",
           "tarifa": {"branca": {k: round(precos[k], 5) for k in ("fora_ponta", "intermediario", "ponta")},
                      "faixas": faixas},
           "bandeira_adicional": 0.0, "limite_potencia_w": res["limite_potencia_w"],
           "equipamentos": equipamentos, "incompativeis": incompat}
    return req, meta
