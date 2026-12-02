"""Bandeiras tarifarias: adicional em R$/kWh por cor (vale para todo o pais).

A cor de cada mes e decidida pela ANEEL e muda todo mes; por isso o usuario escolhe
a bandeira (ou compara as quatro). Valores conforme o site da distribuidora
(REH 3.619/2026, vigencia 22/11/2026) - confira em
https://www.gov.br/aneel/pt-br/assuntos/tarifas/bandeiras-tarifarias
"""
ADICIONAL_KWH = {"verde": 0.0, "amarela": 0.01885, "vermelha_p1": 0.04463, "vermelha_p2": 0.07877}
FONTE = "Valores de bandeira do site da distribuidora (REH 3.619/2026); confira na ANEEL"
