"""Avisa de forma clara quando o SWI-Prolog nao esta disponivel."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from python.services import prolog_service  # noqa: E402


def pytest_report_header(config):
    try:
        return f"SWI-Prolog: {prolog_service.localizar_swipl()}"
    except prolog_service.ErroMotor as e:
        return ("ATENCAO - SWI-Prolog NAO ENCONTRADO: os testes que usam o motor vao falhar "
                f"(os de armazenamento/dados nao dependem dele).\n{e}")
