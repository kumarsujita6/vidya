"""Offline verification and side-by-side restore. Never overwrite an existing workspace."""

import argparse
from pathlib import Path

from app.database import Store
from app.factory.backups import preview, restore_copy

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("key", type=int)
    parser.add_argument("--restore-copy", type=Path)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    store = Store()
    folder, files = preview(store, args.key)
    print(folder, len(files), "verified academic files including database")
    if args.restore_copy:
        restore_copy(store, args.key, args.restore_copy, args.confirm)
