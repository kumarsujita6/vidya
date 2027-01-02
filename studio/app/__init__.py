import hashlib
import os

STUDIO_VERSION = "0.5.0"


def workspace_key(root):
    """Local launcher compatibility marker. Never expose an absolute path."""
    identity = os.path.normcase(str(root.resolve())).encode("utf8")
    return "classroom-1-" + hashlib.sha256(identity).hexdigest()[:24]
