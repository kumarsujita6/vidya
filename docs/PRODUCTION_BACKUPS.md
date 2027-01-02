# Private backups

The launcher makes a database-only SQLite snapshot before a populated schema upgrade. A multi-request external job makes a managed database backup before authorisation. Backups shows managed entries. Enable daily copies explicitly. A retention count of zero keeps every daily copy. Cleanup only removes checked, eligible daily copies.

**Database** includes the ledger, drafts and response journal. **Workspace** adds PDFs, page and evidence images, supported recovery and export files, manifests and checksums. It excludes the sign-in vault, device identity, locks, logs, partial downloads and test directories. Use an idle workspace for a consistent asset set. Store the optional VIDYA_BACKUP_DIR on a private drive outside Git. Keep the same setting when restoring.

Close Studio. From the studio directory verify the managed backup number, then choose a new private path if restoring.

```powershell
.\.venv\Scripts\python.exe restore.py 1
.\.venv\Scripts\python.exe restore.py 1 --restore-copy ".\workspace\verification\restored-copy" --confirm
```

Restore requires a free workspace lock and no pending jobs. It verifies hashes and schema compatibility, creates a pre-restore snapshot and stages a separate copy with grants revoked. The active workspace remains untouched. Inspect the copy before any manual cutover. Only disposable restores have been tested.
