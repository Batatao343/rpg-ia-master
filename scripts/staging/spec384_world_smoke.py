"""SPEC-384 D1 (fase 1): smoke real do mundo vivo no staging, um veredito por flag.

Joga uma campanha curta (default 14 turnos reais, teto com ``--max-turns``) que vira pelo menos 1 dia e
procura, de fora, o sinal de que o caminho `on` de cada flag rodou: ``lore_quests``,
``world_quests``, ``rumors``, ``calendar``, ``companion_soul``, ``npc_two_phase`` e
``replan_after`` (R1.2b da SPEC-384). Fontes: ``GET /game/state`` a cada turno, a linha do jogo em
``app.games.state`` (so contagens) e os logs da funcao (``vercel logs --json``) filtrados pelos
``x-vercel-id`` dos proprios turnos. Mapa de sinais: ``docs/spec384/d1-sinais.md``.

Nao liga nem desliga flag e nao escreve nada alem da propria partida de teste (apagada no fim, com a
conta sintetica). A saida guarda so contagens, codigos, nomes de evento e ids; nenhum texto de
narracao, segredo ou valor de ``.env``.

Uso (do checkout que tem ``.env.staging``):
    bash scripts/dev/py.sh -m scripts.staging.spec384_world_smoke --out .tmp/spec384_smoke.json
    bash scripts/dev/py.sh -m scripts.staging.spec384_world_smoke --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any, cast
from uuid import uuid4

import httpx

from scripts.staging import s192
from scripts.staging.e2e_session import _h, stream_turn

FLAGS = (
    "lore_quests",
    "world_quests",
    "rumors",
    "calendar",
    "companion_soul",
    "npc_two_phase",
    "replan_after",
)
DEFAULT_MAX_TURNS = 14
# lore_quests.LORE_KINDS (copiado de proposito: o script nao importa codigo de produto)
LORE_KINDS = frozenset(
    {"cacar_criatura", "entregar_material", "escoltar", "investigar_rumor", "recolher_mortos"}
)
# um `vercel logs --query` por nome; `events_applied` so existe na linha `rpg.turn`
LOG_QUERIES = (
    "world.calendar",
    "rumor.born",
    "rumor.perceived",
    "world_quest.offered",
    "world_quest.shadow_offer",
    "lore_quest.offered",
    "lore_quest.shadow_offer",
    "lore_quest.downgraded",
    "enrich.npc_sheet_completed",
    "enrich.npc_sheet_failed",
    "campaign.replan",
    "campaign.world_replan_trigger",
    "companion_soul.fallback",
    "lore_quests.fallback",
    "events_applied",
)
_TURN_PATHS = ("/game/action/stream", "/game/new")

# (tipo, texto com {npc}/{dest} quando dinamico, flags que a acao tenta provocar)
PLAN: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "explore",
        "Observo ao redor com cuidado e procuro alguém para conversar.",
        ("npc_two_phase",),
    ),
    (
        "talk",
        "Me aproximo da primeira pessoa que vejo, me apresento e pergunto o nome dela.",
        ("npc_two_phase", "companion_soul"),
    ),
    (
        "rumor",
        "Pergunto a essa pessoa se ela ouviu algum rumor ou notícia por aqui.",
        ("rumors",),
    ),
    (
        "work",
        "Pergunto se há algum trabalho, favor ou tarefa que eu possa fazer por aqui.",
        ("world_quests", "lore_quests"),
    ),
    (
        "work_accept",
        "Aceito a tarefa e pergunto por onde devo começar.",
        ("world_quests", "lore_quests"),
    ),
    ("rest", "Descanso um pouco.", ("calendar",)),
    ("rest", "Descanso até o fim do dia.", ("calendar",)),
    ("rest", "Passo a noite descansando.", ("calendar", "rumors")),
    (
        "rumor",
        "Pergunto aos moradores se há novidades ou boatos desde ontem.",
        ("rumors",),
    ),
    (
        "recruit",
        "{npc}, venha comigo: junte-se a mim na jornada.",
        ("companion_soul",),
    ),
    ("rest", "Descanso mais uma vez.", ("calendar", "rumors")),
    ("rest", "Durmo até o amanhecer.", ("calendar", "rumors")),
    ("travel", "Viajo para {dest}.", ("replan_after", "calendar")),
    (
        "talk",
        "Converso com alguém daqui sobre as novidades do lugar e peço notícias.",
        ("rumors", "npc_two_phase", "replan_after"),
    ),
)

# Plano curto so para companion_soul: a relacao sobe no maximo 1 por turno e o recrutamento pede
# relacao >= 7 e 2 conversas, entao o plano conversa com o mesmo NPC antes de cada convite.
PLAN_COMPANION: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "talk",
        "Me aproximo da primeira pessoa que vejo, me apresento e pergunto o nome dela.",
        ("companion_soul",),
    ),
    (
        "bond",
        "Converso com {npc} com calma, ouço a história dela e ofereço ajuda no que precisar.",
        ("companion_soul",),
    ),
    (
        "bond",
        "Divido minha comida com {npc} e agradeço pela companhia.",
        ("companion_soul",),
    ),
    (
        "bond",
        "Ajudo {npc} na tarefa que ela está fazendo, sem pedir nada em troca.",
        ("companion_soul",),
    ),
    (
        "bond",
        "Conto a {npc} de onde vim e pergunto o que ela mais deseja da vida.",
        ("companion_soul",),
    ),
    ("recruit", "{npc}, venha comigo: junte-se a mim na jornada.", ("companion_soul",)),
    (
        "bond",
        "Elogio a coragem de {npc} e prometo dividir com ela tudo o que eu ganhar na estrada.",
        ("companion_soul",),
    ),
    (
        "bond",
        "Defendo {npc} diante dos outros e digo que confio nela.",
        ("companion_soul",),
    ),
    ("recruit", "{npc}, venha comigo: junte-se a mim na jornada.", ("companion_soul",)),
    (
        "bond",
        "Pergunto a {npc} o que achou do caminho até aqui e ouço com atenção.",
        ("companion_soul",),
    ),
)
# Plano para ver rumor e quest de lore na mesma partida. O plano `world` vira so 2 dias (rumor nasce
# com probabilidade por dia) e pede trabalho sem nome, entao o turno pode ir para o narrador e a
# proposta de quest sai como comum (`not_npc`). Aqui o pedido vai ao NPC pelo nome e ha 6 noites.
PLAN_DAYS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "explore",
        "Observo ao redor com cuidado e procuro alguém para conversar.",
        ("npc_two_phase",),
    ),
    (
        "talk",
        "Me aproximo da primeira pessoa que vejo, me apresento e pergunto o nome dela.",
        ("npc_two_phase",),
    ),
    (
        "bond",
        "{npc}, você tem algum trabalho, favor ou tarefa que eu possa fazer por aqui?",
        ("world_quests", "lore_quests"),
    ),
    ("bond", "{npc}, aceito a tarefa. Por onde devo começar?", ("world_quests", "lore_quests")),
    ("rest", "Passo a noite descansando.", ("calendar", "rumors")),
    ("rest", "Durmo até o amanhecer.", ("calendar", "rumors")),
    ("rumor", "Pergunto aos moradores se há novidades ou boatos desde ontem.", ("rumors",)),
    ("rest", "Passo a noite descansando.", ("calendar", "rumors")),
    ("rest", "Durmo até o amanhecer.", ("calendar", "rumors")),
    (
        "rumor",
        "Pergunto a quem encontro se ouviu algum rumor ou notícia nos últimos dias.",
        ("rumors",),
    ),
    ("rest", "Passo a noite descansando.", ("calendar", "rumors")),
    ("rest", "Durmo até o amanhecer.", ("calendar", "rumors")),
    ("bond", "{npc}, o que andam dizendo por aqui? Alguma notícia ou boato novo?", ("rumors",)),
)
PLANS = {"world": PLAN, "companion": PLAN_COMPANION, "days": PLAN_DAYS}

SIGNALS: dict[str, dict[str, str]] = {
    "lore_quests": {
        "signal": "log lore_quest.offered (ou world_quest.offered com kind de lore); quest com world_kind de lore em app.games.state",
        "where": "vercel logs + app.games.state.quests",
    },
    "world_quests": {
        "signal": "log world_quest.offered (kind fora de lore); /game/state quest.side com kind=mundo e deadline_label",
        "where": "vercel logs + GET /game/state quest.side",
    },
    "rumors": {
        "signal": "log rumor.born e rumor.perceived; /game/state world.news com kind noticia|boato",
        "where": "vercel logs + GET /game/state world.news + world_sim.rumor_born_total",
    },
    "calendar": {
        "signal": "/game/state world.date.label e world.season preenchidos depois de virar o dia; log world.calendar mode=on",
        "where": "GET /game/state world.date/season + vercel logs",
    },
    "companion_soul": {
        "signal": "/game/state party[].approval_label (e bond_label); app.games.state.companion_souls",
        "where": "GET /game/state party + app.games.state.companion_souls",
    },
    "npc_two_phase": {
        "signal": "npcs[].sheet_status == 'full' (so o enrich grava); log enrich.npc_sheet_completed; rpg.turn npc_sheets_deferred",
        "where": "app.games.state.npcs + vercel logs",
    },
    "replan_after": {
        "signal": "log campaign.replan com deferred=true; rpg.turn replan_deferred",
        "where": "vercel logs (linha campaign.replan e rpg.turn)",
    },
}


# --- plano ----------------------------------------------------------------------------------


def pick_destination(world_map: dict, start_id: str) -> str:
    """Nome de um local conectado ao inicial e de OUTRA regiao (dispara replan por troca de regiao);
    o de menor tempo de viagem. "" se nao houver."""
    locs = {x.get("id"): x for x in world_map.get("locations", []) if isinstance(x, dict)}
    here = locs.get(start_id) or {}
    times = here.get("travel_times") or {}
    cands = []
    for cid in here.get("connections") or []:
        loc = locs.get(cid) or {}
        if not loc or loc.get("kind") == "interior":
            continue
        if loc.get("region_id") and loc.get("region_id") == here.get("region_id"):
            continue
        cands.append((int(times.get(cid, 1) or 1), str(loc.get("name") or "")))
    return sorted(cands)[0][1] if cands else ""


def render_action(kind: str, text: str, ctx: dict) -> str:
    if kind == "recruit" and not ctx.get("npc"):
        return "Peço a quem está por perto: venha comigo, junte-se a mim."
    if kind == "travel" and not ctx.get("dest"):
        return "Viajo para o povoado vizinho."
    if kind == "bond" and not ctx.get("npc"):
        return "Converso com quem está por perto, ouço com atenção e ofereço ajuda."
    return text.format(npc=ctx.get("npc", ""), dest=ctx.get("dest", ""))


def build_plan(max_turns: int, plan: str = "world") -> list[dict]:
    steps = PLANS[plan]
    n = max(1, min(int(max_turns), len(steps)))
    return [
        {"turn": i + 1, "kind": k, "text": t, "targets": list(f)}
        for i, (k, t, f) in enumerate(steps[:n])
    ]


def dry_run_report(max_turns: int, plan: str = "world") -> dict:
    return {
        "dry_run": True,
        "max_turns": max_turns,
        "plan_name": plan,
        "plan": build_plan(max_turns, plan),
        "expected_signals": {f: SIGNALS[f] for f in FLAGS},
        "network": False,
    }


# --- leitura de estado e banco (puras) ------------------------------------------------------


def summarize_db_state(state: dict) -> dict:
    """So contagens de `app.games.state`; nenhum texto."""
    quests = [q for q in state.get("quests") or [] if isinstance(q, dict)]
    raw_sim = state.get("world_sim")
    sim: dict = raw_sim if isinstance(raw_sim, dict) else {}
    npcs = [n for n in (state.get("npcs") or {}).values() if isinstance(n, dict)]
    souls = state.get("companion_souls")
    return {
        "lore_quests": sum(1 for q in quests if q.get("world_kind") in LORE_KINDS),
        "world_quests": sum(
            1 for q in quests if q.get("world_kind") and q.get("world_kind") not in LORE_KINDS
        ),
        "rumor_born_total": int(sim.get("rumor_born_total", 0) or 0),
        "rumors_in_ledger": len(sim.get("rumors") or []),
        "has_world_sim": bool(sim),
        "shadow_sim_only": bool(state.get("world_sim_shadow")) and not sim,
        "companion_souls": len(souls) if isinstance(souls, dict) else 0,
        "npcs_total": len(npcs),
        "npc_sheet_full": sum(1 for n in npcs if n.get("sheet_status") == "full"),
        "npc_sheet_stub": sum(1 for n in npcs if n.get("sheet_status") == "stub"),
        "pending_npc_memory": len(state.get("pending_npc_memory") or []),
    }


def _world(s: dict) -> dict:
    return s.get("world") or {}


def _day(s: dict) -> int:
    try:
        return int(_world(s).get("day") or 0)
    except (TypeError, ValueError):
        return 0


def days_advanced(states: list[dict]) -> int:
    days = [d for d in (_day(s) for s in states) if d > 0]
    return (max(days) - min(days)) if days else 0


def _ev(events: list[dict], name: str, **where: Any) -> list[dict]:
    return [
        e for e in events if e.get("event") == name and all(e.get(k) == v for k, v in where.items())
    ]


def _verdict(ok: bool | None, status: str, evidence: dict, flag: str) -> dict:
    return {"ok": ok, "status": status, "evidence": evidence, "where": SIGNALS[flag]["where"]}


# --- avaliador de sinais (puro) -------------------------------------------------------------


def _lore(events: list[dict], db: dict) -> dict:
    offered = _ev(events, "lore_quest.offered") + [
        e for e in _ev(events, "world_quest.offered") if e.get("kind") in LORE_KINDS
    ]
    off = _ev(events, "lore_quest.shadow_offer") + _ev(
        events, "lore_quest.downgraded", reason="mode_off"
    )
    ev = {
        "offered_events": len(offered),
        "db_lore_quests": db.get("lore_quests", 0),
        "shadow_or_off_events": len(off),
    }
    if offered or db.get("lore_quests"):
        return _verdict(True, "ok", ev, "lore_quests")
    if off:
        return _verdict(False, "shadow_or_off_seen", ev, "lore_quests")
    return _verdict(None, "not_observed", ev, "lore_quests")


def _world_quests(states: list[dict], events: list[dict], db: dict, lore: dict) -> dict:
    offered = [e for e in _ev(events, "world_quest.offered") if e.get("kind") not in LORE_KINDS]
    api_mundo = max(
        (
            sum(
                1
                for q in (s.get("quest") or {}).get("side") or []
                if isinstance(q, dict) and q.get("kind") == "mundo"
            )
            for s in states
        ),
        default=0,
    )
    shadow = _ev(events, "world_quest.shadow_offer")
    ev = {
        "offered_events": len(offered),
        "db_world_quests": db.get("world_quests", 0),
        "api_mundo_max": api_mundo,
        "shadow_events": len(shadow),
    }
    if offered or db.get("world_quests"):
        return _verdict(True, "ok", ev, "world_quests")
    if lore["ok"]:
        return _verdict(True, "implied_by_lore_chain", ev, "world_quests")
    if shadow:
        return _verdict(False, "shadow_seen", ev, "world_quests")
    return _verdict(None, "not_observed", ev, "world_quests")


def _rumors(states: list[dict], events: list[dict], db: dict) -> dict:
    born = len(_ev(events, "rumor.born")) or db.get("rumor_born_total", 0)
    news = max(
        (
            sum(
                1
                for n in _world(s).get("news") or []
                if isinstance(n, dict) and n.get("kind") in ("noticia", "boato")
            )
            for s in states
        ),
        default=0,
    )
    heard = len(_ev(events, "rumor.perceived")) + news
    ev = {"born": born, "heard": heard, "news_rumor_max": news}
    if born and heard:
        return _verdict(True, "ok", ev, "rumors")
    if born:
        return _verdict(None, "born_not_heard", ev, "rumors")
    return _verdict(None, "not_observed", ev, "rumors")


def _calendar(states: list[dict], events: list[dict]) -> dict:
    days = days_advanced(states)
    dates = [s for s in states if (_world(s).get("date") or {}).get("label")]
    seasons = [s for s in states if (_world(s).get("season") or {}).get("id")]
    modes = sorted({str(e.get("mode")) for e in _ev(events, "world.calendar")})
    ev = {
        "days_advanced": days,
        "states_with_date": len(dates),
        "states_with_season": len(seasons),
        "calendar_event_modes": modes,
    }
    if days < 1:
        return _verdict(None, "no_day_flip", ev, "calendar")
    if modes and modes != ["on"]:
        return _verdict(False, "calendar_event_not_on", ev, "calendar")
    if dates and seasons:
        return _verdict(True, "ok", ev, "calendar")
    return _verdict(False, "date_or_season_missing", ev, "calendar")


def _soul(states: list[dict], db: dict) -> dict:
    party = max((len(s.get("party") or []) for s in states), default=0)
    labels: set[str] = set()
    bonds: set[str] = set()
    for s in states:
        for m in s.get("party") or []:
            if isinstance(m, dict) and m.get("approval_label"):
                labels.add(str(m["approval_label"]))
            if isinstance(m, dict) and m.get("bond_label"):
                bonds.add(str(m["bond_label"]))
    ev = {
        "party_max": party,
        "approval_labels": sorted(labels),
        "bond_labels": sorted(bonds),
        "db_companion_souls": db.get("companion_souls", 0),
    }
    if labels:
        return _verdict(True, "ok", ev, "companion_soul")
    if party:
        return _verdict(False, "companion_without_soul_labels", ev, "companion_soul")
    return _verdict(None, "no_companion_recruited", ev, "companion_soul")


def _two_phase(events: list[dict], db: dict) -> dict:
    done = len(_ev(events, "enrich.npc_sheet_completed"))
    deferred = sum(
        int(e.get("npc_sheets_deferred") or 0)
        for e in _ev(events, "turn")
        if "npc_sheets_deferred" in e
    )
    ev = {
        "sheet_completed_events": done,
        "turn_npc_sheets_deferred": deferred,
        "db_sheet_full": db.get("npc_sheet_full", 0),
        "db_sheet_stub": db.get("npc_sheet_stub", 0),
        "sheet_failed_events": len(_ev(events, "enrich.npc_sheet_failed")),
    }
    if done or deferred or db.get("npc_sheet_full"):
        return _verdict(True, "ok", ev, "npc_two_phase")
    if db.get("npc_sheet_stub"):
        return _verdict(None, "stub_never_completed", ev, "npc_two_phase")
    return _verdict(None, "no_npc_introduced_by_narrator", ev, "npc_two_phase")


def _replan(events: list[dict]) -> dict:
    replans = _ev(events, "campaign.replan")
    deferred = [e for e in replans if e.get("deferred") is True]
    inline = [e for e in replans if not e.get("deferred")]
    legacy = [e for e in inline if e.get("reason") != "first_plan"]
    turn_marks = sum(
        int(e.get("replan_deferred") or 0) for e in _ev(events, "turn") if "replan_deferred" in e
    )
    ev = {
        "deferred_replans": len(deferred),
        "turn_replan_deferred": turn_marks,
        "inline_first_plan": len(inline) - len(legacy),
        "inline_other_reasons": len(legacy),
        "world_replan_triggers": len(_ev(events, "campaign.world_replan_trigger")),
    }
    if deferred or turn_marks:
        return _verdict(True, "ok", ev, "replan_after")
    if legacy:
        return _verdict(False, "legacy_inline_path_ran", ev, "replan_after")
    return _verdict(None, "no_replan_provoked", ev, "replan_after")


def evaluate_flags(states: list[dict], events: list[dict], db: dict) -> dict[str, dict]:
    """Veredito por flag: `ok` True (sinal do `on` visto), False (sinal de off/shadow/legado visto)
    ou None (nao provado: nao e elegibilidade). Entradas: snapshots de /game/state, eventos de log
    ja filtrados pelos turnos do smoke e `summarize_db_state`."""
    lore = _lore(events, db)
    return {
        "lore_quests": lore,
        "world_quests": _world_quests(states, events, db, lore),
        "rumors": _rumors(states, events, db),
        "calendar": _calendar(states, events),
        "companion_soul": _soul(states, db),
        "npc_two_phase": _two_phase(events, db),
        "replan_after": _replan(events),
    }


# --- E/S ------------------------------------------------------------------------------------


def _capture_ids(c: httpx.Client, ids: list[str]) -> None:
    def hook(r: httpx.Response) -> None:
        if r.request.url.path in _TURN_PATHS:
            ids.append(r.headers.get("x-vercel-id", "").split("::")[-1])

    c.event_hooks["response"] = [hook]


def _fetch_events(env: dict, since_min: int, request_ids: set[str]) -> list[dict]:
    from scripts.staging.jev_shadow_measure import fetch_shadow_logs

    out: list[dict] = []
    for name in LOG_QUERIES:
        rows = fetch_shadow_logs(env, f"{since_min}m", name)
        out += [r for r in rows if r.get("request_id") in request_ids]
    return out


def _read_game(env: dict, game_id: str) -> tuple[dict, dict]:
    def fn(conn):
        row = conn.execute("select state from app.games where id::text=%s", (game_id,)).fetchone()
        jobs = conn.execute(
            "select kind, status, count(*) as n from app.jobs where game_id::text=%s group by 1,2",
            (game_id,),
        ).fetchall()
        return row, jobs

    found = s192.query(env, fn)
    row = cast("dict[str, Any]", found[0] or {})  # `s192.query` abre a conexao com dict_row
    jobs = cast("list[dict[str, Any]]", found[1])
    summary = summarize_db_state(row.get("state") or {})
    return summary, {f"{j['kind']}:{j['status']}": int(j["n"]) for j in jobs}


def _new_body(origins: dict) -> dict:
    return {
        "name": "Spec384 Mundo",
        "race": origins["races"][0]["name"],
        "class_name": "Devoto do Abismo",
        "region": origins["regions"][0]["name"],
        "level": 1,
        "action_id": str(uuid4()),
    }


def _npc_in_scene(state: dict) -> str:
    npcs = [n for n in state.get("npcs") or [] if isinstance(n, dict) and n.get("name")]
    scene = [n for n in npcs if n.get("in_scene")]
    return str((scene or npcs or [{}])[0].get("name") or "")


def _play(c: httpx.Client, base: str, csrf: str, gid: str, plan: list[dict], ids: list[str]):
    """Joga o plano; devolve (turnos, snapshots de /game/state, contagem de 5xx)."""
    turns, states, e5xx = [], [], 0
    world_map = c.get(f"{base}/data/map").json()
    ctx: dict = {}
    for step in plan:
        if step["kind"] == "travel" and states:
            ctx["dest"] = pick_destination(world_map, str(_world(states[0]).get("location_id")))
        text = render_action(step["kind"], step["text"], ctx)
        row = stream_turn(c, base, csrf, gid, text, str(uuid4()))
        e5xx += int(row["status"] >= 500)
        r = c.get(f"{base}/game/state", params={"game_id": gid})
        e5xx += int(r.status_code >= 500)
        st = r.json() if r.status_code == 200 else {}
        states.append(st)
        ctx["npc"] = ctx.get("npc") or _npc_in_scene(st)
        turns.append(
            {
                k: row[k]
                for k in ("status", "has_done", "has_error", "turn_count", "narration_chars")
            }
            | {"turn": step["turn"], "kind": step["kind"], "party": len(st.get("party") or [])}
        )
    return turns, states, e5xx


def run(base: str, env: dict, max_turns: int, skip_logs: bool = False, plan: str = "world") -> dict:
    admin = s192.Admin(env)
    out: dict = {"base": base, "at": s192.now_iso(), "max_turns": max_turns, "plan": plan}
    user, gid, ids = admin.create_user(), "", []
    c = httpx.Client(timeout=60, follow_redirects=False, transport=httpx.HTTPTransport(retries=3))
    t0 = time.time()
    try:
        out["git_sha"] = (c.get(f"{base}/health").json() or {}).get("git_sha")
        r = s192.app_login(c, base, user)
        csrf = (
            (r.json() if r.status_code == 200 else {}).get("csrf_token")
            or c.cookies.get("rpg_csrf")
            or ""
        )
        _capture_ids(c, ids)
        origins = json.loads((s192.common.ROOT / "data" / "origins.json").read_text("utf-8"))
        r = c.post(f"{base}/game/new", headers=_h(base, csrf), json=_new_body(origins), timeout=180)
        gid = (r.json() if r.status_code == 200 else {}).get("game_id", "")
        if not gid:
            raise RuntimeError(f"new game failed: {r.status_code}")
        turns, states, e5xx = _play(c, base, csrf, gid, build_plan(max_turns, plan), ids)
        out.update(turns=turns, errors_5xx=e5xx + int(r.status_code >= 500))
        db, jobs = _read_game(env, gid)
        events: list[dict] = []
        if not skip_logs:
            time.sleep(20)  # a ingestao de logs da Vercel atrasa alguns segundos
            events = _fetch_events(env, int((time.time() - t0) / 60) + 3, {i for i in ids if i})
        out.update(_summary(states, events, db, jobs, skip_logs))
    finally:
        out["cleanup"] = _cleanup(env, admin, user, gid)
    return out


def _summary(states, events, db, jobs, skip_logs: bool) -> dict:
    flags = evaluate_flags(states, events, db)
    turn_lines = _ev(events, "turn")
    return {
        "flags": flags,
        "all_ok": all(v["ok"] is True for v in flags.values()),
        "days_advanced": days_advanced(states),
        "logs_read": not skip_logs,
        "turn_log_lines": len(turn_lines),
        "turn_log_errors": sum(1 for e in turn_lines if e.get("error")),
        "db": db,
        "jobs": jobs,
        "event_counts": {
            n: len(_ev(events, n))
            for n in sorted({e.get("event") for e in events if e.get("event")})
        },
    }


def _cleanup(env: dict, admin: Any, user: dict, gid: str) -> dict:
    out: dict = {}
    if gid:
        try:
            out["games_deleted"] = s192.query(
                env,
                lambda conn: (
                    conn.execute("delete from app.games where id::text=%s", (gid,)).rowcount
                ),
            )
        except Exception as exc:  # noqa: BLE001
            out["games_error"] = type(exc).__name__
    out["user_delete_status"] = admin.delete_user(user["id"])
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--base", default=s192.BASE)
    ap.add_argument("--out", default=None, help="arquivo .json de saida")
    ap.add_argument("--max-turns", type=int, default=DEFAULT_MAX_TURNS, help="teto de custo")
    ap.add_argument(
        "--skip-logs", action="store_true", help="nao le `vercel logs` (so estado e banco)"
    )
    ap.add_argument("--dry-run", action="store_true", help="mostra plano e sinais; sem rede")
    ap.add_argument(
        "--plan",
        choices=sorted(PLANS),
        default="world",
        help="`companion`: plano curto so para companion_soul; `days`: trabalho pedido ao NPC "
        "pelo nome e 6 noites, para ver rumor e quest de lore na mesma partida",
    )
    a = ap.parse_args(argv)
    if a.dry_run:
        print(json.dumps(dry_run_report(a.max_turns, a.plan), ensure_ascii=False, indent=2))
        return 0
    res = run(a.base, s192.load_env(), a.max_turns, a.skip_logs, a.plan)
    path = s192.common.write_evidence("spec384_world_smoke", res, a.out)
    print(
        json.dumps(
            {
                k: res.get(k)
                for k in ("git_sha", "all_ok", "errors_5xx", "turn_log_errors", "cleanup")
            }
        )
    )
    print(json.dumps({f: v["ok"] for f, v in res.get("flags", {}).items()}))
    print(f"evidence: {path}")
    return 0 if res.get("flags") and res.get("errors_5xx") == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
