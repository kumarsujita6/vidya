"""ChatGPT plan only. No API keys, tools, automatic retries or CLI."""

import base64
import json
import re
import time

import httpx

from .chat_auth import API
from .database import require

PROVIDER = "openai_siwc"
ASTRA = "gpt-6.3-astra"
EFFORTS = ("low", "medium", "high", "xhigh", "max")
ALLOWED = {"model", "instructions", "input", "stream", "store", "reasoning", "text"}
SMOKE = "Synthetic arithmetic check. Return answer equal to 2 plus 3."
SMOKE_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "integer"}},
    "required": ["answer"],
    "additionalProperties": False,
}


class Issue(ValueError):
    def __init__(self, details, state="Failed", usage=None):
        self.state = state
        self.usage = usage or {}
        super().__init__(details)


def problem(status, error, headers):
    obj = error.get("error", error) if isinstance(error, dict) else {}

    def safe(value):
        return (
            value
            if isinstance(value, str)
            and re.fullmatch("[a-zA-Z0-9_.-]{1,100}", value)
            and not value.startswith(("sk-", "eyJ"))
            else ""
        )

    code = safe(obj.get("code")) if isinstance(obj, dict) else ""
    param = safe(obj.get("param")) if isinstance(obj, dict) else ""
    retry = headers.get("retry-after", "")
    advice = {
        401: "Reconnect this ChatGPT account.",
        403: "Check plan, workspace and regional eligibility.",
        503: "Temporarily unavailable. Try later.",
        400: "Check selected capabilities.",
    }.get(status, "")
    limited = status == 429 or code == "subscription_sharing_usage_limit_exceeded"
    if limited:
        advice = "Plan or app limit. Manage usage in ChatGPT." + (
            f" Retry after {retry} s." if retry.isdigit() else ""
        )
    request = safe(headers.get("x-request-id"))
    return Issue(
        f"ChatGPT HTTP {status} {code} {param} {advice} {request}".strip(),
        "Rate limited" if limited else "Failed",
    )


class OpenAIChatGPTProvider:
    id = PROVIDER
    label = "ChatGPT"

    def __init__(self, auth):
        self.auth = auth
        auth.on_connect = self.discover

    def discover(self):
        with self.auth.lock:
            self.auth.models = []
            headers = {
                "Authorization": "Bearer " + self.auth.token(self.auth.vault.selected)
            }
            try:
                r = self.auth.http.get(API + "/models", headers=headers)
                if r.status_code != 200:
                    raise problem(r.status_code, r.json(), r.headers)
                models = [
                    {"slug": m["slug"], "name": m["display_name"]}
                    for m in r.json()["models"]
                    if m.get("visibility") == "list"
                ]
                require(
                    all(
                        isinstance(x["slug"], str) and isinstance(x["name"], str)
                        for x in models
                    ),
                    "Malformed model list.",
                )
            except Issue:
                raise
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                raise Issue(
                    "Could not read ChatGPT model catalogue. Refresh or reconnect."
                ) from None
            self.auth.models = models
            self.auth.message = "Model catalogue refreshed."
            return models

    def build(self, ref, model, effort, instructions, prompt, images, schema):
        require(
            ref and ref == self.auth.vault.selected, "Account changed. Preview again."
        )
        require(
            model == ASTRA and model in {m["slug"] for m in self.auth.models},
            "Astra unavailable for this account. No substitution.",
        )
        require(effort in EFFORTS, "Unsupported reasoning effort.")
        content = [{"type": "input_text", "text": prompt}]
        for name, raw in images.items():
            mime = "png" if raw.startswith(b"\x89PNG") else "jpeg"
            content.extend(
                [
                    {"type": "input_text", "text": name},
                    {
                        "type": "input_image",
                        "image_url": f"data:image/{mime};base64,"
                        + base64.b64encode(raw).decode(),
                    },
                ]
            )
        body = {
            "model": model,
            "instructions": instructions,
            "input": [{"role": "user", "content": content}],
            "stream": True,
            "store": False,
            "reasoning": {"effort": effort},
        }
        if schema:
            body["text"] = {
                "format": {
                    "type": "json_schema",
                    "name": "vidya",
                    "strict": True,
                    "schema": schema,
                }
            }
        require(set(body) <= ALLOWED, "Unsupported request fields.")
        return body

    def submit(self, ref, options, stop):
        options = options.copy()
        capture = options.pop("capture", None)
        body = self.build(ref, **options)
        try:
            token = self.auth.token(ref)
        except ValueError as exc:
            raise Issue(str(exc)) from None
        if stop.is_set():
            raise Issue("Cancelled before submission.", "Cancelled")
        headers = {"Authorization": "Bearer " + token, "Accept": "text/event-stream"}
        try:
            with self.auth.http.stream(
                "POST",
                API + "/responses",
                json=body,
                headers=headers,
                timeout=httpx.Timeout(60, connect=12),
            ) as r:
                if r.status_code != 200:
                    r.read()
                    try:
                        error = r.json()
                    except ValueError:
                        error = {}
                    raise problem(r.status_code, error, r.headers)
                return collect(r.iter_lines(), stop, r.headers, capture)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise Issue("Connection unavailable before submission.", "Not sent") from None
        except (httpx.HTTPError, UnicodeError):
            raise Issue(
                "Connection interrupted. Check usage before retrying.", "Ambiguous"
            ) from None


def counters(response):
    u = response.get("usage") or {}
    reported = {
        "input": u.get("input_tokens"),
        "output": u.get("output_tokens"),
        "total": u.get("total_tokens"),
        "cached": (u.get("input_tokens_details") or {}).get("cached_tokens"),
        "reasoning": (u.get("output_tokens_details") or {}).get("reasoning_tokens"),
    }
    return {k: v for k, v in reported.items() if type(v) is int and v >= 0}


def collect(lines, stop, headers, capture=None):
    start = time.monotonic()
    parts = []
    size = 0
    data = []
    try:
        for line in lines:
            if stop.is_set():
                raise Issue("Cancelled after submission. Reconcile usage.", "Ambiguous")
            size += len(line)
            if size > 32_000_000 or time.monotonic() - start > 300:
                break
            if line.startswith("data:"):
                data.append(line[5:].lstrip())
            if line or not data:
                continue
            raw = "\n".join(data)
            data = []
            if raw == "[DONE]":
                break
            if capture:
                capture(raw)
            event = json.loads(raw)
            kind = event["type"]
            response = event.get("response") or {}
            if response.get("model", ASTRA) != ASTRA:
                raise Issue(
                    "Unexpected response model. No draft accepted.", "Ambiguous"
                )
            if kind in ("error", "response.failed"):
                err = problem(200, response or event, headers)
                err.usage = counters(response)
                raise err
            if kind == "response.incomplete":
                raise Issue(
                    "Incomplete response. Check usage.",
                    "Incomplete",
                    counters(response),
                )
            if kind.startswith("response.refusal"):
                raise Issue("Provider refused the request.")
            if kind == "response.output_text.delta":
                parts.append(event["delta"])
            if kind == "response.completed":
                if (
                    response.get("model") != ASTRA
                    or response.get("status") != "completed"
                    or response.get("error")
                ):
                    break
                final = []
                for item in response.get("output", []):
                    if item["type"] == "reasoning":
                        continue
                    if item["type"] != "message":
                        raise Issue("Unexpected output item.")
                    for piece in item["content"]:
                        if piece["type"] != "output_text":
                            raise Issue("Refusal or unsupported output.")
                        final.append(piece["text"])
                if final and parts and "".join(final) != "".join(parts):
                    break
                if final or parts:
                    return "".join(final or parts), counters(response)
                break
    except Issue:
        raise
    except (TypeError, KeyError, ValueError, AttributeError, RecursionError):
        raise Issue("Malformed event. Reconcile usage.", "Ambiguous") from None
    raise Issue("No verified completion. Reconcile usage.", "Ambiguous")
