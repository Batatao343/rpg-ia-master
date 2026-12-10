"""Moderação do dono sobre o pool compartilhado (SPEC-297 R21).

Uso (legacy; em hosted, rodar com a conexão de sistema configurada no runtime):
  bash scripts/dev/py.sh scripts/pool_admin.py list [--status held] [--since 2026-10-01]
  bash scripts/dev/py.sh scripts/pool_admin.py show <entry_id>
  bash scripts/dev/py.sh scripts/pool_admin.py veto <entry_id> --reason "texto"
  bash scripts/dev/py.sh scripts/pool_admin.py restore <entry_id>
  bash scripts/dev/py.sh scripts/pool_admin.py retire <entry_id>
  bash scripts/dev/py.sh scripts/pool_admin.py reprocess [--dry-run | --apply] [--limit N]
                                                         [--code {format,eval_lore}]

Cada ação gera o log `pool.admin_action` (campo `op`, sem conteúdo). O veto só tira a entrada do
pool para jogos NOVOS: cópias já materializadas em saves ficam (decisão D2).

`reprocess` (SPEC-441 R14) devolve a `held` as NPC rejeitadas SÓ por formato (`schema_too_long` em
persona/appearance/role, `schema_bad_id` em id) que cabem nas regras atuais; o padrão é `--dry-run`
(só contagens por código, nunca nome nem texto). Com `--apply` só restaura quem ainda está
`rejected` (SPEC-454): vetada/apagada no meio do caminho é pulada e contada em `skipped`.
`--code eval_lore` (SPEC-464 R9) seleciona, em vez disso, as NPC rejeitadas `eval_lore` em que só o
critério `lore` do juiz reprovou (os outros quatro `ok`) e que passam em `validate_schema` hoje.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime

sys.path.insert(0, ".")

from services import shared_pool  # noqa: E402


def _row(entry) -> dict:
    return {
        "entry_id": entry.entry_id,
        "namespace": entry.namespace.value,
        "status": entry.status.value,
        "name": entry.name,
        "region_id": entry.region_id,
        "created_at": entry.created_at.isoformat(),
    }


_FORMAT_FIELDS = {
    "schema_too_long": frozenset({"persona", "appearance", "role"}),
    "schema_bad_id": frozenset({"id"}),
}
_MAX_FINDINGS = 19  # com 20 a lista pode ter sido truncada (`promote_due`)


def _format_only_findings(entry) -> list[str] | None:
    """`["code/field", ...]` se TODO achado da rejeição é de formato; senão None."""
    findings = (entry.evaluation or {}).get("findings")
    if not isinstance(findings, list) or not 1 <= len(findings) <= _MAX_FINDINGS:
        return None
    keys = []
    for item in findings:
        code, field = (item.get("code"), item.get("field")) if isinstance(item, dict) else (0, 0)
        if field not in _FORMAT_FIELDS.get(code, ()):
            return None
        keys.append(f"{code}/{field}")
    return keys


_CRITERIA = ("lore", "uniqueness", "content", "pii", "injection")


def _lore_only_rejection(entry) -> list[str] | None:
    """`["eval_lore/lore"]` se o juiz reprovou SÓ `lore` (SPEC-464 R9); senão None."""
    evaluation = entry.evaluation or {}
    if evaluation.get("code") != "eval_lore":
        return None
    for key in _CRITERIA:
        ok = (evaluation.get(key) or {}).get("ok")
        if ok is not (key != "lore"):  # `lore` precisa ser False; os outros, True
            return None
    return ["eval_lore/lore"]


_SELECTORS = {"format": _format_only_findings, "eval_lore": _lore_only_rejection}


def reprocess(store, *, apply: bool, limit: int | None = None, code: str = "format") -> dict:
    """R14: seleciona (e, com `apply`, restaura) NPC rejeitadas só por formato (ou, com
    `code="eval_lore"`, só pelo critério `lore` do juiz) que hoje passam em `validate_schema`."""
    from services.shared_pool_models import PoolNamespace, PoolStatus
    from services.shared_pool_validators import validate_schema

    select_keys = _SELECTORS[code]
    candidates, by_code = [], {}
    for entry in store.select(namespace=PoolNamespace.NPC, statuses=[PoolStatus.REJECTED]):
        keys = select_keys(entry)
        if keys is None or validate_schema(entry):
            continue
        candidates.append(entry)
        for key in set(keys):
            by_code[key] = by_code.get(key, 0) + 1
    picked = candidates[: max(0, int(limit))] if limit is not None else candidates
    restored, skipped = 0, {"status_changed": 0, "missing": 0}
    if apply:
        for entry in picked:
            reason = _restore_one(store, entry)
            if reason is None:
                restored += 1
            else:
                skipped[reason] += 1
    return {
        "mode": "apply" if apply else "dry-run",
        "candidates": len(candidates),
        "selected": len(picked),
        "restored": restored,
        "skipped": skipped,
        "by_code": dict(sorted(by_code.items())),
    }


def _restore_one(store, entry) -> str | None:
    """Restaura so se ainda `rejected` (SPEC-454: veto do dono vence). None = restaurada."""
    from infrastructure.shared_pool_store import PoolStatusConflict
    from observability.telemetry import log_event
    from services.shared_pool_models import PoolStatus

    try:
        shared_pool.admin_restore(
            store,
            entry.entry_id,
            expect_status=PoolStatus.REJECTED,
            op="reprocess",
            old_code=str((entry.evaluation or {}).get("code", "")),
        )
    except PoolStatusConflict as exc:
        log_event(
            "pool",
            "reprocess_skipped",
            entry_id=entry.entry_id,
            reason="status_changed",
            status=exc.current.value,
        )
        return "status_changed"
    except KeyError:
        log_event("pool", "reprocess_skipped", entry_id=entry.entry_id, reason="missing")
        return "missing"
    return None


def main(argv: list[str] | None = None, store=None) -> int:
    from infrastructure.request_context import system_caller

    # SPEC-441 R14: com `RPG_RLS_STRICT_PRINCIPAL=on` o CLI (sem principal) precisa da marca de
    # sistema, como `scripts/pool_promote.py`; senão `list`/`show` levantariam `RlsScopeError`.
    with system_caller("script:pool_admin"):
        return _main(argv, store)


def _main(argv: list[str] | None, store) -> int:
    parser = argparse.ArgumentParser(prog="pool_admin")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list")
    p_list.add_argument("--status")
    p_list.add_argument("--since")
    for name in ("show", "restore", "retire"):
        sub.add_parser(name).add_argument("entry_id")
    p_veto = sub.add_parser("veto")
    p_veto.add_argument("entry_id")
    p_veto.add_argument("--reason", required=True)
    p_re = sub.add_parser("reprocess")
    mode = p_re.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    p_re.add_argument("--limit", type=int)
    p_re.add_argument("--code", choices=sorted(_SELECTORS), default="format")
    args = parser.parse_args(argv)
    store = store or shared_pool.get_store()

    if args.cmd == "reprocess":
        print(json.dumps(reprocess(store, apply=args.apply, limit=args.limit, code=args.code)))
    elif args.cmd == "list":
        from services.shared_pool_models import PoolStatus

        statuses = [PoolStatus(args.status)] if args.status else None
        since = datetime.fromisoformat(args.since).replace(tzinfo=UTC) if args.since else None
        rows = [
            _row(e)
            for e in store.select(statuses=statuses)
            if since is None or e.created_at >= since
        ]
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    elif args.cmd == "show":
        entry = store.get(args.entry_id)
        if entry is None:
            print("não encontrada", file=sys.stderr)
            return 1
        print(entry.model_dump_json(indent=2, exclude={"embedding", "input_shingles"}))
    elif args.cmd == "veto":
        print(_row(shared_pool.admin_veto(store, args.entry_id, args.reason)))
    elif args.cmd == "restore":
        print(_row(shared_pool.admin_restore(store, args.entry_id)))
    elif args.cmd == "retire":
        print(_row(shared_pool.admin_retire(store, args.entry_id)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
