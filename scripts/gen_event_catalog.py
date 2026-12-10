"""SPEC-262 R4: gera ``observability/events.py`` e ``docs/operacao/EVENTOS_DE_LOG.md``.

Varre o codigo (AST) atras de chamadas de log com area/evento literais — diretas
(``log_event("area", "evento", ...)``), por wrappers conhecidos (ver ``WRAPPERS``) e a lista
``MANUAL`` para eventos cujo nome e montado em tempo de execucao. Uso::

    uv run python scripts/gen_event_catalog.py          # reescreve os dois arquivos
    uv run python scripts/gen_event_catalog.py --check  # so confere (rc 0/1), nunca escreve

``--check`` compara o dict ``EVENTS`` (lido por AST, sem importar) e o texto do doc com o que o
codigo gera; a formatacao do ``.py`` nao conta (SPEC-458 R20).

Repassadores (SPEC-471): funcao de modulo que repassa ``**kw`` a um emissor (``_log(nome, **kw)``)
e detectada por AST e indexada por (modulo, nome). SPEC-478: ``log_fallback`` injeta ``reason`` e,
com excecao, ``error_type``; repassador legado (``**k`` espalhado num dict ``safe_json`` com evento
literal, ex.: ``_record`` do ``rpg.cron``) tambem entra. Fora do alcance: repassador passado como
valor, metodo de classe, import relativo, ``getattr`` e ``**dict`` no chamador.
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {
    ".venv",
    "node_modules",
    "tests",
    "evals",
    "project_index",
    "web",
    "dist",
    "docs",
    "saves",
    "saves_playtest",
    "playtest_runs",
    "__pycache__",
    ".git",
}

# chamada -> ("fixed", area, indice_do_evento) | ("both", indice_area, indice_evento) | ("event", "area.evento")
WRAPPERS: dict[str, tuple] = {
    "log_event": ("both", 0, 1),
    "_log_event": ("both", 0, 1),
    "_sse_log": ("fixed", "sse", 0),
    "sse_log": ("fixed", "sse", 0),
    "_db_conflict": ("fixed", "db", 0),
    "db_log.conflict": ("fixed", "db", 0),
    "reject": ("fixed", "auth", 0),
    "_announce_once": ("fixed", "llm", 0),
    "wallet_event": ("fixed", "wallet", 0),
    "log_fallback": ("fallback", 0),
    "_op_rejected": ("event", "operation.rejected"),
    "_op_replayed": ("event", "operation.replayed"),
    "_release_failed": ("event", "operation.release_failed"),
    "_log_attempt": ("event", "llm.attempt"),
    "_log_exhausted": ("event", "llm.exhausted"),
    "stripe_webhook": ("event", "payments.stripe_webhook"),
    "_wh": ("event", "payments.stripe_webhook"),
    "google_verify": ("event", "payments.google_verify"),
    "checkout_failed": ("event", "payments.checkout_failed"),
}
# nome montado em runtime (nao aparece como literal): registrado a mao.
MANUAL: dict[str, str] = {
    "jev.shadow": "Observacao do Jev no router (modo shadow).",
    "jev.primary": "Decisao do Jev no router (modo primary).",
    "db.statement_timeout": "Query cancelada pelo statement_timeout.",
    "db.lock_timeout": "Query cancelada pelo lock_timeout.",
}
_SKIP_KW = {"level", "exc"}  # exc: excecao do log_fallback, vira error_type
# eventos emitidos por um wrapper: os kwargs do ponto de chamada nao sao os campos logados.
OVERRIDES: dict[str, tuple[str, ...]] = {
    "db.lease_conflict": ("game_ref", "op_kind", "op_ref", "reason"),
    "db.stale_version": ("game_ref", "op_kind", "op_ref", "reason"),
    "db.idempotency_conflict": ("game_ref", "op_kind", "op_ref", "reason"),
    "db.statement_timeout": ("error_type", "query_name"),
    "event.proposal_rejected": (
        "reason_code",
        "source",
        "target_ref",
        "type",
    ),  # SPEC-252 R1 (**fields)
    "db.lock_timeout": ("error_type", "query_name"),
    "llm.attempt": (
        "attempt_index",
        "cost_basis",
        "error_type",
        "fell_back",
        "http_status",
        "latency_ms",
        "model",
        "node",
        "outcome",
        "provider",
        "provider_error_code",
        "structured_failure_code",
        "tier",
    ),
    "llm.mock_selected": ("profile", "reason"),
    "llm.fallback_llm_selected": ("profile", "reason"),
    "operation.rejected": ("op_kind", "op_ref", "reason"),
    "operation.replayed": ("op_kind", "op_ref"),
    "operation.release_failed": ("cause_type", "error_type", "op_ref"),
    "payments.stripe_webhook": (
        "apply_result",
        "duration_ms",
        "error_code",
        "event_ref",
        "event_type",
        "outcome",
    ),
    "payments.google_verify": (
        "duration_ms",
        "order_ref",
        "outcome",
        "product_id",
        "upstream_status",
    ),
    "payments.checkout_failed": ("error_code", "error_type", "stage"),
    "wallet.settle_failed": ("error_type", "op_ref", "stage"),
    "wallet.recovery_item_failed": ("error_type", "op_ref", "stage"),
    "wallet.reservation_uncertain": ("error_type", "op_ref", "stage"),
    # SPEC-261/259: campos de build/app vem de _client_build_fields (**kwargs).
    "http.request": (
        "app_version",
        "build_skew",
        "client",
        "client_build",
        "duration_ms",
        "error_code",
        "method",
        "owner_ref",
        "request_id",
        "route",
        "status",
    ),
    # SPEC-251/252: agregados/campos montados em dict (**kwargs).
    "combat.summary": (
        "death_stage_reached",
        "enemy_damage_dealt",
        "player_damage_taken",
        "reactions",
        "rounds",
        "target_redirects",
    ),
    "economy.trade": ("gold_delta", "item_id", "mode", "outcome", "reason_code"),
    # SPEC-244: campos validados pelo modelo ClientErrorReport (**kwargs).
    "client.error": (
        "beacon_request_id",
        "build",
        "client",
        "code",
        "error_name",
        "kind",
        "request_id",
        "route",
        "stack",
        "ts",
    ),
}


def _const(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _name(call: ast.Call) -> str:
    func, parts = call.func, []
    while isinstance(func, ast.Attribute):
        parts.append(func.attr)
        func = func.value
    if isinstance(func, ast.Name):
        parts.append(func.id)
    return ".".join(reversed(parts))


class Forwarder(NamedTuple):
    module: str
    name: str
    area: str
    event: str | None  # evento fixo ou None
    event_param: str | None  # parametro que carrega o evento
    event_index: int | None  # posicao desse parametro entre os posicionais
    named: frozenset[str]  # parametros nomeados (ligados pelo chamador)
    own: frozenset[str]  # campos proprios (R4)


class ForwarderHit(NamedTuple):
    rel: str
    line: int
    keys: tuple[str, ...]  # () quando o evento nao resolveu (R7)
    fields: frozenset[str]
    name: str


def _module_of(rel: Path) -> str:
    parts = list(rel.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _production_trees() -> dict[str, tuple[Path, ast.Module]]:
    """``modulo -> (caminho relativo, arvore)`` do codigo de producao."""
    trees: dict[str, tuple[Path, ast.Module]] = {}
    for path in sorted(ROOT.rglob("*.py")):
        rel = path.relative_to(ROOT)
        if set(rel.parts[:-1]) & SKIP_DIRS or rel.parts[0] in SKIP_DIRS:
            continue
        try:
            trees[_module_of(rel)] = (rel, ast.parse(path.read_text(encoding="utf-8")))
        except (SyntaxError, UnicodeDecodeError):
            continue
    return trees


def _aliases(tree: ast.Module) -> dict[str, str]:
    """``alias -> "pacote.modulo[.nome]"`` de todo import absoluto do arquivo (qualquer nivel)."""
    out: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for a in node.names:
                out[a.asname or a.name] = f"{node.module}.{a.name}"
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.asname:
                    out[a.asname] = a.name
    return out


def _lookup(call: ast.Call, module: str, aliases: dict, fws: dict) -> Forwarder | None:
    """Repassador a que a chamada resolve: local, alias de modulo, nome completo ou import direto."""
    name = _name(call)
    if not name:
        return None
    if "." not in name:
        found = fws.get((module, name))
        target = aliases.get(name)
        if found is None and target and "." in target:
            found = fws.get(tuple(target.rsplit(".", 1)))
        return found
    prefix, last = name.rsplit(".", 1)
    head, _, rest = prefix.partition(".")
    if head in aliases:
        prefix = aliases[head] + ("." + rest if rest else "")
    return fws.get((prefix, last))


def _params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    return [a.arg for a in fn.args.posonlyargs + fn.args.args]


def _forwarder_event_arg(call: ast.Call, fw: Forwarder) -> ast.AST | None:
    if fw.event is not None:
        return ast.Constant(fw.event)
    if fw.event_index is not None and len(call.args) > fw.event_index:
        return call.args[fw.event_index]
    return next((k.value for k in call.keywords if k.arg == fw.event_param), None)


def _inner_emitter(call: ast.Call, module: str, aliases: dict, fws: dict):
    """``(area, evento_arg, repassador_interno)`` de um emissor aceito (R2); ``None`` se nao for."""
    name = _name(call)
    spec = WRAPPERS.get(name) or WRAPPERS.get(name.split(".")[-1])
    if spec is not None:
        if spec[0] == "event":
            return None
        if spec[0] == "both" and len(call.args) > max(spec[1], spec[2]):
            return _const(call.args[spec[1]]), call.args[spec[2]], None
        if spec[0] == "fixed" and len(call.args) > spec[2]:
            return spec[1], call.args[spec[2]], None
        if spec[0] == "fallback" and call.args:
            return _const(call.args[0]), ast.Constant("fallback"), None
        return "", None, None
    inner = _lookup(call, module, aliases, fws)
    if inner is None:
        return None
    return inner.area, _forwarder_event_arg(call, inner), inner


def _spec_of(call: ast.Call) -> tuple | None:
    name = _name(call)
    return WRAPPERS.get(name) or WRAPPERS.get(name.split(".")[-1])


def _injected_fields(spec: tuple | None, call: ast.Call) -> set[str]:
    """Campos que o proprio ``log_fallback`` loga: ``reason`` e, com excecao, ``error_type`` (SPEC-478)."""
    if spec is None or spec[0] != "fallback":
        return set()
    exc = (
        call.args[2]
        if len(call.args) > 2
        else next((k.value for k in call.keywords if k.arg == "exc"), None)
    )
    has_exc = exc is not None and not (isinstance(exc, ast.Constant) and exc.value is None)
    return {"reason", "error_type"} if has_exc else {"reason"}


def _passes_kwargs(call: ast.Call, kw: str) -> bool:
    return any(
        k.arg is None and isinstance(k.value, ast.Name) and k.value.id == kw for k in call.keywords
    )


def _analyze_function(fn, module: str, aliases: dict, fws: dict):
    """``Forwarder`` (R1-R4), ``"unsupported"`` (R8) ou ``None`` (nao repassa ``**kw``)."""
    params = _params(fn)
    named = frozenset(params + [a.arg for a in fn.args.kwonlyargs])
    verdict = None
    for call in (c for c in ast.walk(fn) if isinstance(c, ast.Call)):
        if not _passes_kwargs(call, fn.args.kwarg.arg):
            continue
        em = _inner_emitter(call, module, aliases, fws)
        if em is None:
            continue
        area, arg, inner = em
        event = _const(arg)
        param = arg.id if isinstance(arg, ast.Name) and arg.id in named else None
        if not area or arg is None or (event is None and param is None):
            verdict = "unsupported"
            continue
        skip = _SKIP_KW | (inner.named if inner else set())
        own = {k.arg for k in call.keywords if k.arg and k.arg not in skip}
        own |= inner.own if inner else _injected_fields(_spec_of(call), call)
        index = params.index(param) if param in params else None
        return Forwarder(module, fn.name, area, event, param, index, named, frozenset(own))
    return verdict


def _analyze_all(trees=None):
    """Ponto fixo (repassador de repassador): ``(forwarders, unsupported "rel:linha nome")``."""
    trees = trees or _production_trees()
    cands = []
    for module, (rel, tree) in trees.items():
        aliases = _aliases(tree)
        cands += [
            (module, rel, fn, aliases)
            for fn in tree.body
            if isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef)
            and fn.args.kwarg is not None
            and fn.name not in WRAPPERS
        ]
    fws: dict[tuple[str, str], Forwarder] = {}
    bad: dict[tuple[str, str], str] = {}
    changed = True
    while changed:
        changed = False
        for module, rel, fn, aliases in cands:
            if (module, fn.name) in fws:
                continue
            res = _analyze_function(fn, module, aliases, fws)
            if isinstance(res, Forwarder):
                fws[(module, fn.name)] = res
                bad.pop((module, fn.name), None)
                changed = True
            elif res == "unsupported":
                bad[(module, fn.name)] = f"{rel.as_posix()}:{fn.lineno} {fn.name}"
    return fws, sorted(bad.values())


def forwarders(trees=None) -> dict[tuple[str, str], Forwarder]:
    """Repassadores detectados, por ``(modulo, nome)`` (R1)."""
    return _analyze_all(trees)[0]


def unsupported_forwarders(trees=None) -> list[str]:
    """``arquivo:linha nome`` de repassador que o gerador nao entende (R8)."""
    return sorted({*_analyze_all(trees)[1], *_analyze_legacy(trees)[1]})


def _event_names(node: ast.AST | None, func) -> set[str] | None:
    """Nomes de evento de um argumento: literal, ``IfExp`` ou ``Name`` atribuido na funcao (R6)."""
    if (lit := _const(node)) is not None:
        return {lit}
    if isinstance(node, ast.IfExp):
        a, b = _event_names(node.body, func), _event_names(node.orelse, func)
        return a | b if a is not None and b is not None else None
    if isinstance(node, ast.Name) and func is not None:
        values = [
            n.value
            for n in ast.walk(func)
            if isinstance(n, ast.Assign)
            and len(n.targets) == 1
            and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id == node.id
        ]
        sets = [_event_names(v, None) for v in values]
        if values and all(s is not None for s in sets):
            return set().union(*sets)
    return None


def _enclosing(tree: ast.Module) -> dict[int, ast.AST]:
    owner: dict[int, ast.AST] = {}
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
            for node in ast.walk(fn):
                owner[id(node)] = fn  # funcao interna sobrescreve a externa (ordem do walk)
    return owner


def forwarder_hits(trees=None, fws=None) -> list[ForwarderHit]:
    """Chamadas a repassador detectado (R5), com os eventos resolvidos (R6)."""
    trees = trees or _production_trees()
    fws = forwarders(trees) if fws is None else fws
    hits: list[ForwarderHit] = []
    for module, (rel, tree) in trees.items():
        aliases, owner = _aliases(tree), _enclosing(tree)
        for call in (c for c in ast.walk(tree) if isinstance(c, ast.Call)):
            name = _name(call)
            if WRAPPERS.get(name) or WRAPPERS.get(name.split(".")[-1]):
                continue
            fw = _lookup(call, module, aliases, fws)
            if fw is None:
                continue
            func = owner.get(id(call))
            arg = _forwarder_event_arg(call, fw)
            outer = fws.get((module, getattr(func, "name", "")))
            if outer and isinstance(arg, ast.Name) and arg.id == outer.event_param:
                continue  # repasse dentro de outro repassador: o evento vem do chamador dele
            names = _event_names(arg, func)
            fields = {k.arg for k in call.keywords if k.arg and k.arg not in fw.named | _SKIP_KW}
            keys = tuple(f"{fw.area}.{n}" for n in sorted(names or ()))
            hits.append(
                ForwarderHit(
                    rel.as_posix(),
                    call.lineno,
                    keys,
                    frozenset(fields | fw.own),
                    f"{fw.module}.{fw.name}",
                )
            )
    return hits


def unresolved_forwarder_calls(trees=None) -> list[str]:
    """``arquivo:linha repassador`` de chamada cujo evento nao resolve (R7)."""
    return [f"{h.rel}:{h.line} {h.name}" for h in forwarder_hits(trees) if not h.keys]


_LEGACY_KEYS = {
    "evt",
    "outcome",
    "task",
    "stage",
    "flow",
    "owner_ref",
    "attempted_gold",
    "action_ref",
}


def _log_dicts(tree: ast.Module) -> set[int]:
    """Ids dos dicts que sao linha de log: argumento de ``safe_json(...)`` ou valor de ``extra=``.

    Dicts de eventos de jogo (``events.append({"event": ...})``) nao entram no catalogo.
    """
    out: set[int] = set()
    for call in (c for c in ast.walk(tree) if isinstance(c, ast.Call)):
        if _name(call).split(".")[-1] == "safe_json":
            out |= {id(a) for a in call.args if isinstance(a, ast.Dict)}
        out |= {
            id(kw.value)
            for kw in call.keywords
            if kw.arg == "extra" and isinstance(kw.value, ast.Dict)
        }
    return out


def _legacy_event(node: ast.Dict) -> str | None:
    """Nome do evento se o dict e linha legada (``{"event": "turn", "outcome": ...}``)."""
    keys = [_const(k) for k in node.keys]
    if "event" not in keys or not (name := _const(node.values[keys.index("event")])):
        return None
    return name if _LEGACY_KEYS & set(keys) else None


class LegacyForwarder(NamedTuple):
    module: str
    name: str
    event: str  # nome legado, ex.: "rpg.cron"
    named: frozenset[str]


def _splats(node: ast.Dict, kw: str) -> bool:
    return any(
        k is None and isinstance(v, ast.Name) and v.id == kw for k, v in zip(node.keys, node.values)
    )


def _analyze_legacy(trees=None):
    """``(repassadores legados, "rel:linha nome" nao entendidos)`` (SPEC-478 R5/R9)."""
    trees = trees or _production_trees()
    lfws: dict[tuple[str, str], LegacyForwarder] = {}
    bad: list[str] = []
    for module, (rel, tree) in trees.items():
        logs = _log_dicts(tree)
        for fn in tree.body:
            if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            if fn.args.kwarg is None or fn.name in WRAPPERS:
                continue
            kw = fn.args.kwarg.arg
            named = frozenset(_params(fn) + [a.arg for a in fn.args.kwonlyargs])
            for d in (n for n in ast.walk(fn) if isinstance(n, ast.Dict) and id(n) in logs):
                if not _splats(d, kw):
                    continue
                if (event := _legacy_event(d)) is None:
                    bad.append(f"{rel.as_posix()}:{fn.lineno} {fn.name}")
                else:
                    lfws[(module, fn.name)] = LegacyForwarder(module, fn.name, event, named)
    return lfws, sorted(set(bad))


def legacy_forwarders(trees=None) -> dict[tuple[str, str], LegacyForwarder]:
    """Repassadores de linha legada detectados, por ``(modulo, nome)`` (SPEC-478 R5)."""
    return _analyze_legacy(trees)[0]


def legacy_hits(trees=None, lfws=None) -> list[tuple[str, set[str]]]:
    """``(evento legado, campos)`` por chamada a repassador legado (SPEC-478 R7)."""
    trees = trees or _production_trees()
    lfws = legacy_forwarders(trees) if lfws is None else lfws
    hits: list[tuple[str, set[str]]] = []
    for module, (_rel, tree) in trees.items():
        aliases = _aliases(tree)
        for call in (c for c in ast.walk(tree) if isinstance(c, ast.Call)):
            if _spec_of(call) is not None:
                continue
            lf = _lookup(call, module, aliases, lfws)
            if lf is not None:
                skip = lf.named | _SKIP_KW
                hits.append(
                    (lf.event, {k.arg for k in call.keywords if k.arg and k.arg not in skip})
                )
    return hits


def _call_key(spec: tuple, node: ast.Call) -> str | None:
    """Chave ``area.evento`` de uma chamada a ``WRAPPERS`` com nome literal."""
    if spec[0] == "both" and len(node.args) > max(spec[1], spec[2]):
        area, evt = _const(node.args[spec[1]]), _const(node.args[spec[2]])
        return f"{area}.{evt}" if area and evt else None
    if spec[0] == "fixed" and len(node.args) > spec[2]:
        evt = _const(node.args[spec[2]])
        return f"{spec[1]}.{evt}" if evt else None
    if spec[0] == "fallback" and node.args:
        area = _const(node.args[0])
        return f"{area}.fallback" if area else None
    return spec[1] if spec[0] == "event" else None


def scan() -> dict[str, set[str]]:
    """``{"area.evento": {campos...}}`` achados no codigo de producao."""
    found: dict[str, set[str]] = {}
    trees = _production_trees()
    for hit in forwarder_hits(trees):
        for key in hit.keys:
            found.setdefault(key, set()).update(hit.fields)
    for event, fields in legacy_hits(trees):
        found.setdefault(event, set()).update(fields)
    for _rel, tree in trees.values():
        logs = _log_dicts(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                if id(node) in logs and (legacy := _legacy_event(node)):
                    found.setdefault(legacy, set()).update(
                        k for k in (_const(x) for x in node.keys) if k and k not in {"event", "evt"}
                    )
                continue
            spec = _spec_of(node) if isinstance(node, ast.Call) else None
            if spec is None or (
                _name(node).endswith("conflict")
                and _name(node) not in {"_db_conflict", "db_log.conflict"}
            ):
                continue
            if key := _call_key(spec, node):
                found.setdefault(key, set()).update(
                    {kw.arg for kw in node.keywords if kw.arg and kw.arg not in _SKIP_KW}
                    | _injected_fields(spec, node)
                )
    return found


def build() -> dict[str, tuple[str, ...]]:
    events = {key: tuple(sorted(fields)) for key, fields in scan().items()}
    for key in MANUAL:
        events.setdefault(key, ())
    for key, fields in OVERRIDES.items():
        events[key] = fields
    for key in list(events):
        if key.startswith("auth.") and key != "auth.rate_limited" and "reason" not in events[key]:
            events[key] = tuple(sorted({*events[key], "reason"}))
    return dict(sorted(events.items()))


def render_module(events: dict[str, tuple[str, ...]]) -> str:
    lines = [
        '"""Catalogo de eventos de log (SPEC-262 R4). GERADO por scripts/gen_event_catalog.py — nao edite.',
        "",
        "Chave ``area.evento`` -> campos conhecidos (alem dos de correlacao). Um evento novo no codigo",
        "sem entrada aqui faz ``tests/test_log_event_registry.py`` falhar.",
        '"""',
        "",
        "EVENTS: dict[str, tuple[str, ...]] = {",
    ]
    for key, fields in events.items():
        lines.append(f"    {key!r}: {fields!r},")
    lines.append("}")
    return "\n".join(lines) + "\n"


def render_doc(events: dict[str, tuple[str, ...]]) -> str:
    out = [
        "# Eventos de log",
        "",
        "> Gerado por `scripts/gen_event_catalog.py` a partir do codigo. Nao edite: rode "
        "`uv run python scripts/gen_event_catalog.py`.",
        "",
        "Toda linha e JSON em stdout com `event` (`area.evento`), `level`, `logger`, `ts`, "
        "`instance_ref` e, quando houver, `request_id`/`game_ref`/`action_ref`/`owner_ref`. "
        "Campos abaixo sao os conhecidos por evento (podem variar por chamada).",
        "",
        "`llm.attempt.cost_basis`: `none` (sem uso), `usage` (uso do provedor) ou `estimated` "
        "(tokens estimados num corte de stream, SPEC-429).",
        "",
        "| evento | campos |",
        "|---|---|",
    ]
    for key, fields in events.items():
        extra = MANUAL.get(key)
        cell = ", ".join(f"`{f}`" for f in fields) or (extra or "—")
        out.append(f"| `{key}` | {cell} |")
    return "\n".join(out) + "\n"


def _read_events(path: Path) -> dict[str, tuple[str, ...]]:
    """``EVENTS`` de ``observability/events.py`` por AST (sem importar o modulo)."""
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        target = node.target if isinstance(node, ast.AnnAssign) else None
        if isinstance(target, ast.Name) and target.id == "EVENTS" and node.value is not None:
            return ast.literal_eval(node.value)
    raise ValueError(f"EVENTS nao encontrado em {path}")


def check() -> int:
    """0 se catalogo e doc batem com ``build()``; 1 (detalhe no stderr) se nao. Nao escreve."""
    wanted = build()
    have = _read_events(ROOT / "observability" / "events.py")
    doc = (ROOT / "docs" / "operacao" / "EVENTOS_DE_LOG.md").read_text(encoding="utf-8")
    missing, extra = sorted(set(wanted) - set(have)), sorted(set(have) - set(wanted))
    changed = sorted(k for k in set(wanted) & set(have) if tuple(have[k]) != tuple(wanted[k]))
    doc_stale = doc.replace("\r\n", "\n") != render_doc(wanted)
    if not (missing or extra or changed or doc_stale):
        return 0
    print(f"faltando em events.py ({len(missing)}): {missing[:20]}", file=sys.stderr)
    print(f"sobrando em events.py ({len(extra)}): {extra[:20]}", file=sys.stderr)
    print(f"campos diferentes ({len(changed)}): {changed[:20]}", file=sys.stderr)
    print(f"EVENTOS_DE_LOG.md desatualizado: {doc_stale}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera/confere o catalogo de eventos de log.")
    parser.add_argument("--check", action="store_true", help="so confere; nunca escreve")
    args = parser.parse_args(argv)
    if args.check:
        return check()
    events = build()
    (ROOT / "observability" / "events.py").write_text(
        render_module(events), encoding="utf-8", newline="\n"
    )
    (ROOT / "docs" / "operacao" / "EVENTOS_DE_LOG.md").write_text(
        render_doc(events), encoding="utf-8", newline="\n"
    )
    print(f"{len(events)} eventos")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    raise SystemExit(main())
