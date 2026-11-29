"""Project/job store for the API.

Two implementations behind the same interface (`create`/`get`/`delete`),
selected via `IACTRANSLATE_STORE` (default `memory`):

- `ProjectStore` — in-memory `dict`. Fast, zero setup, the right default for
  local use and tests. Project *metadata* (not the generated files) is lost
  on process restart.
- `SqliteProjectStore` (`IACTRANSLATE_STORE=sqlite`) — the same metadata
  persisted to a local SQLite file (`IACTRANSLATE_DB_PATH`, default
  `./iactranslate.db`), so it survives a process restart. This closes the
  "project state lives only in process memory" gap with something real and
  fully testable in an environment with no Postgres/Redis available — see
  ADR 0025.

Generated *files* are a separate concern from metadata. Each project gets an
isolated workspace holding its upload and rendered output. By default that is
a system temp directory — fine locally, but `/tmp` is periodically cleaned and
never survives a container restart, so the database would keep pointing at
files that are gone. Setting `IACTRANSLATE_WORKSPACE_ROOT` to a real volume
makes the files durable too (see `new_workspace`), which together with
`IACTRANSLATE_STORE=sqlite` means a download still works after a restart.
Object storage (S3/GCS) remains the answer for multi-node, where a local
volume isn't shared between replicas.

Both stores are
thread-safe (FastAPI runs sync endpoints in a threadpool) and
capacity-bounded — the oldest projects are evicted (and their temp
workspaces deleted) beyond MAX_PROJECTS so disk usage can't grow without limit.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from ..config import MAX_PROJECTS
from .sql import Database, backend, create_database


def new_workspace() -> Path:
    """Allocate a project workspace.

    By default this is a system temp directory, which is fine for the CLI and
    local use but is **not durable**: `/tmp` is periodically cleaned, is often
    a RAM disk, and never survives a container restart — so a customer's
    generated Terraform disappears while the database still points at it.

    Setting `IACTRANSLATE_WORKSPACE_ROOT` to a real volume makes generated
    files survive a restart alongside the metadata in `SqliteProjectStore`.
    Both paths go through `mkdtemp`, so the directory is unique and created
    0700 either way.
    """
    root = os.getenv("IACTRANSLATE_WORKSPACE_ROOT", "").strip()
    if root:
        base = Path(root)
        base.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix="iactranslate_", dir=str(base)))
    return Path(tempfile.mkdtemp(prefix="iactranslate_"))


#: How long a `running` project stays locked before a new run may take over.
#: Matches the job queue's lease: long enough for a 20,000-workload estate,
#: short enough that a crashed instance does not lock a project for the day.
RUN_LEASE_SECONDS = 900.0


@dataclass
class Project:
    id: str
    name: str
    target: str = "aws"
    source: str = "auto"
    column_map: Optional[dict] = None
    region: Optional[str] = None
    policy: Optional[dict] = None
    provider: str = "rule"
    #: IaC output format. Defaults to terraform, the only renderer every target
    #: supports, so a project created before this existed behaves as it did.
    renderer: str = "terraform"
    #: When the current run began, or None. Doubles as the lease on the
    #: `running` state: a run that started longer ago than RUN_LEASE_SECONDS
    #: is presumed dead (a crashed instance) and may be taken over.
    run_started_at: Optional[float] = None
    owner_id: Optional[str] = None  # None = single-tenant mode (IACTRANSLATE_AUTH unset)
    #: The organisation the project belongs to, or None for a personal one.
    org_id: Optional[str] = None
    status: str = "created"  # created -> uploaded -> completed / failed
    workspace: Path = field(default_factory=new_workspace)
    upload_path: Optional[Path] = None
    project_dir: Optional[Path] = None
    zip_path: Optional[Path] = None
    error: Optional[str] = None
    summary: Optional[dict] = None
    #: A performance history to size from (ADR 0109): {"path", "percentile",
    #: "history_days"}, or None to size from the inventory alone.
    performance: Optional[dict] = None


class ProjectStore:
    def __init__(self, max_projects: int = MAX_PROJECTS) -> None:
        self._projects: "OrderedDict[str, Project]" = OrderedDict()
        self._max = max_projects
        self._lock = threading.Lock()

    def create(
        self,
        name: str,
        target: str = "aws",
        source: str = "auto",
        column_map: Optional[dict] = None,
        region: Optional[str] = None,
        policy: Optional[dict] = None,
        provider: str = "rule",
        owner_id: Optional[str] = None,
        renderer: str = "terraform",
        org_id: Optional[str] = None,
    ) -> Project:
        pid = uuid.uuid4().hex[:12]
        project = Project(
            id=pid, name=name, target=target, source=source,
            column_map=column_map, region=region, policy=policy, provider=provider,
            owner_id=owner_id, renderer=renderer, org_id=org_id,
        )
        with self._lock:
            self._projects[pid] = project
            if owner_id is None:
                self._evict_locked()
        return project

    def count_for_owner(self, owner_id: str) -> int:
        with self._lock:
            return sum(1 for p in self._projects.values() if p.owner_id == owner_id)

    def get(self, pid: str) -> Optional[Project]:
        with self._lock:
            return self._projects.get(pid)

    def try_begin_run(self, pid: str) -> bool:
        """Atomically claim a project for one run. False if one is in flight.

        Five concurrent POST /run on one project used to run five pipelines
        over the same workspace. State stayed consistent — every run writes
        the same deterministic output — but it was five times the CPU for one
        result, and a hostile caller gets that multiplier for free. One run at
        a time, per project, is the contract; a stale claim (older than the
        lease) belongs to an instance that died and may be taken over.
        """
        now = time.time()
        with self._lock:
            project = self._projects.get(pid)
            if project is None:
                return False
            stale = (project.run_started_at or 0) < now - RUN_LEASE_SECONDS
            if project.status == "running" and not stale:
                return False
            project.status = "running"
            project.run_started_at = now
            return True

    def end_run(self, pid: str) -> None:
        """Release the claim without changing the outcome the caller set."""
        with self._lock:
            project = self._projects.get(pid)
            if project is not None:
                project.run_started_at = None

    def list_for_owner(self, owner_id: Optional[str]) -> List[Project]:
        """Projects belonging to one owner, newest first."""
        with self._lock:
            return [p for p in reversed(self._projects.values()) if p.owner_id == owner_id]

    def list_for_org(self, org_id: str) -> List[Project]:
        with self._lock:
            return [p for p in reversed(self._projects.values()) if p.org_id == org_id]

    def set_org(self, pid: str, org_id: Optional[str]) -> None:
        with self._lock:
            if pid in self._projects:
                self._projects[pid].org_id = org_id

    def release_org(self, org_id: str) -> None:
        """An org was deleted: its projects return to their owners."""
        with self._lock:
            for p in self._projects.values():
                if p.org_id == org_id:
                    p.org_id = None

    def save(self, project: Project) -> None:
        """No-op: `get()` returns the same shared object, so in-place field
        mutations are already visible to every caller. Exists so callers can
        treat every store implementation identically — `SqliteProjectStore`
        genuinely needs this call to persist the mutation."""

    def delete(self, pid: str) -> bool:
        with self._lock:
            project = self._projects.pop(pid, None)
        if project is None:
            return False
        shutil.rmtree(project.workspace, ignore_errors=True)
        return True

    def _evict_locked(self) -> None:
        """Drop the oldest *unowned* projects beyond capacity. Caller holds the lock.

        Only single-tenant projects (no owner) are ever evicted: an account's
        work must not disappear because someone else created more.
        """
        unowned = [p for p in self._projects.values() if p.owner_id is None]
        for victim in unowned[:max(len(unowned) - self._max, 0)]:
            del self._projects[victim.id]
            shutil.rmtree(victim.workspace, ignore_errors=True)


class SqlProjectStore:
    """Project metadata in SQLite or PostgreSQL, behind one implementation.

    Project *metadata* survives a process restart. Whether the generated *files*
    also survive depends on `IACTRANSLATE_WORKSPACE_ROOT` — see the module
    docstring and `new_workspace`.

    Written once against `Database` rather than twice per engine: two parallel
    implementations drift, and a column added to one and forgotten in the other
    is invisible until a customer hits it (ADR 0063).
    """

    _SCHEMA = """
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            target TEXT NOT NULL,
            source TEXT NOT NULL,
            column_map TEXT,
            region TEXT,
            policy TEXT,
            provider TEXT NOT NULL,
            status TEXT NOT NULL,
            workspace TEXT NOT NULL,
            upload_path TEXT,
            project_dir TEXT,
            zip_path TEXT,
            error TEXT,
            summary TEXT,
            created_at {REAL} NOT NULL,
            owner_id TEXT,
            renderer TEXT,
            run_started_at {REAL}
        )
    """
    _COLUMNS = (
        "id", "name", "target", "source", "column_map", "region", "policy",
        "provider", "status", "workspace", "upload_path", "project_dir",
        "zip_path", "error", "summary", "created_at", "owner_id", "renderer",
        "run_started_at", "org_id", "performance",
    )

    def __init__(
        self, db: "Database | str", max_projects: int = MAX_PROJECTS
    ) -> None:
        # A path string opens a SQLite database, which is what this class was
        # called with before the two engines were unified. Callers that already
        # hold a `Database` (the API, and anything on PostgreSQL) pass it in.
        self._db = db if isinstance(db, Database) else Database("sqlite", db)
        self._max = max_projects
        self._db.execute(self._db.schema(self._SCHEMA))
        self._migrate()
        self._db.execute(
            "CREATE INDEX IF NOT EXISTS projects_owner ON projects (owner_id)"
        )
        self._db.execute("CREATE INDEX IF NOT EXISTS projects_org ON projects (org_id)")

    def _migrate(self) -> None:
        """Add columns missing from a database created by an older version.

        Additive and idempotent — it never drops or rewrites existing rows, so a
        file written before multi-tenancy comes back with `owner_id = NULL`
        (single-tenant, as it was) and one written before renderer selection
        reads as `terraform`, the only renderer it could have used.
        """
        existing = self._db.columns("projects")
        for column, ddl in (
            ("owner_id", "ALTER TABLE projects ADD COLUMN owner_id TEXT"),
            ("renderer", "ALTER TABLE projects ADD COLUMN renderer TEXT"),
            ("run_started_at", "ALTER TABLE projects ADD COLUMN run_started_at {REAL}"),
            ("org_id", "ALTER TABLE projects ADD COLUMN org_id TEXT"),
            ("performance", "ALTER TABLE projects ADD COLUMN performance TEXT"),
        ):
            if column not in existing:
                # Through `schema()` so type placeholders resolve per engine —
                # `{REAL}` is DOUBLE PRECISION on PostgreSQL, REAL on SQLite.
                self._db.execute(self._db.schema(ddl))

    def _row_to_project(self, row: tuple) -> Project:
        data = dict(zip(self._COLUMNS, row))
        return Project(
            id=data["id"], name=data["name"], target=data["target"], source=data["source"],
            column_map=json.loads(data["column_map"]) if data["column_map"] else None,
            region=data["region"],
            policy=json.loads(data["policy"]) if data["policy"] else None,
            provider=data["provider"], status=data["status"],
            workspace=Path(data["workspace"]),
            upload_path=Path(data["upload_path"]) if data["upload_path"] else None,
            project_dir=Path(data["project_dir"]) if data["project_dir"] else None,
            zip_path=Path(data["zip_path"]) if data["zip_path"] else None,
            error=data["error"],
            summary=json.loads(data["summary"]) if data["summary"] else None,
            owner_id=data["owner_id"],
            renderer=data["renderer"] or "terraform",
            run_started_at=data["run_started_at"],
            org_id=data["org_id"],
            performance=json.loads(data["performance"]) if data.get("performance") else None,
        )

    def create(
        self,
        name: str,
        target: str = "aws",
        source: str = "auto",
        column_map: Optional[dict] = None,
        region: Optional[str] = None,
        policy: Optional[dict] = None,
        provider: str = "rule",
        owner_id: Optional[str] = None,
        renderer: str = "terraform",
        org_id: Optional[str] = None,
    ) -> Project:
        pid = uuid.uuid4().hex[:12]
        workspace = new_workspace()
        self._db.execute(
            "INSERT INTO projects (id, name, target, source, column_map, region, policy, "
            "provider, status, workspace, upload_path, project_dir, zip_path, error, summary, "
            "created_at, owner_id, renderer, org_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'created', ?, NULL, NULL, NULL, NULL, NULL, ?, ?, ?, ?)",
            (pid, name, target, source,
             json.dumps(column_map) if column_map else None, region,
             json.dumps(policy) if policy else None, provider, str(workspace), time.time(),
             owner_id, renderer, org_id),
        )
        if owner_id is None:
            self._evict()
        return Project(
            id=pid, name=name, target=target, source=source, column_map=column_map,
            region=region, policy=policy, provider=provider, workspace=workspace,
            owner_id=owner_id, renderer=renderer, org_id=org_id,
        )

    def get(self, pid: str) -> Optional[Project]:
        # The f-string interpolates `self._COLUMNS` only — a class constant tuple
        # of column names, never caller input. The one caller-supplied value is
        # bound. (nosec: B608 flags the f-string shape, not a reachable injection.)
        row = self._db.query_one(
            f"SELECT {', '.join(self._COLUMNS)} FROM projects WHERE id = ?",  # nosec B608
            (pid,),
        )
        return self._row_to_project(row) if row else None

    def list_for_owner(self, owner_id: Optional[str]) -> List[Project]:
        """Projects belonging to one owner, newest first."""
        # Chosen from two literals; `owner_id` is bound. Neither engine can bind
        # `IS NULL`, which is why the clause is selected rather than parameterized.
        clause = "owner_id IS NULL" if owner_id is None else "owner_id = ?"
        params: tuple = () if owner_id is None else (owner_id,)
        rows = self._db.query(
            f"SELECT {', '.join(self._COLUMNS)} FROM projects WHERE {clause} "  # nosec B608
            "ORDER BY created_at DESC, id DESC",
            params,
        )
        return [self._row_to_project(row) for row in rows]

    def count_for_owner(self, owner_id: str) -> int:
        row = self._db.query_one("SELECT COUNT(*) FROM projects WHERE owner_id = ?", (owner_id,))
        return row[0] if row else 0

    def list_for_org(self, org_id: str) -> List[Project]:
        rows = self._db.query(
            f"SELECT {', '.join(self._COLUMNS)} FROM projects WHERE org_id = ? "  # nosec B608
            "ORDER BY created_at DESC, id DESC",
            (org_id,),
        )
        return [self._row_to_project(row) for row in rows]

    def set_org(self, pid: str, org_id: Optional[str]) -> None:
        self._db.execute("UPDATE projects SET org_id = ? WHERE id = ?", (org_id, pid))

    def release_org(self, org_id: str) -> None:
        """An org was deleted: its projects return to their owners."""
        self._db.execute("UPDATE projects SET org_id = NULL WHERE org_id = ?", (org_id,))

    def try_begin_run(self, pid: str) -> bool:
        """One conditional UPDATE — the claim has to be atomic *across
        instances*, and a SELECT followed by an UPDATE is the race it exists
        to prevent. The row is claimed only if no run is in flight, or the one
        that is has outlived its lease and belongs to a dead instance."""
        now = time.time()
        claimed = self._db.execute(
            "UPDATE projects SET status='running', run_started_at=? "
            "WHERE id=? AND (status != 'running' OR run_started_at IS NULL OR run_started_at < ?)",
            (now, pid, now - RUN_LEASE_SECONDS),
        )
        return claimed == 1

    def end_run(self, pid: str) -> None:
        self._db.execute("UPDATE projects SET run_started_at=NULL WHERE id=?", (pid,))

    def save(self, project: Project) -> None:
        self._db.execute(
            "UPDATE projects SET status=?, upload_path=?, project_dir=?, zip_path=?, "
            "error=?, summary=?, performance=? WHERE id=?",
            (project.status,
             str(project.upload_path) if project.upload_path else None,
             str(project.project_dir) if project.project_dir else None,
             str(project.zip_path) if project.zip_path else None,
             project.error,
             json.dumps(project.summary) if project.summary else None,
             json.dumps(project.performance) if project.performance else None,
             project.id),
        )

    def delete(self, pid: str) -> bool:
        row = self._db.query_one("SELECT workspace FROM projects WHERE id = ?", (pid,))
        if row is None:
            return False
        self._db.execute("DELETE FROM projects WHERE id = ?", (pid,))
        shutil.rmtree(row[0], ignore_errors=True)
        return True

    def _evict(self) -> None:
        """Drop the oldest *unowned* projects beyond capacity.

        Only single-tenant projects (no owner) are ever evicted: an account's
        work must not disappear because someone else created more (ADR 0083).

        Ordered by `created_at, id` rather than SQLite's `rowid`, which has no
        PostgreSQL equivalent. Two projects created in the same millisecond are
        broken apart by id instead of by insertion order — which is arbitrary
        but deterministic, and for a capacity guard "evict one of the oldest" is
        the actual requirement.
        """
        row = self._db.query_one("SELECT COUNT(*) FROM projects WHERE owner_id IS NULL")
        overflow = (row[0] if row else 0) - self._max
        if overflow <= 0:
            return
        victims = self._db.query(
            "SELECT id, workspace FROM projects WHERE owner_id IS NULL "
            "ORDER BY created_at ASC, id ASC LIMIT ?",
            (overflow,),
        )
        for vid, workspace in victims:
            self._db.execute("DELETE FROM projects WHERE id = ?", (vid,))
            shutil.rmtree(workspace, ignore_errors=True)


#: The engine-specific name the codebase used before the two were unified.
SqliteProjectStore = SqlProjectStore


def create_store(max_projects: int = MAX_PROJECTS) -> "ProjectStore | SqlProjectStore":
    """Resolve the configured store from `IACTRANSLATE_STORE` (default `memory`).

    `sqlite` persists to `IACTRANSLATE_DB_PATH`; `postgres` to
    `IACTRANSLATE_DATABASE_URL`. Both use the same implementation (ADR 0063).
    """
    if backend() in {"sqlite", "postgres"}:
        return SqlProjectStore(create_database(), max_projects=max_projects)
    return ProjectStore(max_projects=max_projects)
