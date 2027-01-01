"""Public-client sign-in. No authorization parameters pass through the dashboard."""

import ctypes as ct
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
from oauthlib.oauth2 import WebApplicationClient

from .database import require

ISSUER = "https://auth.openai.com"
API = "https://api.openai.com/v1"
AUTH = ISSUER + "/api/accounts/authorize"
TOKEN = ISSUER + "/api/accounts/oauth/token"
DIRECT = "chatgpt.tokens.use.direct"
SCOPES = "openid profile email offline_access resource.invoke " + DIRECT
NEW = "dynamic_agent_client"
TERMINAL = {
    "invalid_grant",
    "invalid_refresh_token",
    "token_expired",
    "refresh_token_expired",
    "refresh_token_invalidated",
    "refresh_token_reused",
}


def dpapi(raw, decrypt=False):
    if os.name != "nt":
        raise OSError

    class Blob(ct.Structure):
        _fields_ = [("length", ct.c_uint32), ("ptr", ct.c_void_p)]

    buf = ct.create_string_buffer(raw)
    src = Blob(len(raw), ct.addressof(buf))
    out = Blob()
    fn = (
        ct.windll.crypt32.CryptUnprotectData
        if decrypt
        else ct.windll.crypt32.CryptProtectData
    )
    if not fn(ct.byref(src), None, None, None, None, 1, ct.byref(out)):
        raise OSError
    try:
        return ct.string_at(out.ptr, out.length)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(out.ptr))


class Vault:
    def __init__(self, root):
        self.path = root / "chatgpt.dpapi"
        self.accounts = {}
        self.selected = ""
        self.welcomed = False
        self.persistent = False
        self.message = ""
        try:
            if self.path.exists():
                data = json.loads(dpapi(self.path.read_bytes(), True))
                self.accounts = data["accounts"]
                self.selected = data["selected"]
                self.welcomed = data["welcomed"]
            else:
                dpapi(b"studio")
            self.persistent = True
        except (OSError, KeyError, ValueError):
            self.message = "Encrypted storage unavailable. Memory only. Any prior vault remains on disk."

    def save(self):
        if not self.persistent:
            return
        raw = json.dumps(
            {
                "accounts": self.accounts,
                "selected": self.selected,
                "welcomed": self.welcomed,
            }
        ).encode()
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_bytes(dpapi(raw))
            tmp.replace(self.path)
        except OSError:
            self.persistent = False
            self.message = (
                "Storage failed. Memory only. Check prior sessions in ChatGPT settings."
            )


def metadata(http):
    cfg = (
        http.get(ISSUER + "/.well-known/openid-configuration").raise_for_status().json()
    )
    require(
        cfg["issuer"] == ISSUER
        and cfg["jwks_uri"] == ISSUER + "/.well-known/jwks.json",
        "Invalid issuer configuration.",
    )
    return cfg


def identity(http, encoded, client, nonce):
    cfg = metadata(http)
    header = jwt.get_unverified_header(encoded)
    require(
        header.get("alg") == "RS256"
        and isinstance(header.get("kid"), str)
        and header["kid"].strip(),
        "Unexpected ID token header.",
    )
    keys = http.get(cfg["jwks_uri"]).raise_for_status().json()["keys"]
    matches = [k for k in keys if k.get("kid") == header["kid"]]
    require(
        len(matches) == 1
        and matches[0].get("kty") == "RSA"
        and matches[0].get("use", "sig") == "sig"
        and matches[0].get("alg", "RS256") == "RS256",
        "Unexpected signing key.",
    )
    key = jwt.PyJWK.from_dict(matches[0])
    claims = jwt.decode(
        encoded,
        key,
        algorithms=["RS256"],
        issuer=ISSUER,
        audience=client,
        options={"require": ["sub", "exp", "iat", "aud", "iss", "nonce"]},
    )
    require(
        bool(claims["sub"].strip())
        and hmac.compare_digest(claims["nonce"], nonce)
        and claims.get("azp", client) == client,
        "Identity validation failed.",
    )
    return claims


def credentials(data, old=None):
    scopes = data.get("scope", (old or {}).get("scope", ""))
    require(
        data["token_type"].lower() == "bearer"
        and data["access_token"]
        and int(data["expires_in"]) > 0,
        "Invalid grant.",
    )
    if "offline_access" in scopes.split():
        require(data.get("refresh_token"), "Renewal unavailable.")
    return {
        "access": data["access_token"],
        "refresh": data.get("refresh_token"),
        "scope": scopes,
        "expires": time.time() + int(data["expires_in"]),
        "earliest": data.get("earliest_refresh_at"),
    }


class Listener(HTTPServer):
    allow_reuse_address = False

    def handle_error(self, *args):
        pass

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(3)
        return sock, addr


class Callback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        session = self.server.session
        ok = False
        try:
            ok = session.finish(self.server, self.headers.get("Host"), self.path)
        except Exception:  # noqa: BLE001 - never forward OAuth data or URLs
            session.message = (
                "Sign-in could not be validated. Check the connection and try again."
            )
        self.send_response(200 if ok else 400)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'")
        self.end_headers()
        self.wfile.write(
            b"Return to VIDYA Studio and refresh AI Workspace."
            if ok
            else b"Sign-in not completed. Return to VIDYA Studio."
        )


class ChatGPTAuthService:
    def __init__(self, root, http=None):
        self.root = root
        self.vault = Vault(root)
        self.http = http or httpx.Client(
            timeout=15, trust_env=False, follow_redirects=False
        )
        self.lock = threading.RLock()
        self.pending = None
        self.message = ""
        self.models = []
        self.on_connect = None

    def begin(self, ref="", launch=webbrowser.open):
        with self.lock:
            require(not self.pending, "Cancel the current sign-in first.")
            old = self.vault.accounts[ref] if ref else {}
            host = self.root / "siwc-host"
            if not host.exists():
                host.write_text(uuid.uuid4().urn, encoding="ascii")
            host_id = uuid.UUID(host.read_text(encoding="ascii")).urn
            app = WebApplicationClient(old.get("client", NEW))
            server = Listener(("127.0.0.1", 0), Callback)
            server.session = self
            server.timeout = 0.5
            server.ref = ref
            server.uri = f"http://127.0.0.1:{server.server_port}/auth/callback"
            server.deadline = time.monotonic() + 300
            server.state = secrets.token_urlsafe(32)
            server.nonce = secrets.token_urlsafe(32)
            server.verifier = secrets.token_urlsafe(64)
            extra = {} if ref else {"agent_name_hint": "VIDYA Studio"}
            if ref and old.get("access") and not self.enabled(old):
                extra["prompt"] = "consent"
            url = app.prepare_request_uri(
                AUTH,
                redirect_uri=server.uri,
                scope=SCOPES.split(),
                resource=API,
                ext_agent_host_id=host_id,
                state=server.state,
                nonce=server.nonce,
                code_challenge=app.create_code_challenge(server.verifier, "S256"),
                code_challenge_method="S256",
                **extra,
            )
            self.pending = server
            self.message = "Finish sign-in in your browser, then refresh this page."
            threading.Thread(target=self.listen, args=(server,), daemon=True).start()
            try:
                opened = launch(url)
            except Exception:  # noqa: BLE001 - never forward OAuth data or URLs
                opened = False
            if not opened:
                self.cancel()
                raise ValueError("Could not open the default browser.")

    def listen(self, s):
        with s:
            while self.pending is s and time.monotonic() < s.deadline:
                s.handle_request()
            with self.lock:
                if self.pending is s:
                    self.cancel("Authorization expired.")

    def cancel(self, message="Authorization cancelled."):
        with self.lock:
            self.pending = None
            self.message = message

    def finish(self, s, host, path):
        with self.lock:
            parsed = urlsplit(path)
            if (
                self.pending is not s
                or time.monotonic() >= s.deadline
                or host != urlsplit(s.uri).netloc
                or parsed.path != "/auth/callback"
                or parsed.scheme
                or parsed.netloc
            ):
                return False
            q = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=12)
            if any(len(v) != 1 for v in q.values()) or not hmac.compare_digest(
                q.get("state", [""])[0], s.state
            ):
                return False
            self.cancel("Authorization declined or incomplete.")
            if "error" in q:
                return False
            vault = self.vault
            old = vault.accounts.get(s.ref, {})
            client = q.get("client_id", [old.get("client")])[0]
            if (
                not client
                or client == NEW
                or client != old.get("client", client)
                or not q.get("code", [""])[0]
            ):
                return False
            res = self.http.post(
                TOKEN,
                data={
                    "client_id": client,
                    "code": q["code"][0],
                    "grant_type": "authorization_code",
                    "resource": API,
                    "redirect_uri": s.uri,
                    "code_verifier": s.verifier,
                },
            )
            if res.status_code != 200:
                self.message = f"Authorization exchange failed (HTTP {res.status_code}). Start sign-in again."
                return False
            data = res.json()
            user = identity(self.http, data["id_token"], client, s.nonce)
            ref = hashlib.sha256(json.dumps([client, user["sub"]]).encode()).hexdigest()
            if s.ref and ref != s.ref:
                return False
            vault.accounts[ref] = dict(
                client=client,
                sub=user["sub"],
                label=user.get("email") or "ChatGPT",
                id_token=data["id_token"],
                **credentials(data),
            )
            vault.selected = ref
            self.models = []
            vault.save()
            self.message = (
                "Connected."
                if self.enabled(vault.accounts[ref])
                else "Signed in without plan permission. Reconnect to request it."
            )
            if self.on_connect and self.enabled(vault.accounts[ref]):
                try:
                    self.on_connect()
                except Exception:  # noqa: BLE001 - never forward OAuth data or URLs
                    self.message = (
                        "Signed in. Model discovery failed. Refresh available models."
                    )
            return True

    @staticmethod
    def enabled(a):
        return bool(a.get("access") and DIRECT in a["scope"].split())

    def token(self, ref):
        with self.lock:
            a = self.vault.accounts.get(ref, {})
            require(
                ref == self.vault.selected and self.enabled(a),
                "Connect the selected ChatGPT plan first.",
            )
            if a["expires"] > time.time() + 60 or (
                a["expires"] > time.time()
                and isinstance(a.get("earliest"), (int, float))
                and time.time() < a["earliest"]
            ):
                return a["access"]
            require(a.get("refresh"), "Session expired. Reconnect.")
            try:
                r = self.http.post(
                    TOKEN,
                    data={
                        "client_id": a["client"],
                        "grant_type": "refresh_token",
                        "refresh_token": a["refresh"],
                        "resource": API,
                    },
                )
                data = r.json()
                if r.status_code != 200:
                    if data.get("error") in TERMINAL:
                        self.clear(ref)
                    raise ValueError
                updated = credentials(data, a)
            except Exception:  # noqa: BLE001 - never forward OAuth data or URLs
                raise ValueError(
                    "ChatGPT refresh failed. Check the connection or reconnect."
                ) from None
            a.update(updated)
            self.vault.save()
            require(self.enabled(a), "ChatGPT plan permission missing.")
            return a["access"]

    def clear(self, ref):
        a = self.vault.accounts[ref]
        self.vault.accounts[ref] = {k: a[k] for k in ("client", "label", "sub")}
        if ref == self.vault.selected:
            self.vault.selected = ""
            self.models = []
        self.vault.save()

    def disconnect(self, ref):
        with self.lock:
            self.cancel()
            a = self.vault.accounts[ref]
            ok = False
            if a.get("refresh"):
                for i in range(2):
                    try:
                        url = metadata(self.http)["revocation_endpoint"]
                        if not url.startswith(ISSUER + "/"):
                            break
                        res = self.http.post(
                            url,
                            data={
                                "client_id": a["client"],
                                "token": a["refresh"],
                                "token_type_hint": "refresh_token",
                            },
                        )
                        ok = res.status_code == 200
                        if res.status_code < 500:
                            break
                    except (httpx.HTTPError, KeyError, ValueError):
                        ok = False
                    if not i:
                        time.sleep(0.5)
            self.clear(ref)
            self.message = (
                "Disconnected."
                if ok
                else "Signed out locally. Revocation unconfirmed. Check ChatGPT settings."
            )
