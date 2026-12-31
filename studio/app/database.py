import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .migrations import SCHEMA_VERSION, backup_sqlite, migrate_database

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "workspace"


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Store:
    def __init__(self, root=WORK):
        self.root = Path(root)
        for folder in (
            "database",
            "database/backups",
            "sources",
            "sources/partial",
            "page_images",
            "page_images/figures",
            "page_images/tables",
            "exports",
            "logs",
        ):
            (self.root / folder).mkdir(parents=True, exist_ok=True)
        self.path = self.root / "database/studio.sqlite3"
        base_sql = (ROOT / "app/schema.sql").read_text(encoding="utf8")
        old_ver, new_ver, backup = migrate_database(self.path, base_sql)
        self.schema_version = new_ver
        self.previous_schema_version = old_ver
        self.last_backup = backup

    def backup(self, reason="manual"):
        return backup_sqlite(self.path, reason=reason)

    @property
    def current_schema_version(self):
        return SCHEMA_VERSION

    @contextmanager
    def transaction(self, write=False):
        db = sqlite3.connect(self.path, timeout=30, factory=Session)
        db.root = self.root
        db.row_factory = lambda cur, row: dict(
            zip([c[0] for c in cur.description], row)
        )
        db.execute("pragma foreign_keys=on")
        try:
            with db:
                if write:
                    db.execute("begin immediate")
                yield db
        finally:
            db.close()


class Session(sqlite3.Connection):
    def rows(self, sql, *args):
        return self.execute(sql, args).fetchall()

    def one(self, sql, *args):
        result = self.execute(sql, args).fetchone()
        require(result is not None, "Record not found. Refresh the workspace.")
        return result

    def get(self, table, key):
        return self.one(f"select * from {table} where id=?", key)

    def add(self, table, **fields):
        keys = ",".join(fields)
        params = ",".join("?" for _ in fields)
        return self.execute(
            f"insert into {table} ({keys}) values ({params})", tuple(fields.values())
        ).lastrowid

    def update_row(self, table, key, **fields):
        assignments = ",".join(k + "=?" for k in fields)
        self.execute(
            f"update {table} set {assignments} where id=?", (*fields.values(), key)
        )

    def event(self, action, ref, before=None):
        self.add("events", action=action, ref=str(ref), evidence=dump(before))

    def invalidate(self, chapter, ids=None):
        if not chapter:
            return
        self.update_row("chapters", chapter, approved=0)
        for task in self.rows(
            "select * from tasks where chapter=? and archived=0", chapter
        ):
            if ids is None or set(json.loads(task["sources"])).intersection(ids):
                self.update_row(
                    "tasks",
                    task["id"],
                    academic=0,
                    translated=0,
                    stale=1,
                    status="Pending",
                )
