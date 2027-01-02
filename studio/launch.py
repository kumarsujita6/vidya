import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from contextlib import contextmanager

import uvicorn

from app import STUDIO_VERSION, workspace_key
from app.database import WORK
from app.main import create_app
from app.migrations import SCHEMA_VERSION


@contextmanager
def workspace_lock(root, port):
    """OS releases the byte lock even after power loss. Never unlink a live lock."""
    root.mkdir(exist_ok=True, parents=True)
    path = root / "studio.lock"
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit(
                "This workspace is in use. Return to the running Studio or close its console with Ctrl+C. Do not start another worker."
            ) from None
        handle.truncate(0)
        handle.write(str(port).encode())
        handle.flush()
        yield


def compatible(info):
    if not isinstance(info, dict) or "studio" not in info:
        return False
    if info["studio"] != STUDIO_VERSION:
        raise SystemExit(
            f"Another Studio version ({info['studio']}) is running. Close its console with Ctrl+C before starting {STUDIO_VERSION}. Wait for active jobs to finish first."
        )
    return True


class LocalOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def check_listener(response):
    info = json.loads(response.read(8192))
    if not compatible(info):
        return False
    if info.get("schema_version") != SCHEMA_VERSION or response.headers.get(
        "X-Vidya-Workspace"
    ) != workspace_key(WORK):
        raise SystemExit(
            "Different workspace or older Studio build on this port. Check active work and close its console with Ctrl+C before restarting."
        )
    return True


def main(port, browser):
    host = "127.0.0.1"
    url = f"http://{host}:{port}"
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalOnly())

    def ready():
        try:
            with client.open(url + "/health", timeout=0.5) as response:
                return check_listener(response)
        except (OSError, ValueError):
            return False

    def show():
        for _ in range(80):
            if ready():
                print("VIDYA Studio ready at", url, flush=True)
                if browser:
                    webbrowser.open(url)
                return
            time.sleep(0.25)
        print("Startup timed out. Inspect the server output.", file=sys.stderr)

    if ready():
        show()
        return
    for alternate in {8765, 8766} - {port}:
        try:
            with client.open(
                f"http://{host}:{alternate}/health", timeout=0.5
            ) as response:
                if check_listener(response):
                    sys.exit(
                        f"Studio already running at http://{host}:{alternate}. Use that instance or stop it with Ctrl+C first."
                    )
        except (OSError, ValueError):
            pass
    with workspace_lock(WORK, port), socket.socket() as sock:
        try:
            sock.bind((host, port))
        except OSError:
            sys.exit(f"Port {port} unavailable. Try start_studio.bat -Port {port + 1}.")
        config = uvicorn.Config(
            create_app(), host=host, port=port, access_log=False, proxy_headers=False
        )
        threading.Thread(target=show, daemon=True).start()
        uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    main(int(sys.argv[1]), "--no-browser" not in sys.argv)
