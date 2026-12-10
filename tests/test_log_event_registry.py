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


# --- SPEC-471: repassadores de log (`_log(nome, **fields)`) entram no catalogo -------------------
# Limite (R9): repassador passado como valor, metodo de classe, import relativo, `getattr`,
# `**dict` no chamador ficam fora do AST. SPEC-478: repassador legado (`**k` num dict `safe_json`
# com evento literal) entra e `log_fallback` injeta `reason`/`error_type`.

_FWD_SVC = (
    "from observability.telemetry import log_event\n"
    "from observability.auth_log import reject\n\n"
    "def _log(name, **fields):\n"
    '    log_event("svc", name, level="info", **fields)\n\n'
    "def _rej(reason, action, **extra):\n"
    '    reject("x_rejected", reason, op=action, **extra)\n\n'
    "def _outer(n, **k):\n"
    "    _log(n, **k)\n\n"
    "def _pool(**extra):\n"
    '    log_event("svc", "lit", a=1)\n'
    "    store.update(**extra)\n\n"
    "def _bad(area, **k):\n"
    '    log_event(area, "x", **k)\n\n'
    "def use():\n"
    '    _log("a", x=1)\n'
    '    _rej("r", "a", upstream_status=1)\n'
    '    _rej("r", action="a")\n'
    '    key = "d" if flag else "e"\n'
    "    _log(key, m=1)\n"
    '    _outer("f", w=1)\n'
    "    cb = _log\n"
)
_FWD_OTHER = (
    "import pkg.svc\n"
    "from pkg import svc as s, svc2\n\n"
    "def go(param):\n"
    '    s._log("b", y=1)\n'
    '    pkg.svc._log("c")\n'
    "    s._log(param, z=1)\n"
    '    svc2._log("g", k=1)\n'
)
_FWD_SVC2 = (
    "from observability.telemetry import log_event\n\n"
    "def _log(name, **fields):\n"
    '    log_event("svc2", name, **fields)\n\n'
    "def use():\n"
    '    _log("a", q=1)\n'
)
_FWD_REJECT = (
    "from observability.telemetry import log_event\n\n"
    "def reject(event, **kw):\n"
    '    log_event("auth", event, **kw)\n'
)


def _synthetic(gen, tmp_path, monkeypatch):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    for name, src in {
        "svc": _FWD_SVC,
        "svc2": _FWD_SVC2,
        "other": _FWD_OTHER,
        "rj": _FWD_REJECT,
    }.items():
        (pkg / f"{name}.py").write_text(src, encoding="utf-8")
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(gen, "ROOT", tmp_path)
    return gen.scan()


def test_forwarder_detector_on_synthetic_tree(tmp_path, monkeypatch):
    """SPEC-471 R11: o gerador ve chamada de repassador local, por alias e por nome completo."""
    gen = _generator()
    found = _synthetic(gen, tmp_path, monkeypatch)
    assert found["svc.a"] == {"x"}  # 1: chamada local
    assert found["svc.b"] == {"y"}  # 2: alias de import
    assert found["svc.c"] == set()  # 3: nome completo
    assert found["svc2.a"] == {"q"}  # 4: mesmo nome, outra area, sem cruzar
    assert found["svc2.g"] == {"k"} and "svc.g" not in found  # 4: alias cruzado
    assert "svc2.b" not in found and "svc.a" in found and "q" not in found["svc.a"]
    assert {"op", "upstream_status"} <= found["auth.x_rejected"]  # 5: evento fixo + **extra
    assert "action" not in found["auth.x_rejected"]  # 6: keyword que liga parametro
    assert "auth.reject" not in found and not any(k.startswith("auth.event") for k in found)  # 8
    assert found["svc.d"] == {"m"} and found["svc.e"] == {"m"}  # 9: IfExp via variavel
    assert found["svc.f"] == {"w"}  # 12: cadeia
    assert found["svc.lit"] == {"a"}  # 7: **extra que nao repassa ao emissor nao muda o evento
    assert not any(k.startswith("svc.cb") for k in found)  # 13: repassador como valor


def test_forwarder_gates_on_synthetic_tree(tmp_path, monkeypatch):
    """SPEC-471 R7/R8: chamada com evento dinamico e repassador nao entendido sao acusados."""
    gen = _generator()
    _synthetic(gen, tmp_path, monkeypatch)
    unresolved = gen.unresolved_forwarder_calls()
    assert len(unresolved) == 1 and "pkg/other.py" in unresolved[0]  # 10
    unsupported = gen.unsupported_forwarders()
    assert len(unsupported) == 1 and "_bad" in unsupported[0]  # 11
    assert ("pkg.svc", "_pool") not in gen.forwarders()  # 7
    assert ("pkg.rj", "reject") not in gen.forwarders()  # 8: nome de WRAPPERS


def test_forwarder_calls_resolve_event():
    """SPEC-471 R7: nome de evento dinamico some do catalogo; use literal ou registre em MANUAL."""
    bad = _generator().unresolved_forwarder_calls()
    assert not bad, f"chamada de repassador com evento nao literal (some do catalogo): {bad}"


def test_every_forwarder_is_understood():
    """SPEC-471 R8: repassador com area/evento que o gerador nao entende reprova."""
    bad = _generator().unsupported_forwarders()
    assert not bad, (
        f"use area literal e o evento literal ou de parametro; ou registre em WRAPPERS: {bad}"
    )


def test_forwarder_events_are_cataloged():
    """SPEC-471 R12: um evento por repassador, o alias cruzado, o IfExp e o evento fixo."""
    want = {
        "fauna.presenca_nasce",
        "fauna_saber.revelado",
        "lore_quest.offered",
        "world_quest.offered",
        "fauna.trama_portao",
    }
    assert want <= set(EVENTS), sorted(want - set(EVENTS))
    assert "menu_size" in EVENTS["lore_quest.downgraded"]
    assert "upstream_status" in EVENTS["auth.captcha_rejected"]


# --- SPEC-478: campos que `log_fallback` injeta e repassador de linha legada ---------------------


def _write_pkg(tmp_path, files: dict[str, str]) -> None:
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    for name, src in files.items():
        (pkg / f"{name}.py").write_text(src, encoding="utf-8")


_INJ_MAIN = (
    "from observability.telemetry import log_fallback, safe_json\n"
    "from pkg import legacy as lg\n\n"
    "def _warn(r, exc, **k):\n"
    '    log_fallback("nd", r, exc, **k)\n\n'
    "def use(e):\n"
    '    log_fallback("na", "r1")\n'
    '    log_fallback("nb", "r2", e)\n'
    '    log_fallback("nb", "r3", exc=e, hook=1)\n'
    '    log_fallback("nc", "r4", None)\n'
    '    _warn("x", e, w=1)\n'
    '    lg._rec("t", False, extra_n=1)\n'
    '    lg._rec("t", True, **{"a": 1})\n'
    '    lg._rec2("t", z=1)\n'
)
_INJ_LEGACY = (
    "from observability.telemetry import safe_json\n\n"
    "def _rec(task, ok, **fields):\n"
    '    _log.info(safe_json({"event": "rpg.x", "task": task, "outcome": "ok", **fields}))\n\n'
    "def _rec2(task, **k):\n"
    '    safe_json({"event": "rpg.y", "task": task})\n'
    "    other(**k)\n\n"
    "def _noise(**k):\n"
    '    events.append({"event": "rpg.z", "outcome": 1, **k})\n\n'
    "def local(e):\n"
    '    _rec("t", True, error_type="E")\n'
)


def test_injected_and_legacy_fields_on_synthetic_tree(tmp_path, monkeypatch):
    """SPEC-478 R8: reason/error_type de log_fallback e repassador legado `**k` no catalogo."""
    gen = _generator()
    _write_pkg(tmp_path, {"main": _INJ_MAIN, "legacy": _INJ_LEGACY})
    monkeypatch.setattr(gen, "ROOT", tmp_path)
    found = gen.scan()
    assert found["na.fallback"] == {"reason"}  # 1
    assert found["nb.fallback"] == {"reason", "error_type", "hook"}  # 2
    assert found["nc.fallback"] == {"reason"}  # 3: literal None nao conta
    assert found["nd.fallback"] == {"reason", "error_type", "w"}  # 4: repassador de log_fallback
    assert found["rpg.x"] == {"task", "outcome", "error_type", "extra_n"}  # 5, 6
    assert "ok" not in found["rpg.x"] and "a" not in found["rpg.x"]  # 5, 7
    assert found["rpg.y"] == {"task"}  # 8: sem splat no dict legado
    assert "rpg.z" not in found  # 9: dict que nao vai a safe_json


def test_legacy_forwarder_gate_on_synthetic_tree(tmp_path, monkeypatch):
    """SPEC-478 R9: repassador legado com evento dinamico reprova em unsupported_forwarders()."""
    gen = _generator()
    src = 'def _bad2(ev, **k):\n    safe_json({"event": ev, "task": 1, **k})\n'
    _write_pkg(tmp_path, {"bad": src})
    monkeypatch.setattr(gen, "ROOT", tmp_path)
    bad = gen.unsupported_forwarders()
    assert len(bad) == 1 and "_bad2" in bad[0]


def test_injected_fields_are_cataloged():
    """SPEC-478 R10: o catalogo real traz reason/error_type de log_fallback e do rpg.cron."""
    assert {"reason", "error_type"} <= set(EVENTS["storyteller.fallback"])
    assert EVENTS["world_engine.fallback"] == ("error_type", "hook", "reason")
    assert "error_type" not in EVENTS["archivist.fallback"]
    assert "reason" in EVENTS["archivist.fallback"]
    assert "error_type" in EVENTS["rpg.cron"]
