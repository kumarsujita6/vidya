"""Subscription CLI capability checks. No API client or credential access."""

import functools
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ProviderCapabilities:
    name: str
    status: str
    version: str = ""
    authenticated: bool = False
    automatic: bool = False
    images: bool = False
    structured: bool = False


def native(name):
    found = (
        shutil.which(name + ".exe") or shutil.which(name) or shutil.which(name + ".cmd")
    )
    if found and Path(found).suffix.lower() in (".cmd", ".bat"):
        if name == "codex":
            files = list(
                Path(found).parent.glob(
                    "node_modules/@openai/codex/node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe"
                )
            )
            if len(files) == 1:
                return str(files[0])
        return None
    return found


def environment():
    allowed = {
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "PATH",
        "USERPROFILE",
        "HOME",
        "LOCALAPPDATA",
        "APPDATA",
        "PROGRAMDATA",
        "PATHEXT",
        "COMSPEC",
        "CODEX_HOME",
        "HOMEDRIVE",
        "HOMEPATH",
    }
    return {k: v for k, v in os.environ.items() if k.upper() in allowed}


def probe(name):
    exe = native(name)
    if not exe:
        return ProviderCapabilities(
            name, "Manual only" if shutil.which(name + ".cmd") else "Not installed"
        )
    try:
        with tempfile.TemporaryDirectory() as folder:

            def read(*args):
                return subprocess.run(
                    [exe, *args],
                    cwd=folder,
                    env=environment(),
                    capture_output=True,
                    check=False,
                    stdin=subprocess.DEVNULL,
                    timeout=8,
                    text=True,
                    errors="replace",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )

            result = read("--version")
            version = (result.stdout + result.stderr).strip()[:70]
            codex = name == "codex"
            auth = read("login", "status" if codex else "--status")
            signed = auth.returncode == 0
            chat = (
                signed
                and "logged in using chatgpt" in (auth.stdout + auth.stderr).lower()
            )
            auto = codex and chat and version == "codex-cli 0.180.0"
            state = (
                "Available · live generation untested"
                if auto
                else ("Manual only" if signed else "Authentication required")
            )
            return ProviderCapabilities(name, state, version, signed, auto, auto, auto)
    except (OSError, subprocess.TimeoutExpired):
        return ProviderCapabilities(name, "Temporarily unavailable")


@functools.lru_cache(maxsize=2)
def discover(bucket):
    return [
        probe("codex"),
        probe("agy"),
        ProviderCapabilities("Manual ChatGPT / Gemini", "Manual only"),
    ]


def providers():
    return discover(int(time.monotonic() / 60))


@dataclass
class GenerationResult:
    raw: str
    usage: dict


class GenerationError(Exception):
    pass


class RateLimited(GenerationError):
    pass


class Cancelled(GenerationError):
    pass


def command(exe, images):
    args = [
        exe,
        "exec",
        "--model",
        "gpt-6.3-astra",
        "--ignore-user-config",
        "--ephemeral",
        "--no-read-memories",
        "--no-subagents",
        "--skip-git-repo-check",
        "--web-search",
        "disabled",
        "--sandbox",
        "read-only",
        "--json",
        "--output-schema",
        "response.json",
        "--output-last-message",
        "answer.json",
    ]
    for tool in (
        "shell_tool",
        "unified_exec",
        "apps",
        "plugins",
        "hooks",
        "browser_use",
        "computer_use",
        "view_image",
        "image_generation",
        "multi_agent_v2",
        "multi_agent",
        "code_mode",
    ):
        args.extend(["--disable", tool])
    for name in images:
        args.extend(["--image", name])
    return [*args, "-"]


def cli(prompt, assets, schema, stop, timeout=300):
    import json

    from .database import ROOT

    if not probe("codex").automatic:
        raise GenerationError(
            "Verified ChatGPT sign-in and supported native Codex CLI required."
        )
    with tempfile.TemporaryDirectory(prefix="vidya-") as folder:
        base = Path(folder)
        if base.resolve().is_relative_to(ROOT.parent):
            raise GenerationError(
                "Select a temporary directory outside the repository."
            )
        for name, content in assets.items():
            (base / name).write_bytes(content)
        (base / "response.json").write_text(json.dumps(schema), encoding="utf8")
        args = command(native("codex"), list(assets))
        start = time.monotonic()
        with subprocess.Popen(
            args,
            cwd=folder,
            env=environment(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as proc:
            data = prompt.encode()
            while True:
                if stop.is_set() or time.monotonic() - start > timeout:
                    proc.kill()
                    proc.communicate()
                    if stop.is_set():
                        raise Cancelled("Cancelled by teacher.")
                    raise GenerationError("Codex timed out.")
                try:
                    stdout, stderr = proc.communicate(data, timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    data = None
        usage = {}
        errors = []
        for line in stdout.decode(errors="replace").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "turn.completed":
                usage = event.get("usage") or {}
            if event.get("type") in ("error", "turn.failed"):
                errors.append(str(event.get("message") or event.get("error")))
        result = base / "answer.json"
        if proc.returncode or not result.exists():
            import re

            reason = (
                " ".join(errors) or stderr.decode(errors="replace") or "No CLI output"
            )[-1500:]
            reason = re.sub(r"(?i)(bearer |sk-|token=)\S+", "[redacted]", reason)
            if re.search(
                "rate.limit|quota|usage limit|429|out of credits", reason, re.IGNORECASE
            ):
                raise RateLimited(reason)
            raise GenerationError(reason)
        return GenerationResult(result.read_text(encoding="utf8"), usage)
