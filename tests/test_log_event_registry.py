"""SPEC-262 R4: todo evento de log literal esta no catalogo e o doc gerado esta fresco."""

import importlib.util
from pathlib import Path

import pytest

from observability.events import EVENTS

ROOT = Path(__file__).resolve().parents[1]


def _generator():
    spec = importlib.util.spec_from_file_location(
        "gen_event_catalog", ROOT / "scripts" / "gen_event_catalog.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_logged_event_is_registered():
    found = set(_generator().scan())
    missing = sorted(found - set(EVENTS))
    assert not missing, (
        "evento de log novo sem registro; rode "
        f"`uv run python scripts/gen_event_catalog.py`: {missing}"
    )


def test_registry_has_no_stale_events():
    gen = _generator()
    stale = sorted(set(EVENTS) - set(gen.scan()) - set(gen.MANUAL) - set(gen.OVERRIDES))
    assert not stale, f"eventos registrados que nao existem mais no codigo: {stale}"


def test_registry_and_doc_are_fresh():
    gen = _generator()
    events = gen.build()
    assert EVENTS == events, (
        "observability/events.py desatualizado: rode scripts/gen_event_catalog.py"
    )
    doc = (ROOT / "docs" / "operacao" / "EVENTOS_DE_LOG.md").read_text(encoding="utf-8")
    assert doc.replace("\r\n", "\n") == gen.render_doc(events)


LEGACY_NAMES = {
    "turn",
    "turn_delivery",
    "client_latency",
    "rpg.cron",
}  # linhas JSON diretas (anteriores)


def test_event_names_are_area_dot_event():
    for key in EVENTS:
        if key in LEGACY_NAMES:
            continue
        area, _, event = key.partition(".")
        assert area and event and key == key.lower() and " " not in key, key


_ARQUIVOS = ("observability/events.py", "docs/operacao/EVENTOS_DE_LOG.md")


def _snapshot() -> list[tuple[bytes, int]]:
    return [((ROOT / f).read_bytes(), (ROOT / f).stat().st_mtime_ns) for f in _ARQUIVOS]


def _sem_escrita(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("--check nao pode escrever")

    monkeypatch.setattr(Path, "write_text", boom)
    monkeypatch.setattr(Path, "write_bytes", boom)


def test_check_nao_escreve(monkeypatch):
    """SPEC-458 I4: `--check` confere sem tocar nos arquivos (bytes e mtime iguais)."""
    gen = _generator()
    antes = _snapshot()
    _sem_escrita(monkeypatch)
    assert gen.main(["--check"]) == 0
    assert _snapshot() == antes


def test_check_acusa_catalogo_desatualizado(monkeypatch, capsys):
    gen = _generator()
    real = gen.build
    monkeypatch.setattr(gen, "build", lambda: {**real(), "x.y": ()})
    antes = _snapshot()
    _sem_escrita(monkeypatch)
    assert gen.main(["--check"]) == 1
    assert "x.y" in capsys.readouterr().err
    assert _snapshot() == antes


def test_argumento_desconhecido_nao_escreve(monkeypatch):
    gen = _generator()
    antes = _snapshot()
    _sem_escrita(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        gen.main(["--chek"])
    assert exc.value.code == 2
    assert _snapshot() == antes
