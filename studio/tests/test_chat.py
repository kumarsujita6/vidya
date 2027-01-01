import json
import time
from threading import Event
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app import chat_auth as a


@pytest.fixture
def login(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cfg = {
        "issuer": a.ISSUER,
        "jwks_uri": a.ISSUER + "/.well-known/jwks.json",
        "revocation_endpoint": a.ISSUER + "/revoke",
    }
    response = {}

    def fake(req):
        path = req.url.path
        if path.endswith("configuration"):
            return httpx.Response(200, json=cfg)
        if path.endswith(".json"):
            return httpx.Response(
                200,
                json={
                    "keys": [
                        dict(
                            jwt.algorithms.RSAAlgorithm.to_jwk(
                                key.public_key(), as_dict=True
                            ),
                            kid="key",
                        )
                    ]
                },
            )
        if path == "/revoke":
            return httpx.Response(200)
        assert str(req.url) == a.TOKEN
        return httpx.Response(response.get("status", 200), json=response)

    auth = a.ChatGPTAuthService(
        tmp_path, httpx.Client(transport=httpx.MockTransport(fake))
    )

    def attempt(ref="", sub="one", client="issued", nonce=None):
        urls = []
        auth.begin(ref, lambda u: urls.append(u) or True)
        s = auth.pending
        q = parse_qs(urlsplit(urls[0]).query)
        assert (
            q["resource"] == [a.API]
            and q["nonce"] == [s.nonce]
            and q["scope"] == [a.SCOPES]
        )
        assert q["redirect_uri"] == [s.uri] and q["state"] == [s.state]
        assert q["code_challenge_method"] == ["S256"] and q["client_id"] == (
            [client] if ref else [a.NEW]
        )
        assert ("agent_name_hint" in q) == (not ref)
        now = int(time.time())
        token = jwt.encode(
            {
                "sub": sub,
                "aud": client,
                "exp": now + 300,
                "iat": now,
                "nonce": nonce or s.nonce,
                "iss": a.ISSUER,
            },
            key,
            algorithm="RS256",
            headers={"kid": "key"},
        )
        response.update(
            id_token=token,
            token_type="Bearer",
            scope=a.SCOPES,
            expires_in=3600,
            access_token="synthetic-bearer",
            refresh_token="synthetic-renew",
        )
        return s.uri + "?state=" + s.state + "&code=fixture&client_id=" + client

    return auth, attempt, response


def call(url):
    return httpx.get(url, trust_env=False).status_code


def test_callback(login, tmp_path):
    auth, attempt, _ = login
    url = attempt()
    assert call(url.replace("state=", "state=x")) == 400
    assert call(url.replace("/auth/", "/other/")) == 400
    assert call(url) == 200
    ref = auth.vault.selected
    assert auth.token(ref) == "synthetic-bearer"
    if auth.vault.persistent:
        assert b"synthetic" not in auth.vault.path.read_bytes()
        assert a.Vault(tmp_path).selected == ref
    assert call(attempt(ref, "wrong")) == 400
    assert auth.vault.selected == ref
    assert call(attempt(sub="two", client="client-two")) == 200
    assert auth.vault.selected != ref
    with pytest.raises(ValueError):
        auth.token(ref)
    assert call(attempt(ref)) == 200
    auth.disconnect(ref)
    assert not auth.vault.selected and "refresh" not in auth.vault.accounts[ref]


def test_refresh_expiry_and_cancel(login):
    auth, attempt, d = login
    assert call(attempt(nonce="bad")) == 400
    attempt()
    auth.pending.deadline = 0
    auth.cancel()
    assert call(attempt()) == 200
    ref = auth.vault.selected
    auth.vault.accounts[ref]["expires"] = 1
    d.update(status=400, error="invalid_grant")
    with pytest.raises(ValueError, match="refresh failed"):
        auth.token(ref)
    assert not auth.vault.selected


def test_memory_only(monkeypatch, tmp_path):
    def fail(*args):
        raise OSError

    monkeypatch.setattr(a, "dpapi", fail)
    vault = a.Vault(tmp_path)
    vault.save()
    assert not vault.persistent and not vault.path.exists()


from app import chatgpt as g


def test_catalogue_and_fields(login):
    auth, attempt, _ = login
    assert call(attempt()) == 200
    ref = auth.vault.selected

    def fake(req):
        assert str(req.url) == a.API + "/models"
        return httpx.Response(
            200,
            json={
                "models": [
                    {"slug": g.ASTRA, "display_name": "Astra", "visibility": "list"},
                    {"visibility": "hidden"},
                ]
            },
        )

    auth.http = httpx.Client(transport=httpx.MockTransport(fake))
    provider = g.OpenAIChatGPTProvider(auth)
    assert provider.id == "openai_siwc" and len(provider.discover()) == 1

    def build(m, e):
        return provider.build(
            ref, m, e, "teach", "sample", {"x": b"image"}, g.SMOKE_SCHEMA
        )

    body = build(g.ASTRA, "medium")
    assert body["stream"] and not body["store"] and set(body) == g.ALLOWED
    assert "image_url" in body["input"][0]["content"][-1]
    with pytest.raises(ValueError):
        build("helium", "low")
    with pytest.raises(ValueError):
        build(g.ASTRA, "unlisted")
    auth.models = []
    with pytest.raises(ValueError):
        build(g.ASTRA, "low")
    assert "secret" not in str(g.problem(401, {"detail": "secret"}, {}))


@pytest.mark.parametrize(
    "kind,state",
    [
        ("response.incomplete", "Incomplete"),
        ("response.failed", "Rate limited"),
        ("response.created", "Ambiguous"),
        ("response.refusal.delta", "Failed"),
    ],
)
def test_terminal(kind, state):
    r = {"error": {"code": "subscription_sharing_usage_limit_exceeded"}}
    with pytest.raises(g.Issue) as exc:
        g.collect(events(kind, r), Event(), {})
    assert exc.value.state == state


def events(kind, r):
    return ["data: " + json.dumps({"type": kind, "response": r}), ""]


def test_stream():
    r = {
        "status": "completed",
        "model": g.ASTRA,
        "usage": {
            "input_tokens": 12,
            "output_tokens": 7,
            "total_tokens": 19,
            "output_tokens_details": {"reasoning_tokens": 3},
        },
    }
    lines = [
        'data: {"type":"response.output_text.delta","delta":"ok"}',
        "",
        *events("response.completed", r),
    ]
    assert g.collect(lines, Event(), {}) == (
        "ok",
        {"input": 12, "output": 7, "reasoning": 3, "total": 19},
    )
    for invalid in [
        ["data: {", ""],
        events("response.completed", {**r, "model": "wrong"}),
        ["data: [DONE]", ""],
    ]:
        with pytest.raises(g.Issue):
            g.collect(invalid, Event(), {})


def test_partial():
    from app.academic import unpack

    row = {
        "sectionId": 1,
        "blocks": [],
        "unresolved": [3],
        "continuation": False,
        "findings": [],
    }
    data = json.dumps({"sections": [row, {"sectionId": 2}]})
    assert list(unpack("```json\n" + data + "\n```", [1, 2])) == [1]
    with pytest.raises(ValueError):
        unpack(data, [2, 1])


def test_mock_responses_http(login):
    auth, attempt, _ = login
    assert call(attempt()) == 200
    ref = auth.vault.selected
    auth.models = [{"slug": g.ASTRA, "name": "Astra"}]
    calls = []

    def fake(req):
        calls.append(req.method)
        assert (
            str(req.url) == a.API + "/responses"
            and req.headers["authorization"] == "Bearer synthetic-bearer"
        )
        assert set(json.loads(req.content)) == g.ALLOWED
        value = {
            "model": g.ASTRA,
            "status": "completed",
            "output": [
                {"type": "reasoning"},
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": '{"answer":5}'}],
                },
            ],
            "usage": {"input_tokens": 25, "output_tokens": 5},
        }
        return httpx.Response(
            200,
            text="\n".join(events("response.completed", value)) + "\n",
            headers={"content-type": "text/event-stream"},
        )

    auth.http = httpx.Client(transport=httpx.MockTransport(fake))
    provider = g.OpenAIChatGPTProvider(auth)
    cfg = {
        "model": g.ASTRA,
        "effort": "low",
        "instructions": "JSON only",
        "prompt": g.SMOKE,
        "images": {},
        "schema": g.SMOKE_SCHEMA,
    }
    text, usage = provider.submit(ref, cfg, Event())
    assert json.loads(text) == {"answer": 5} and usage == {"input": 25, "output": 5}
    with pytest.raises(TypeError):
        provider.submit(ref, {**cfg, "temperature": 0}, Event())
    assert calls == ["POST"]


def test_scope_denial_and_expired_attempt(login):
    auth, attempt, d = login
    url = attempt()
    s = auth.pending
    s.deadline = 0
    assert not auth.finish(
        s, urlsplit(url).netloc, "/auth/callback?" + urlsplit(url).query
    )
    auth.cancel()
    url = attempt()
    d["scope"] = "openid profile email"
    assert call(url) == 200
    with pytest.raises(ValueError):
        auth.token(auth.vault.selected)
