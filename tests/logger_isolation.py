"""SPEC-434 R3: snapshot/restore do estado dos loggers `rpg` e `rpg.*` entre testes.

`configure_logging` poe `propagate=False` e nivel em `rpg`/`rpg.<area>`; sem restaurar, o estado
vaza para o teste seguinte e o pytest pendura o handler de captura em todo logger com
`propagate=False` (registros chegam duplicados). Sem dependencia de pytest em tempo de import.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

_ROOT = "rpg"


@dataclass(frozen=True)
class LoggerSnap:
    level: int
    propagate: bool
    disabled: bool
    handlers: tuple[logging.Handler, ...]


_DEFAULT = LoggerSnap(logging.NOTSET, True, False, ())


def _is_pytest_handler(handler: logging.Handler) -> bool:
    return type(handler).__module__ == "_pytest.logging"


def _rpg_loggers() -> dict[str, logging.Logger]:
    found = {_ROOT: logging.getLogger(_ROOT)}
    for name, obj in list(logging.root.manager.loggerDict.items()):
        if name.startswith(_ROOT + ".") and isinstance(obj, logging.Logger):
            found[name] = obj
    return found


def snapshot() -> dict[str, LoggerSnap]:
    return {
        name: LoggerSnap(lg.level, lg.propagate, lg.disabled, tuple(lg.handlers))
        for name, lg in _rpg_loggers().items()
    }


def _apply_handlers(lg: logging.Logger, target: LoggerSnap) -> None:
    """Handlers do alvo que nao sao do pytest + os do pytest pendurados agora."""
    wanted = [h for h in target.handlers if not _is_pytest_handler(h)]
    wanted += [h for h in lg.handlers if _is_pytest_handler(h)]
    for h in list(lg.handlers):
        if h not in wanted:
            lg.removeHandler(h)
    for h in wanted:
        if h not in lg.handlers:
            lg.addHandler(h)


def restore(snap: dict[str, LoggerSnap]) -> None:
    for name, lg in _rpg_loggers().items():
        target = snap.get(name, _DEFAULT)
        _apply_handlers(lg, target)
        lg.propagate = target.propagate
        lg.disabled = target.disabled
        lg.level = target.level
    # `Logger.setLevel` limpa o cache de `isEnabledFor` de todos os loggers; atribuir `level` nao.
    logging.getLogger(_ROOT).setLevel(snap.get(_ROOT, _DEFAULT).level)
