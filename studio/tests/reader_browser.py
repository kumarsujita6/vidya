"""Opt-in headless Edge QA on disposable evidence and a mocked provider."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_plan_queue import part, ready

from app.main import create_app


def main():
    edge = (
        Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
    )
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        with pytest.MonkeyPatch.context() as patch:
            mock, _ = ready.__wrapped__(root, patch)
        app = create_app(root)
        session = app.state.sessions
        session.auth.vault = mock.auth.vault
        session.auth.vault.welcomed = True
        session.auth.models = mock.auth.models
        calls = []

        def fake(ref, opts, stop):
            calls.append(1)
            a = part(1)
            a.update(continuation=True, unresolved=[1])
            b = part(2)
            tip = part(2)["blocks"][0]
            tip.update(id="s2_tip", origin="enrichment", type="teacher_tip")
            tip["content"]["en"]["text"] = "Optional synthetic note."
            b["blocks"].append(tip)
            return json.dumps({"sections": [a, b]}), {"output": 77}

        session.provider.submit = fake
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=18942, log_level="error")
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        profile = root / "edge"
        proc = subprocess.Popen(
            [
                str(edge),
                "--headless",
                "--no-first-run",
                "--disable-background-networking",
                "--disable-sync",
                "--disable-extensions",
                "--remote-debugging-port=0",
                "--user-data-dir=" + str(profile),
                "about:blank",
            ],
            stderr=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )
        try:
            marker = profile / "DevToolsActivePort"
            for _ in range(160):
                if marker.exists() and server.started:
                    break
                time.sleep(0.1)
            subprocess.run(
                [
                    "node",
                    "tests/reader_browser.cjs",
                    marker.read_text(encoding="utf-8").splitlines()[0],
                ],
                timeout=65,
                check=True,
            )
            assert calls == [1]
        finally:
            server.should_exit = True
            thread.join(5)
            if proc.poll() is None:
                proc.terminate()


if __name__ == "__main__":
    main()
