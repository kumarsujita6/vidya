import time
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
