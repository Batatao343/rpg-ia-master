"""Harness do golden de nos da SPEC-382 (refatoracao pura de storyteller/combate).

Grava, por caso, o hash de: (a) dict devolvido, (b) estado de entrada apos a chamada (mutacao
in-place), (c) eventos de observabilidade (`rpg.*` + `record_step`), (d) arquivos escritos em
`tmp_path`. Os casos vivem em `spec382_node_cases.py`; o fixture e gravado UMA vez (Etapa 1).
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import logging
import os
import random
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

GOLDEN = Path(__file__).parent / "fixtures" / "spec382_node_golden.json"
DUMP_ENV = "SPEC382_DUMP"  # pasta: grava o texto normalizado de cada parte (diff de depuracao)

# Campos instaveis (uuid/relogio/latencia) removidos antes do hash; lista fechada na Etapa 1.
VOLATILE_KEYS = {"request_id", "trace_id", "span_id", "ts", "timestamp", "latency_ms", "elapsed_ms"}
_HEX_RE = re.compile(r"(?<![0-9A-Za-z])(?=[0-9a-f]*\d)[0-9a-f]{8,32}(?![0-9A-Za-z])")
# SPEC-434 R1: ids aleatorios (`uuid4().hex[:8]`) sem nenhum digito escapam do `_HEX_RE` (1 em 2.557
# por id). Mascara por chave (`id`/`*_id`) e por prefixo (`dyn_`, `dyn_rule_`) ANTES do `_HEX_RE`;
# o lookahead dele fica, senao palavras so de a-f (`cabecada`) seriam mascaradas no texto livre.
_ID_VALUE_RE = re.compile(r'("(?:id|[A-Za-z0-9_]*_id)": ?")[0-9a-f]{8,32}(")')
_ID_PREFIX_RE = re.compile(r"\b(dyn_(?:rule_)?)[0-9a-f]{8,12}(?![0-9A-Za-z])")
_ID_KEY_RE = re.compile(r"(?:id|.*_id)")
_WHOLE_HEX_RE = re.compile(r"[0-9a-f]{8,32}")
FAIL_DUMP_DIR = Path(__file__).resolve().parents[1] / ".tmp" / "spec382-dump"


def mask_hex(text: str) -> str:
    text = _ID_VALUE_RE.sub(r"\1<hex>\2", text)
    text = _ID_PREFIX_RE.sub(r"\1<hex>", text)
    return _HEX_RE.sub("<hex>", text)


def norm(obj: Any) -> Any:
    """Valor serializavel e estavel (mensagens -> (tipo, content); sets ordenados)."""
    if hasattr(obj, "model_dump"):
        return {"__model__": type(obj).__name__, **norm(obj.model_dump())}
    if hasattr(obj, "content") and hasattr(obj, "type") and not isinstance(obj, dict):
        return ["msg", type(obj).__name__, norm(obj.content)]
    if isinstance(obj, dict):
        return {
            mask_hex(str(k)): _norm_dict_value(k, v)
            for k, v in obj.items()
            if str(k) not in VOLATILE_KEYS
        }
    if isinstance(obj, (list, tuple)):
        return [norm(v) for v in obj]
    if isinstance(obj, (set, frozenset)):
        return sorted((norm(v) for v in obj), key=lambda v: json.dumps(v, sort_keys=True))
    if isinstance(obj, float):
        return round(obj, 9)
    if isinstance(obj, str):
        return mask_hex(obj)
    if isinstance(obj, (int, bool)) or obj is None:
        return obj
    return repr(obj)


def _norm_dict_value(key: Any, value: Any) -> Any:
    """R1.3: valor hex inteiro de chave `id`/`*_id` e mascarado mesmo sem digito."""
    if (
        isinstance(key, str)
        and isinstance(value, str)
        and _ID_KEY_RE.fullmatch(key)
        and _WHOLE_HEX_RE.fullmatch(value)
    ):
        return "<hex>"
    return norm(value)


def dumps(obj: Any) -> str:
    return json.dumps(norm(obj), ensure_ascii=False, sort_keys=True, default=str, indent=0)


def key_orders(results: list[Any]) -> list[Any]:
    """Ordem de insercao das chaves de cada resultado e de todo dict de rodada (`logs` lista).

    So esses: dicts internos nascidos de `frozenset` (ex.: `modifiers` de
    `conflict_scene._TACTICAL_MODIFIERS`) mudam de ordem com `PYTHONHASHSEED`.
    """
    rows: list[Any] = []

    def walk(obj: Any, top: bool) -> None:
        if isinstance(obj, dict):
            if top or isinstance(obj.get("logs"), list):
                rows.append([str(k) for k in obj if str(k) not in VOLATILE_KEYS])
            for v in obj.values():
                walk(v, False)
        elif isinstance(obj, (list, tuple)):
            for v in obj:
                walk(v, False)

    for res in results:
        walk(res, True)
    return rows


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


class _Sink(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.rows: list[list[str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith("rpg"):
            msg = mask_hex(record.getMessage())
            if "llm.mock_selected" in msg:  # aviso uma-vez-por-processo: depende da ordem dos casos
                return
            msg = re.sub(r'"(?:' + "|".join(VOLATILE_KEYS) + ')": ?[^,}]+', '"<v>"', msg)
            self.rows.append([record.name, record.levelname, msg])


class Recorder:
    """Acumula as quatro partes de um caso (varias chamadas de no por caso).

    `strict=True` (Sol P2-1, antes da Etapa 3) acrescenta duas partes sensiveis a ordem:
    `calls` (sequencia de fases do `_run_round`, `spec382_phase_spy`) e `order` (ordem de
    insercao das chaves do resultado e dos dicts de rodada, que `sort_keys` esconde). As cinco partes antigas nao
    mudam de formato.
    """

    def __init__(self, monkeypatch, tmp_path: Path, *, strict: bool = False) -> None:
        self.mp, self.tmp = monkeypatch, tmp_path
        self.strict = strict
        self.calls: list[Any] = []
        self.parts: dict[str, str] = {}
        if strict:
            from tests import spec382_phase_spy

            spec382_phase_spy.install(monkeypatch, self.calls)
        self.results: list[Any] = []
        self.states: list[Any] = []
        self.events: list[Any] = []
        self.trace: list[Any] = []
        self.sink = _Sink()
        from services import mechanics_trace

        orig = mechanics_trace.record_step
        trace = self.trace

        def spy(kind, *a, **kw):
            trace.append([kind, norm(kw.get("actor")), norm(kw.get("reason"))])
            return orig(kind, *a, **kw)

        monkeypatch.setattr(mechanics_trace, "record_step", spy)
        root = logging.getLogger()
        self._old_level = root.level
        root.addHandler(self.sink)
        root.setLevel(logging.DEBUG)
        # outros testes do mesmo processo mudam nivel/propagacao dos loggers rpg.*: normaliza
        monkeypatch.setattr(logging.root.manager, "disable", logging.NOTSET)
        for name in [
            "rpg",
            *[n for n in list(logging.root.manager.loggerDict) if n.startswith("rpg.")],
        ]:
            lg = logging.getLogger(name)
            monkeypatch.setattr(lg, "level", logging.DEBUG)
            monkeypatch.setattr(lg, "propagate", True)
            monkeypatch.setattr(lg, "disabled", False)
        from agents import combat

        monkeypatch.setattr(combat, "_OUTCOME_BUDGET_S", 600.0, raising=False)

    def close(self) -> None:
        root = logging.getLogger()
        root.removeHandler(self.sink)
        root.setLevel(self._old_level)

    def call(self, fn: Callable[[Any], Any], state: dict, *, seed: int = 1) -> Any:
        random.seed(seed)
        try:
            result = fn(state)
        except Exception as exc:  # noqa: BLE001 - o no nunca deveria levantar; se levantar, e parte do oraculo
            result = {"__raised__": type(exc).__name__}
        self.results.append(copy.deepcopy(result))
        self.states.append(state)
        return result

    def files(self) -> list[list[str]]:
        rows = []
        for p in sorted(self.tmp.rglob("*")):
            if p.is_file():
                rel = p.relative_to(self.tmp).as_posix()
                raw = p.read_bytes()
                with contextlib.suppress(UnicodeDecodeError):  # texto: uuid varia por execucao
                    raw = mask_hex(raw.decode("utf-8")).encode("utf-8")
                rows.append([rel, hashlib.sha256(raw).hexdigest()[:12]])
        return rows

    def digest(self, name: str) -> dict[str, str]:
        self.events.extend(self.sink.rows)
        parts = {
            "result": dumps(self.results),
            "state": dumps(self.states),
            "events": dumps(self.events),
            "trace": dumps(self.trace),
            "files": dumps(self.files()),
        }
        if self.strict:
            parts["calls"] = dumps(self.calls)
            parts["order"] = dumps(key_orders(self.results))
        self.parts = parts
        dump = os.getenv(DUMP_ENV)
        if dump:
            out = Path(dump)
            out.mkdir(parents=True, exist_ok=True)
            for key, text in parts.items():
                (out / f"{name}.{key}.txt").write_text(text, encoding="utf-8")
        return {k: sha(v) for k, v in parts.items()}


def load_golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {}


def save_golden(data: dict) -> None:
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    GOLDEN.write_text(
        json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
