import hashlib
import json
import os
import shutil
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from ..database import Store, dump, require
from ..eligibility import set_pref
from ..migrations import SCHEMA_VERSION
from ..processing import preference
from .scheduler import local

lock = threading.Lock()
DB = "database/studio.sqlite3"
FOLDERS = {
    "sources": {".pdf"},
    "page_images": {".png", ".jpg", ".jpeg", ".webp"},
    "recovery": {".json", ".txt", ".jsonl"},
    "exports": {".json"},
}


def directory(store):
    root = (store.root / "database/backups").resolve()
    if os.getenv("VIDYA_BACKUP_DIR"):
        root = Path(os.environ["VIDYA_BACKUP_DIR"]).resolve()
        require(
            not any((d / ".git").exists() for d in (root, *root.parents)),
            "Use a private backup directory outside Git.",
        )
    root.mkdir(parents=True, exist_ok=True)
    return root


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        require(
            db.execute("pragma user_version").fetchone()[0] == SCHEMA_VERSION
            and db.execute("pragma integrity_check").fetchone() == ("ok",)
            and db.execute("pragma foreign_key_check").fetchone() is None,
            "Incompatible or damaged backup.",
        )


def allowed(rel):
    return rel == DB or (
        "/" in rel
        and Path(rel).suffix.lower() in FOLDERS.get(rel.split("/")[0], set())
        and not any(x in rel for x in ("..", ":", "\\"))
        and "partial" not in Path(rel).parts
        and not any(
            word in Path(rel).name.casefold()
            for word in (
                "oauth",
                "credential",
                "token",
                "secret",
                "dpapi",
                "password",
                "api_key",
            )
        )
    )


def create(store, kind, now):
    require(
        kind
        in ("Database", "Workspace", "Daily", "Before production", "Before restore"),
        "Unknown backup type.",
    )
    with lock:
        folder = directory(store) / ("academic-" + uuid4().hex)
        path = folder / DB
        path.parent.mkdir(parents=True)
        with (
            closing(sqlite3.connect(store.path, timeout=30)) as src,
            closing(sqlite3.connect(path)) as dst,
        ):
            src.backup(dst)
        verify(path)
        files = {DB: sha(path)}
        if kind in ("Workspace", "Before restore"):
            for key in FOLDERS:
                for f in (store.root / key).rglob("*"):
                    rel = f.relative_to(store.root).as_posix()
                    if not f.is_file() or not allowed(rel):
                        continue
                    require(
                        f.resolve() == store.root.resolve() / rel,
                        "Linked assets cannot be backed up.",
                    )
                    target = folder / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(f, target)
                    files[rel] = sha(target)
            # File enumeration alone cannot tell whether referenced assets
            # were already missing before the copy began.
            with closing(
                sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
            ) as snapshot:
                for (digest,) in snapshot.execute("select digest from documents"):
                    require(
                        files.get(f"sources/{digest}.pdf") == digest,
                        "Missing or changed source PDF. Repair the workspace before making a complete backup.",
                    )
                for (image,) in snapshot.execute(
                    "select image from pages where image is not null"
                ):
                    require(
                        f"page_images/{image}.png" in files,
                        "Missing page image. Check PDF Inspector before backing up.",
                    )
        manifest = folder / "manifest.json"
        manifest.write_text(dump(files), encoding="utf8")
        with store.transaction(True) as db:
            return db.add(
                "production_backups",
                name=folder.name,
                kind=kind,
                created=now,
                bytes=sum((folder / k).stat().st_size for k in files),
                checksum=sha(manifest),
                verified=1,
            )


def preview(store, key):
    with store.transaction() as db:
        r = db.get("production_backups", key)
    folder = directory(store) / r["name"]
    require(
        folder.resolve() == folder
        and folder.parent == directory(store)
        and folder.name.startswith("academic-"),
        "Invalid backup path.",
    )
    manifest = folder / "manifest.json"
    require(
        manifest.resolve() == manifest and sha(manifest) == r["checksum"],
        "Damaged backup manifest.",
    )
    files = json.loads(manifest.read_text("utf8"))
    require(DB in files, "Database missing.")
    for rel, h in files.items():
        p = folder / rel
        require(
            allowed(rel)
            and p.resolve() == p
            and p.is_relative_to(folder)
            and sha(p) == h,
            "Backup checksum mismatch.",
        )
    verify(folder / DB)
    return folder, files


def restore_copy(store, key, target, confirm=False):
    from launch import workspace_lock

    require(
        confirm and not target.exists(), "Confirm restore to a new private directory."
    )
    with workspace_lock(store.root, 0):
        with store.transaction() as db:
            for t in (
                "production_jobs",
                "plan_calls",
                "ai_units",
                "acquisition_jobs",
                "processing_jobs",
                "book_jobs",
            ):
                require(
                    not db.rows(
                        f"select id from {t} where state in ('Queued','Running','Scheduled','Pausing','Cancelling')"
                    ),
                    "Stop pending production before restore.",
                )
        folder, files = preview(store, key)
        create(store, "Before restore", int(time.time()))
        tmp = target.with_name("restore-" + uuid4().hex)
        tmp.mkdir()
        for rel, h in files.items():
            dest = tmp / rel
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(folder / rel, dest)
            require(sha(dest) == h, "Restore verification failed.")
        verify(tmp / DB)
        with Store(tmp).transaction(True) as db:
            db.execute(
                "update production_grants set revoked=? where revoked is null",
                (int(time.time()),),
            )
            db.execute(
                "update production_jobs set state='Paused',reason='Restored copy. Re-plan before dispatch.' where state in ('Running','Queued','Scheduled','Pausing','Cancelling')"
            )
            db.execute("delete from production_lease")
        tmp.rename(target)


def configure(store, keep, enabled):
    require(0 <= keep <= 365, "Retention must be between 0 and 365 copies.")
    with store.transaction(True) as db:
        set_pref(db, "daily_backup", str(int(enabled)))
        set_pref(db, "daily_keep", str(keep))


def daily(store, now):
    with store.transaction() as db:
        if preference(db, "daily_backup", "0") != "1":
            return
        keep = int(preference(db, "daily_keep", "0"))
        last = db.one(
            "select max(created) t from production_backups where kind='Daily'"
        )["t"]
        if (
            last
            and local(last, "Asia/Kolkata").date() == local(now, "Asia/Kolkata").date()
        ):
            return
    create(store, "Daily", now)
    if keep:
        with store.transaction() as db:
            expired = db.rows(
                "select id from production_backups where kind='Daily' order by created desc limit -1 offset ?",
                keep,
            )
        for r in expired:
            folder, files = preview(store, r["id"])
            require(list(files) == [DB], "Unexpected backup contents.")
            (folder / DB).unlink()
            (folder / "manifest.json").unlink()
            (folder / "database").rmdir()
            folder.rmdir()
            with store.transaction(True) as db:
                db.execute("delete from production_backups where id=?", (r["id"],))


def overview(store, db):
    root = directory(store)
    return {
        "location": root,
        "free": shutil.disk_usage(root).free // 1048576,
        "dbsize": store.path.stat().st_size // 1024,
        "backups": db.rows("select * from production_backups order by id desc"),
        "enabled": preference(db, "daily_backup", "0"),
        "keep": preference(db, "daily_keep", "0"),
    }
