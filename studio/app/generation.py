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
    version: str=""
    authenticated: bool=False
    automatic: bool=False
    images: bool=False
    structured: bool=False


def native(name):
    found=shutil.which(name+".exe") or shutil.which(name) or shutil.which(name+".cmd")
    if found and Path(found).suffix.lower() in (".cmd",".bat"):
        if name=="codex":
            files=list(Path(found).parent.glob("node_modules/@openai/codex/node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe"))
            if len(files)==1:
                return str(files[0])
        return None
    return found


def environment():
    allowed={"SYSTEMROOT","WINDIR","TEMP","TMP","PATH","USERPROFILE","HOME","LOCALAPPDATA",
             "APPDATA","PROGRAMDATA","PATHEXT","COMSPEC","CODEX_HOME","HOMEDRIVE","HOMEPATH"}
    return {k:v for k,v in os.environ.items() if k.upper() in allowed}


def probe(name):
    exe=native(name)
    if not exe:
        return ProviderCapabilities(name,"Manual only" if shutil.which(name+".cmd") else "Not installed")
    try:
        with tempfile.TemporaryDirectory() as folder:
            def read(*args):
                return subprocess.run([exe,*args],cwd=folder,env=environment(),capture_output=True,
                                      stdin=subprocess.DEVNULL,timeout=8,text=True,errors="replace",
                                      creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            result=read("--version")
            version=(result.stdout+result.stderr).strip()[:70]
            codex=name=="codex"
            auth=read("login","status" if codex else "--status")
            signed=auth.returncode==0
            chat=signed and "logged in using chatgpt" in (auth.stdout+auth.stderr).lower()
            auto=codex and chat and version=="codex-cli 0.180.0"
            state="Available · live generation untested" if auto else ("Manual only" if signed else "Authentication required")
            return ProviderCapabilities(name,state,version,signed,auto,auto,auto)
    except (OSError,subprocess.TimeoutExpired):
        return ProviderCapabilities(name,"Temporarily unavailable")


@functools.lru_cache(maxsize=2)
def discover(bucket):
    return [probe("codex"),probe("agy"),ProviderCapabilities("Manual ChatGPT / Gemini","Manual only")]


def providers():
    return discover(int(time.monotonic()/60))
