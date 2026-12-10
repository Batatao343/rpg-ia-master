"""SPEC-479: escrita direta no `GameStore` (sem lease) so existe em `services/game_store_writes.py`.

Caso (c) de `docs/spec379/fonte_inventario.md` (proibicao de chamada), por AST. Um ponto de escrita
direta e `<receptor terminado em store>.save|save_checkpoint(...)` ou
`getattr(<receptor terminado em store>, "save"|"save_checkpoint", ...)`.
Alias: atribuicao simples `s = <store>` no mesmo escopo de funcao e `getattr(rt, "game_store")` sao
vistos. Limite declarado: alias vindo de parametro/atributo/tupla, chamada dinamica (`getattr(x, nome_variavel)`, `methodcaller`) ou receptor que nao
termine em `store` o AST nao ve; o revisor humano cobre.
"""

from __future__ import annotations

import ast
import uuid
from pathlib import Path

import persistence
from tests.fakes.two_principals import two_principals  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
PRODUCT_DIRS = (
    "agents",
    "services",
    "infrastructure",
    "observability",
    "workers",
    "routes",
    "scripts",
    "playtest",
    "evals",
)
METHODS = {"save", "save_checkpoint"}
ALLOWED = {
    ("services/game_store_writes.py", "save"),
    ("services/game_store_writes.py", "save_checkpoint"),
}


def _store_like(node: ast.AST, aliases: frozenset[str] = frozenset()) -> bool:
    text = ast.unparse(node)
    lowered = text.lower()
    return lowered.endswith("store") or "game_store" in lowered or text in aliases


def _aliases(scope: ast.AST) -> frozenset[str]:
    """Nomes ligados por atribuicao simples a uma expressao store-like, no mesmo escopo."""
    names: set[str] = set()
    for node in ast.walk(scope):
        if isinstance(node, ast.Assign) and _store_like(node.value, frozenset(names)):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return frozenset(names)


def _call_site(node: ast.Call, aliases: frozenset[str]) -> tuple[int, str] | None:
    func = node.func
    if (
        isinstance(func, ast.Attribute)
        and func.attr in METHODS
        and _store_like(func.value, aliases)
    ):
        return node.lineno, func.attr
    if isinstance(func, ast.Name) and func.id == "getattr" and len(node.args) >= 2:
        name = node.args[1]
        if (
            isinstance(name, ast.Constant)
            and name.value in METHODS
            and _store_like(node.args[0], aliases)
        ):
            return node.lineno, str(name.value)
    return None


def _sites(tree: ast.Module) -> list[tuple[int, str]]:
    scopes = [
        tree,
        *(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)),
    ]
    found: set[tuple[int, str]] = set()
    for scope in scopes:
        aliases = _aliases(scope)
        for node in ast.walk(scope):
            if isinstance(node, ast.Call) and (site := _call_site(node, aliases)):
                found.add(site)
    return sorted(found)


def _product_files(root: Path) -> list[Path]:
    files = list(root.glob("*.py"))
    for folder in PRODUCT_DIRS:
        files.extend((root / folder).rglob("*.py"))
    return sorted(files)


def _direct_writes_with_lines(root: Path) -> list[tuple[str, int, str]]:
    out = []
    for path in _product_files(root):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        rel = path.relative_to(root).as_posix()
        out.extend((rel, line, method) for line, method in _sites(tree))
    return out


def _direct_writes(root: Path) -> set[tuple[str, str]]:
    return {(rel, method) for rel, _line, method in _direct_writes_with_lines(root)}


def test_direct_write_detector_flags_planted_calls(tmp_path):
    (tmp_path / "services").mkdir()
    (tmp_path / "services" / "x.py").write_text(
        "def f(p, g, s, image, report, persistence):\n"
        "    get_runtime().game_store.save(p, g, 1, s)\n"
        "    self._store.save_checkpoint(p, s, s)\n"
        '    getattr(store, "save")\n'
        "    s = get_runtime().game_store\n"
        "    s.save(p, g, 1, s)\n"
        '    getattr(rt, "game_store").save(p, g, 1, s)\n'
        "    img = Image.open(x)\n"
        '    image.save(out, "PNG")\n'
        "    report.save()\n"
        "    persistence.save_checkpoint(s)\n",
        encoding="utf-8",
    )
    assert _direct_writes_with_lines(tmp_path) == [
        ("services/x.py", 2, "save"),
        ("services/x.py", 3, "save_checkpoint"),
        ("services/x.py", 4, "save"),
        ("services/x.py", 6, "save"),
        ("services/x.py", 7, "save"),
    ]


def test_direct_game_store_writes_are_only_in_game_store_writes():
    sites = _direct_writes_with_lines(ROOT)
    extra = [f"{rel}:{line}:{m}" for rel, line, m in sites if (rel, m) not in ALLOWED]
    missing = ALLOWED - {(rel, m) for rel, _l, m in sites}
    assert not extra and not missing, (
        "GameStore.save/save_checkpoint nao respeita lease; rota com banco grava por "
        "turn_coordinator.commit_game/commit_create. Pontos novos: "
        f"{extra}; ausentes: {sorted(missing)}. Se o receptor nao e um GameStore, renomeie-o; "
        "se o writer e legitimo, acrescente a ALLOWED com justificativa no PR."
    )


def test_db_profile_card_purchase_bypasses_direct_store_writes(
    monkeypatch,
    two_principals,  # noqa: F811
):
    tp = two_principals
    monkeypatch.setenv("RPG_CARD_REWARDS", "on")
    stored = tp.store.get(tp.a, tp.game_a)
    state = dict(stored.state)
    state.pop("_storage_version", None)
    state["world"] = {**state["world"], "current_location_id": "brekmar"}
    state["player"] = {**state["player"], "gold": 500, "level": 4}
    tp.store.save(tp.a, tp.game_a, stored.version, state)
    calls: list[str] = []
    monkeypatch.setattr(
        "services.game_store_writes.save_to_store", lambda *a, **k: calls.append("save") or True
    )
    monkeypatch.setattr(
        "services.game_store_writes.checkpoint_to_store",
        lambda *a, **k: calls.append("checkpoint") or True,
    )
    # controle: o espiao esta no lugar certo (save_game_state no perfil com banco passa por ele)
    assert persistence.save_game_state({"game_id": str(tp.game_a)})
    assert persistence.save_checkpoint(dict(tp.store.get(tp.a, tp.game_a).state))
    assert calls == ["save", "checkpoint"]
    calls.clear()
    version_before = tp.store.get(tp.a, tp.game_a).version
    gid = str(tp.game_a)
    shop = tp.client_a.get("/game/state", params={"game_id": gid}).json()["player_stats"][
        "loja_cartas"
    ]
    body = {
        "game_id": gid,
        "action_id": str(uuid.uuid4()),
        "card_id": shop["ofertas"][0]["id"],
    }
    resp = tp.client_a.post("/game/loja-cartas", json=body)
    assert resp.status_code == 200, resp.text
    assert calls == [], "rota com banco passou por save_to_store/checkpoint_to_store"
    assert tp.store.get(tp.a, tp.game_a).version > version_before
