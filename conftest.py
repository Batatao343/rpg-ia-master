"""Garante que a raiz do projeto esteja no sys.path para os testes (import de agents/, etc.)."""

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def pytest_addoption(parser):
    """SPEC-432 R7: modo da guarda de rede da suite offline (logica em tests/offline_guard.py)."""
    parser.addoption(
        "--net-guard",
        choices=("enforce", "record", "off"),
        default="enforce",
        help="enforce: falha o teste; record: bloqueia e grava em <tmp>/net-guard-<pid>.jsonl; off: sem guarda",
    )
