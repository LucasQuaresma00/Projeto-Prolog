"""Explicacoes legiveis dos resultados (apresentacao; nao decide nada).

Reconstroi, a partir do cenario enviado ao motor e da resposta dele, de onde vem cada
numero: kWh = P(W) x tempo / 1000 e R$ = kWh x (tarifa do posto + bandeira).
"""
from __future__ import annotations

POSTO_NOME = {"ponta": "ponta", "intermediario": "intermediário", "fora_ponta": "fora ponta"}


def posto_do_slot(req: dict, slot: int) -> str:
    """Posto tarifario de um intervalo de 30 min (mesma regra do motor: faixas so em dia util)."""
    if req["modalidade"] == "convencional" or req["dia"] != "util":
        return "fora_ponta"
    for f in req["tarifa"].get("faixas", []):
        if f["ini_min"] // 30 <= slot < f["fim_min"] // 30:
            return f["posto"]
    return "fora_ponta"


def preco_do_posto(req: dict, posto: str) -> float:
    t = req["tarifa"]
    base = t["convencional"] if req["modalidade"] == "convencional" else t["branca"][posto]
    return base + req.get("bandeira_adicional", 0.0)


def decompor_custo(req: dict, ini_slot: int, dur_slots: int, potencia_w: float) -> list[dict]:
    """Uma linha por posto atravessado: kWh, preco (tarifa+bandeira) e R$."""
    por_posto: dict[str, int] = {}
    for s in range(ini_slot, ini_slot + dur_slots):
        p = posto_do_slot(req, s)
        por_posto[p] = por_posto.get(p, 0) + 1
    linhas = []
    for posto, n in por_posto.items():
        kwh = potencia_w * n / 2000.0
        preco = preco_do_posto(req, posto)
        linhas.append({"posto": posto, "intervalos": n, "kwh": kwh, "preco_kwh": preco, "rs": kwh * preco})
    return linhas


def kwh_programavel_na_ponta(resp: dict, req: dict) -> float:
    return sum(l["kwh"] for p in resp["programacao"]
               for l in decompor_custo(req, p["inicio_slot"], p["duracao_slots"], p["potencia_w"])
               if l["posto"] == "ponta")


def _br(x):
    return f"{x:.2f}".replace(".", ",")


def resumo_em_texto(resp: dict, req: dict) -> list[str]:
    """Frases curtas para quem nao conhece o assunto."""
    out = []
    for p in resp["programacao"]:
        postos = []
        for l in decompor_custo(req, p["inicio_slot"], p["duracao_slots"], p["potencia_w"]):
            postos.append(POSTO_NOME[l["posto"]])
        onde = "preço único" if req["modalidade"] == "convencional" else " e ".join(postos)
        out.append(f"Ligar **{p['nome']}** das {p['inicio']} às {p['fim']} ({onde}).")
    hab = resp.get("habitual")
    eco = resp.get("economia")
    if req["modalidade"] == "branca" and req["dia"] == "util":
        na_ponta = kwh_programavel_na_ponta(resp, req)
        out.append("Nenhum aparelho programável fica no horário de ponta." if na_ponta < 1e-9 else
                   f"{na_ponta:.2f} kWh dos aparelhos programáveis ainda ficam na ponta "
                   "(por causa de janela ou limite de potência).")
    if hab and eco and eco.get("rs") is not None and eco["rs"] > 0:
        out.append(f"No horário habitual o custo seria R$ {_br(hab['custo_programavel_rs'])}; "
                   f"neste plano é R$ {_br(resp['custo_programavel_rs'])}.")
    elif req["modalidade"] == "convencional":
        out.append("Na tarifa convencional o preço é o mesmo o dia todo; o horário não muda o custo.")
    return out


def kwh_programavel_por_posto(programacao: list[dict], req: dict) -> dict:
    """kWh dos aparelhos programaveis em cada posto, para uma programacao (otima ou habitual)."""
    out = {"ponta": 0.0, "intermediario": 0.0, "fora_ponta": 0.0}
    for p in programacao:
        for l in decompor_custo(req, p["inicio_slot"], p["duracao_slots"], p["potencia_w"]):
            out[l["posto"]] += l["kwh"]
    return out


# ------------------------------------------------------------ apresentacao do planejamento
def curva_potencia(programacao: list[dict], n_slots: int = 48) -> list[int]:
    """Potencia simultanea (W) em cada intervalo de 30 min, somando os equipamentos ligados.
    Somente apresentacao: a programacao ja veio decidida do motor."""
    curva = [0] * n_slots
    for p in programacao:
        for s in range(p["inicio_slot"], min(p["inicio_slot"] + p["duracao_slots"], n_slots)):
            curva[s] += int(round(p["potencia_w"]))
    return curva


def _hhmm(slot: int) -> str:
    return f"{slot // 2:02d}:{(slot % 2) * 30:02d}"


def picos(curva: list[int]) -> tuple[int, str]:
    """(potencia maxima, texto do(s) intervalo(s) em que ocorre, ex.: '18:00–19:00')."""
    pico = max(curva) if curva else 0
    if pico == 0:
        return 0, "—"
    trechos, ini = [], None
    for s, w in enumerate(curva + [-1]):
        if w == pico and ini is None:
            ini = s
        elif w != pico and ini is not None:
            trechos.append(f"{_hhmm(ini)}–{_hhmm(s)}")
            ini = None
    return pico, ", ".join(trechos)


def explicar_resultado(resp: dict, req: dict) -> list[dict]:
    """Observacoes objetivas tiradas do retorno do motor. Cada item: {tipo, texto};
    tipo in ok | info | alerta. Nao cria regras novas: so le o que o Prolog devolveu."""
    out: list[dict] = []
    hab = resp.get("habitual")
    prog = resp["programacao"]
    limite = req.get("limite_potencia_w")
    por_id_hab = {p["id"]: p for p in hab["programacao"]} if hab and hab.get("programacao") else {}
    if hab is None:
        out.append({"tipo": "info", "texto": "Nenhum comparativo com o horário habitual: informe o horário habitual de "
                                             "todos os equipamentos para calcular a economia."})
    deslocados = 0
    for p in prog:
        h = por_id_hab.get(p["id"])
        if not h:
            continue
        if h["inicio_slot"] == p["inicio_slot"]:
            out.append({"tipo": "info", "texto": f"{p['nome']} permanece às {p['inicio']}: o horário habitual já é o de menor custo possível."})
            continue
        deslocados += 1
        if h["inicio_slot"] + h["duracao_slots"] > 48:      # habitual passa da meia-noite: o motor so precifica o dia
            out.append({"tipo": "info", "texto": f"{p['nome']} muda de {h['inicio']} para {p['inicio']}; o horário habitual "
                                                 "ultrapassa a meia-noite, fora do modelo de um dia, então o custo do aparelho não é comparado."})
            continue
        dif = h["custo_rs"] - p["custo_rs"]
        # So cita o posto quando o aparelho fica inteiro em UM posto nos dois horarios; se atravessa
        # varios postos (ex.: 3 h de ar-condicionado), citar o posto do inicio seria enganoso.
        pre = {posto_do_slot(req, s) for s in range(h["inicio_slot"], h["inicio_slot"] + h["duracao_slots"])}
        pos = {posto_do_slot(req, s) for s in range(p["inicio_slot"], p["inicio_slot"] + p["duracao_slots"])}
        trecho = ""
        if len(pre) == 1 and len(pos) == 1:
            a, b = next(iter(pre)), next(iter(pos))
            trecho = " (permanece no mesmo posto tarifário)" if a == b else f" (de {POSTO_NOME[a]} para {POSTO_NOME[b]})"
        out.append({"tipo": "ok" if dif > 0 else "info",
                    "texto": f"{p['nome']} muda de {h['inicio']} para {p['inicio']}{trecho}; "
                             f"custo do aparelho {'cai' if dif > 0 else 'varia'} R$ {_br(abs(dif))}."})
    if hab and not hab["valida"]:
        out.append({"tipo": "alerta", "texto": "O horário habitual viola restrições: " + " ".join(hab["violacoes"])})
    curva = curva_potencia(prog)
    pico, onde = picos(curva)
    if limite:
        out.append({"tipo": "ok", "texto": f"Limite de potência respeitado: pico de {pico} W ({onde}) para um limite de {limite} W "
                                           f"({pico * 100 / limite:.0f}% do limite)."})
    for d in resp.get("alternativas_descartadas", []):
        nome = next((x["nome"] for x in prog if x["id"] == d["equipamento"]), d["equipamento"])
        out.append({"tipo": "info", "texto": f"{nome} às {d['inicio']} sairia por R$ {_br(d['custo_rs'])}, mas foi descartado: "
                                             + " ".join(d["motivos"])})
    return out
