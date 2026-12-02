"""Horarios de ponta/intermediario por distribuidora (dados, nao codigo do motor).

Cada faixa: (posto, inicio_min, fim_min) em minutos desde 00:00; o que nao estiver
em faixa e fora de ponta. Em fins de semana e feriados nacionais so ha fora de ponta.

FONTE: relogio de postos da pagina da distribuidora (imagem enviada pelo usuario),
medido em pixels -> valores APROXIMADOS (precisao ~15 min). Confirme na pagina/fatura
da sua distribuidora; a residencia pode sobrescrever com o campo `faixas`.
"""
from __future__ import annotations

FAIXAS = {
    # Relogio "Equatorial PA": intermediario ~14:00-15:30, ponta ~15:30-18:00
    # (arredondado para slots de 30 min).
    "EQUATORIAL PA": [("intermediario", 14 * 60, 15 * 60 + 30), ("ponta", 15 * 60 + 30, 18 * 60)],
}

# Padrao ANEEL quando a distribuidora nao esta na tabela: ponta 18-21h,
# intermediario 1 h antes e 1 h depois.
PADRAO = [("intermediario", 17 * 60, 18 * 60), ("ponta", 18 * 60, 21 * 60),
          ("intermediario", 21 * 60, 22 * 60)]


def faixas_de(distribuidora: str, personalizadas: list | None = None):
    """Retorna (lista de dicts para o motor, origem textual)."""
    if personalizadas:      # aceita tuplas (posto, ini, fim) ou dicts {posto, ini_min, fim_min}
        fx = [(f["posto"], f["ini_min"], f["fim_min"]) if isinstance(f, dict) else tuple(f) for f in personalizadas]
        origem = "definidas na residencia"
    elif distribuidora in FAIXAS:
        fx, origem = FAIXAS[distribuidora], f"relogio da {distribuidora} (aproximado)"
    else:
        fx, origem = PADRAO, "padrao ANEEL (18-21h) - confirme com a distribuidora"
    return [{"posto": p, "ini_min": i, "fim_min": f} for p, i, f in fx], origem
