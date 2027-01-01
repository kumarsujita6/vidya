"""ChatGPT plan only. No API keys, tools, automatic retries or CLI."""

import base64
import re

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
