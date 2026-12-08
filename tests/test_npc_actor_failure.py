"""SPEC-437 R1-R5 / I1 / I5: falha do ator de NPC não vira fala nem grava o turno."""

from __future__ import annotations

import json
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage

import agents.npc as npc
import persistence
from services.narration_unavailable import NarrationUnavailable
from tests.fakes.scripted_llm import ScriptedLLM, patch_get_llm
from tests.spec301_support import at, make_state

NPC_NAME = "Brunna Ponte-Alta"
DETAIL = (
    "A resposta do personagem não chegou: o serviço de IA falhou agora. "
    "Sua ação não foi registrada; tente de novo."
)


def _npc_state():
    st_ = at(make_state(), "na_anel_dourado")
    st_["npcs"][NPC_NAME] = {
        "id": "npc_brunna_ponte_alta",
        "name": NPC_NAME,
        "role": "Barqueira",
        "persona": "Seca.",
        "location": "Anel de Ferro",
        "in_scene": True,
        "relationship": 5,
        "memory": [],
        "home_location_id": "na_anel_dourado",
    }
    st_["messages"] = [HumanMessage(content="Brunna, você viu o barco?")]
    st_["active_npc_name"] = NPC_NAME
    return st_


@pytest.fixture()
def events(monkeypatch):
    seen: list[tuple] = []
    monkeypatch.setattr(npc, "_log_event", lambda *a, **k: seen.append((a, k)))
    monkeypatch.setattr(npc, "RAG_AVAILABLE", False)
    return seen


def test_ator_levanta_narration_unavailable(monkeypatch, events):
    patch_get_llm(monkeypatch, ScriptedLLM.failing(), npc)
    with pytest.raises(NarrationUnavailable) as info:
        npc.npc_actor_node(_npc_state())
    assert info.value.node == "npc"
    failed = [k for a, k in events if a[:2] == ("npc", "actor_failed")]
    assert failed and failed[0]["error"] == "NarrationUnavailable"


def test_ator_relanca_excecao_do_corpo(monkeypatch, events):
    resp = npc.NPCResponse(
        dialogue="Apresente-se.", action_description="Assente.", memory_update="x"
    )
    patch_get_llm(monkeypatch, ScriptedLLM({npc.NPCResponse: resp}, repeat_last=True), npc)

    def boom(*_a, **_k):
        raise KeyError("missao")

    monkeypatch.setattr(npc.quest_log, "sync_npc_delivery", boom)
    with pytest.raises(KeyError):
        npc.npc_actor_node(_npc_state())
    assert any(a[:2] == ("npc", "actor_failed") and k["error"] == "KeyError" for a, k in events)


@pytest.mark.parametrize("injetado", ["provedor", "excecao"])
def test_ator_nunca_devolve_reticencias(monkeypatch, events, injetado):
    if injetado == "provedor":
        patch_get_llm(monkeypatch, ScriptedLLM.failing(), npc)
    else:
        patch_get_llm(monkeypatch, ScriptedLLM({npc.NPCResponse: RuntimeError("x")}), npc)
    with pytest.raises(Exception) as info:  # noqa: PT011 - o ponto é que NÃO devolve mensagem
        npc.npc_actor_node(_npc_state())
    assert isinstance(info.value, (NarrationUnavailable, RuntimeError))


# --- API (perfil legacy): turno falho é atômico e devolve 503 honesto ------------------------
@pytest.fixture()
def client(monkeypatch):
    import api

    monkeypatch.setenv("RPG_RATE_LIMIT", "0")
    monkeypatch.setenv("RPG_ROUTER_DETERMINISTIC_NPC", "on")
    api._rate_hits.clear()
    return TestClient(api.app)


def _new_game_with_npc(client) -> str:
    body = {
        "name": "Atomico",
        "race": "Humano",
        "class_name": "Sangromante",
        "region": "Nova Arcádia",
        "level": 1,
    }
    gid = client.post("/game/new", json=body).json()["game_id"]
    path = persistence.save_path(gid)
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    loc = (data.get("world") or {}).get("current_location_id") or "nova_arcadia"
    data.setdefault("npcs", {})[NPC_NAME] = {
        "id": "npc_brunna_ponte_alta",
        "name": NPC_NAME,
        "role": "Barqueira",
        "persona": "Seca.",
        "location": loc,
        "in_scene": True,
        "relationship": 5,
        "memory": [],
        "home_location_id": loc,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return gid


def _snapshot(client, gid: str) -> tuple[bytes, float, object]:
    path = persistence.save_path(gid)
    with open(path, "rb") as fh:
        raw = fh.read()
    return (
        raw,
        os.stat(path).st_mtime_ns,
        client.get("/game/history", params={"game_id": gid}).json(),
    )


def _sse_error(text: str) -> dict:
    blocks = [b for b in text.split("\n\n") if b.startswith("event: error")]
    assert blocks, text
    return json.loads(blocks[0].split("data: ", 1)[1])


@pytest.mark.parametrize("via", ["post", "sse"])
def test_npc_rotas_esgotadas_nao_gravam_turno(client, monkeypatch, via):
    gid = _new_game_with_npc(client)
    patch_get_llm(monkeypatch, ScriptedLLM.failing(), npc)
    monkeypatch.setattr(npc, "RAG_AVAILABLE", False)
    before = _snapshot(client, gid)
    payload = {
        "input_text": "Brunna, você viu o barco?",
        "game_id": gid,
        "action_id": str(uuid.uuid4()),
    }
    if via == "post":
        r = client.post("/game/action", json=payload)
        assert r.status_code == 503, r.text
        assert r.json()["code"] == "narration_unavailable"
        assert r.json()["detail"] == DETAIL
    else:
        with client.stream("POST", "/game/action/stream", json=payload) as r:
            text = "".join(r.iter_text())
        err = _sse_error(text)
        assert err["error_code"] == "narration_unavailable" and err["code"] == 503
        assert err["detail"] == DETAIL
    assert _snapshot(client, gid) == before
    assert '"..."' not in _snapshot(client, gid)[0].decode("utf-8")


def test_turno_falho_nao_vaza_texto_da_excecao(client, monkeypatch):
    gid = _new_game_with_npc(client)
    patch_get_llm(
        monkeypatch, ScriptedLLM({npc.NPCResponse: RuntimeError("SEGREDO-NA-EXCECAO")}), npc
    )
    monkeypatch.setattr(npc, "RAG_AVAILABLE", False)
    r = client.post(
        "/game/action",
        json={
            "input_text": "Brunna, você viu o barco?",
            "game_id": gid,
            "action_id": str(uuid.uuid4()),
        },
    )
    assert r.status_code == 500 and r.json()["code"] == "internal_turn_error"
    assert "SEGREDO-NA-EXCECAO" not in r.text


# --- R7: erro depois da narração segue o fluxo "não salvo" + "Tentar de novo" ------------------
def _presenter():
    from unittest.mock import MagicMock

    from routes.sse_core import _Presenter

    pres = _Presenter(MagicMock(), {}, "npc_actor", lambda *a, **k: None)
    pres.token_mode = "on"  # noqa: S105  # nome de modo da flag, nao e segredo
    return pres


def _error_payload(pres) -> dict:
    from services.error_codes import turn_http_error
    from services.narration_unavailable import NarrationUnavailable

    exc = turn_http_error(NarrationUnavailable("npc"))
    payload = {"detail": exc.detail, "code": exc.status_code, "error_code": exc.code}
    out = "".join(pres.on_error("http", payload))
    return json.loads(out.split("data: ", 1)[1])


def test_reset_depois_de_tokens_zera_narrative_shown():
    pres = _presenter()
    "".join(pres.on_delta({"text": "Brunna olha "}))
    "".join(pres.on_reset())  # rotas esgotadas (narrative_sink): o texto some do cliente
    assert "narrative_shown" not in _error_payload(pres)


def test_narracao_antecipada_ja_emitida_marca_narrative_shown():
    pres = _presenter()
    pres.emitted_text = "Brunna olha o rio."
    assert _error_payload(pres)["narrative_shown"] is True
