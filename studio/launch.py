import json
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from app import STUDIO_VERSION
from app.main import create_app


def compatible(info):
    if not isinstance(info, dict) or "studio" not in info:
        return False
    if info["studio"] != STUDIO_VERSION:
        raise SystemExit(
            f"Another Studio version ({info['studio']}) is running. Close its console with Ctrl+C before starting {STUDIO_VERSION}, or select another port with -Port."
        )
    return True


def main(port, browser):
    host = "127.0.0.1"
    url = f"http://{host}:{port}"
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def ready():
        try:
            with client.open(url + "/health", timeout=0.5) as response:
                return compatible(json.loads(response.read(8192)))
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
    with socket.socket() as sock:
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
