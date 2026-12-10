"""SPEC-262 R4: todo evento de log literal esta no catalogo e o doc gerado esta fresco."""

import ast
import importlib.util
from pathlib import Path

import pytest

from observability.events import EVENTS
from observability.telemetry import _SENSITIVE_KEYS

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


# --- SPEC-469: nenhum campo de evento usa chave que o logger redige ------------------------------
# `redact` troca por [REDACTED] o valor de toda chave em `_SENSITIVE_KEYS`; quem escreve
# `log_event(..., action="x")` perde o valor em silencio. Gate de proibicao de chamada
# (docs/guias/TESTES.md:74-76, caso c). Limite (SPEC-469 R8): o AST nao ve `**dict` montado em
# runtime, chave aninhada em valor, nome de campo vindo de variavel nem emissor por alias.

_REDACT_HINT = "renomeie o campo (ex.: op, SPEC-454 D3); nao tire a chave de _SENSITIVE_KEYS"


def _emitter_names(gen) -> set[str]:
    names = {n for n, spec in gen.WRAPPERS.items() if spec[0] in {"both", "fixed", "fallback"}}
    return names | {"span", "set_attribute"}


def _is_emitter(name: str, emitters: set[str]) -> bool:
    return bool(name) and (name in emitters or name.split(".")[-1] in emitters)


def _forwarders(trees: list[ast.Module], emitters: set[str], name_of) -> set[str]:
    """Funcoes com ``**kw`` que repassam ``**kw`` a um emissor (ponto fixo)."""
    known = set(emitters)
    found: set[str] = set()
    changed = True
    while changed:
        changed = False
        for tree in trees:
            for fn in ast.walk(tree):
                if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
                    continue
                if fn.args.kwarg is None or fn.name in known:
                    continue
                kw = fn.args.kwarg.arg
                if any(
                    isinstance(c, ast.Call)
                    and _is_emitter(name_of(c), known)
                    and any(
                        k.arg is None and isinstance(k.value, ast.Name) and k.value.id == kw
                        for k in c.keywords
                    )
                    for c in ast.walk(fn)
                ):
                    known.add(fn.name)
                    found.add(fn.name)
                    changed = True
    return found


def _redacted_kwargs(tree: ast.Module, emitters: set[str], name_of) -> list[tuple[int, str, str]]:
    """``(linha, emissor, campo)`` com campo redigido: kwarg, ``**{...}`` ou set_attribute."""
    out: list[tuple[int, str, str]] = []
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        name = name_of(call)
        if not _is_emitter(name, emitters):
            continue
        for kw in call.keywords:
            if kw.arg is not None:
                keys = [kw.arg]
            elif isinstance(kw.value, ast.Dict):
                keys = [
                    k.value
                    for k in kw.value.keys
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)
                ]
            else:
                continue
            out += [(call.lineno, name, k) for k in keys if k.casefold() in _SENSITIVE_KEYS]
        if name.split(".")[-1] == "set_attribute" and call.args:
            first = call.args[0]
            if isinstance(first, ast.Constant) and str(first.value).casefold() in _SENSITIVE_KEYS:
                out.append((call.lineno, name, str(first.value)))
    return out


def _production_trees(gen) -> list[tuple[str, ast.Module]]:
    trees = []
    for path in sorted(gen.ROOT.rglob("*.py")):
        rel = path.relative_to(gen.ROOT)
        if set(rel.parts[:-1]) & gen.SKIP_DIRS or rel.parts[0] in gen.SKIP_DIRS:
            continue
        try:
            trees.append((rel.as_posix(), ast.parse(path.read_text(encoding="utf-8"))))
        except (SyntaxError, UnicodeDecodeError):
            continue
    return trees


def test_no_event_field_uses_redacted_key():
    """SPEC-469 R4: campo do catalogo nunca e chave redigida (caso c, seguranca de log)."""
    bad = [
        f"  {event}: {field}"
        for event, fields in _generator().build().items()
        for field in fields
        if field.casefold() in _SENSITIVE_KEYS
    ]
    assert not bad, (
        f"campo de evento com chave redigida (o valor sai [REDACTED]); {_REDACT_HINT}:\n"
        + "\n".join(bad)
    )


def test_no_emitter_call_passes_redacted_kwarg():
    """SPEC-469 R5/R6: chamada de emissor nunca passa campo redigido (caso c, seguranca de log).

    Limite (R8): `**dict` dinamico, chave aninhada, nome vindo de variavel e alias ficam fora.
    """
    gen = _generator()
    trees = _production_trees(gen)
    emitters = _emitter_names(gen)
    emitters |= _forwarders([t for _, t in trees], emitters, gen._name)
    bad = [
        f"  {rel}:{line} {name} {field}"
        for rel, tree in trees
        for line, name, field in _redacted_kwargs(tree, emitters, gen._name)
    ]
    assert not bad, (
        f"kwarg redigido em emissor de evento (o valor sai [REDACTED]); {_REDACT_HINT}:\n"
        + "\n".join(bad)
    )


def test_redacted_kwarg_detector_on_synthetic_source():
    """SPEC-469 R7: o detector acusa o que deve e nao acusa o resto (gate nunca fica vazio)."""
    gen = _generator()
    emitters = _emitter_names(gen)

    def hits(src: str) -> list[str]:
        tree = ast.parse(src)
        em = emitters | _forwarders([tree], emitters, gen._name)
        return [f for _, _, f in _redacted_kwargs(tree, em, gen._name)]

    assert hits('log_event("a", "b", action="x")') == ["action"]
    assert hits('log_event("a", "b", Action="x")') == ["Action"]
    assert hits('log_event("a", "b", op="x")') == []
    assert hits('log_event("a", "b", **{"payload": 1})') == ["payload"]
    assert hits('log_event("a", "b", **d)') == []
    fwd = 'def _log(n, **f):\n    log_event("a", n, **f)\n_log("y", state=1)'
    assert hits(fwd) == ["state"]
    assert hits('with span("s", url="u"):\n    pass') == ["url"]
    assert hits('sp.set_attribute("url", 1)') == ["url"]
