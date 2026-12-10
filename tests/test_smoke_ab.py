"""SPEC-458 Bloco B: `check_storage` do smoke A/B no contrato atual do Storage (SPEC-224).

O cliente `authenticated` nao le nem escreve `rpg-dynamic`; o backend usa a service role e entrega
URL assinada. Storage simulado por `httpx.MockTransport`; nada de rede, e `time.sleep` e trocado.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

import httpx
import pytest

from scripts.staging import smoke_ab

SERVICE, ANON = "svc-key", "anon-key"
JWT = {"A": "jwt-a", "B": "jwt-b"}
UID_A = "11111111-aaaa-bbbb-cccc-000000000001"
EXPECTED_KEYS = {
    "ok",
    "a_jwt_ok",
    "service_put_status",
    "service_reads_back",
    "a_upload_status",
    "a_read_status",
    "b_read_status",
    "anon_read_status",
    "anon_public_status",
    "a_sign_status",
    "signed_url_works",
    "signed_url_expired_status",
    "cleanup_status",
    "cleanup_verified",
}


class FakeStorage:
    """Storage do contrato atual; cada `quirk` liga um desvio."""

    def __init__(self, *quirks: str):
        self.quirks = set(quirks)
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []
        self.expired = False

    def _who(self, request: httpx.Request) -> str:
        bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
        if bearer == SERVICE:
            return "service"
        return {"jwt-a": "A", "jwt-b": "B"}.get(bearer, "anon")

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = urlparse(str(request.url)).path
        who = self._who(request)
        if path == "/auth/v1/user":
            return httpx.Response(401 if "jwt_invalido" in self.quirks else 200, json={})
        m = re.match(r"/storage/v1/object/(?:(authenticated|public|sign)/)?rpg-dynamic/(.+)", path)
        if not m:
            return httpx.Response(404)
        kind, key = m.group(1), m.group(2)
        if kind == "sign" and request.method == "GET":  # URL assinada (token na query)
            return httpx.Response(200 if not self.expired or "nunca_expira" in self.quirks else 400)
        if request.method == "DELETE":
            if who != "service":
                return httpx.Response(400)
            self.deleted.append(key)
            self.objects.pop(key, None)
            return httpx.Response(200)
        if request.method == "POST" and kind is None:
            return self._upload(who, key, request.content)
        if request.method == "POST":
            return self._sign(who, key)
        return self._read(who, kind, key)

    def _upload(self, who: str, key: str, body: bytes) -> httpx.Response:
        if who == "service" or "upload_cliente" in self.quirks:
            self.objects[key] = body
            return httpx.Response(200)
        return httpx.Response(400, json={"error": "new row violates row-level security policy"})

    def _sign(self, who: str, key: str) -> httpx.Response:
        if who != "service":
            return httpx.Response(400)
        if "assina_falha" in self.quirks:
            return httpx.Response(500)
        return httpx.Response(200, json={"signedURL": f"/object/sign/rpg-dynamic/{key}?token=t"})

    def _read(self, who: str, kind: str | None, key: str) -> httpx.Response:
        if "leitura_500" in self.quirks and who == "B":
            return httpx.Response(500)
        if who == "service" and kind == "authenticated":
            if key in self.objects:
                return httpx.Response(200, content=self.objects[key])
            return self._missing()
        if who == "A" and "a_le_o_proprio" in self.quirks and key in self.objects:
            return httpx.Response(200, content=self.objects[key])
        return httpx.Response(400)

    def _missing(self) -> httpx.Response:
        """Leitura da service role de objeto ausente; o padrao e o corpo real do staging (09/12)."""
        if "sumiu_404" in self.quirks:
            return httpx.Response(404)
        if "sumiu_400_generico" in self.quirks:
            return httpx.Response(400, json={"error": "invalid_request"})
        if "sumiu_400_sem_corpo" in self.quirks:
            return httpx.Response(400)
        if "sumiu_403" in self.quirks:
            return httpx.Response(403)
        return httpx.Response(400, json={"statusCode": "404", "error": "not_found"})


def _ctx(storage: FakeStorage, monkeypatch) -> smoke_ab.Ctx:
    monkeypatch.setattr(smoke_ab.time, "sleep", lambda _s: setattr(storage, "expired", True))
    env = {
        "SUPABASE_URL": "https://x.supabase.co",
        "SUPABASE_SERVICE_ROLE_KEY": SERVICE,
        "SUPABASE_PUBLISHABLE_KEY": ANON,
        "DATABASE_URL": "postgresql://u:p@h/db",
    }
    ctx = smoke_ab.Ctx(env, httpx.Client(transport=httpx.MockTransport(storage.handler)))
    ctx.users = {"A": {"id": UID_A, "jwt": JWT["A"]}, "B": {"id": "uid-b", "jwt": JWT["B"]}}
    return ctx


def test_check_storage_contrato_atual_ok(monkeypatch):
    storage = FakeStorage()
    res = smoke_ab.check_storage(_ctx(storage, monkeypatch))
    assert res["ok"] is True, res
    assert res["a_upload_status"] == 400 and res["a_read_status"] == 400
    assert res["signed_url_works"] is True and res["signed_url_expired_status"] == 400
    assert res["cleanup_verified"] is True
    assert storage.objects == {}  # nada ficou no bucket


@pytest.mark.parametrize(
    ("quirk", "reason"),
    [
        ("upload_cliente", "cliente_nao_negado"),
        ("a_le_o_proprio", "cliente_nao_negado"),
        ("jwt_invalido", "jwt_invalido"),
        ("leitura_500", "cliente_nao_negado"),
        ("assina_falha", "url_assinada"),
        ("nunca_expira", "url_assinada"),
    ],
)
def test_check_storage_reprova_desvio(monkeypatch, quirk, reason):
    storage = FakeStorage(quirk)
    res = smoke_ab.check_storage(_ctx(storage, monkeypatch))
    assert res["ok"] is False and res["reason"] == reason, res
    assert storage.objects == {}  # o que o cliente conseguiu gravar tambem foi apagado


def test_check_storage_limpeza_aceita_404_exato(monkeypatch):
    res = smoke_ab.check_storage(_ctx(FakeStorage("sumiu_404"), monkeypatch))
    assert res["ok"] is True and res["cleanup_verified"] is True, res


@pytest.mark.parametrize("quirk", ["sumiu_400_generico", "sumiu_400_sem_corpo", "sumiu_403"])
def test_check_storage_limpeza_nao_aceita_negacao_generica(monkeypatch, quirk):
    """Revisao da SPEC-458 (P3-1): 400 por outro motivo ou 403 nao provam que o objeto sumiu."""
    storage = FakeStorage(quirk)
    res = smoke_ab.check_storage(_ctx(storage, monkeypatch))
    assert res["cleanup_status"] == 200 and res["cleanup_verified"] is False, res
    assert res["ok"] is False and res["reason"] == "limpeza", res
    assert storage.objects == {}  # o DELETE aconteceu; so a prova de ausencia foi recusada


def test_check_storage_evidencia_so_status_e_booleanos(monkeypatch):
    res = smoke_ab.check_storage(_ctx(FakeStorage(), monkeypatch))
    assert set(res) == EXPECTED_KEYS
    for value in res.values():
        assert isinstance(value, bool | int)
        text = str(value)
        assert not any(t in text for t in (UID_A, "@", "users/", "token=", "http"))


def test_check_storage_limpa_mesmo_com_falha(monkeypatch):
    storage = FakeStorage("upload_cliente")
    inner = storage.handler

    def quebra_na_assinatura(request: httpx.Request) -> httpx.Response:
        if "/object/sign/" in request.url.path and request.method == "POST":
            raise httpx.ConnectError("boom")
        return inner(request)

    storage.handler = quebra_na_assinatura  # type: ignore[method-assign]
    ctx = _ctx(storage, monkeypatch)
    ctx.http = httpx.Client(transport=httpx.MockTransport(quebra_na_assinatura))
    with pytest.raises(httpx.ConnectError):
        smoke_ab.check_storage(ctx)
    assert len(storage.deleted) == 2  # o objeto da service role e o que o cliente gravou
    assert storage.objects == {}
