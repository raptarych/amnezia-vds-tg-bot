"""Durable, bounded Telemost sessions; systemd owns long-lived processes."""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit


class TelemostError(Exception):
    """Safe public error; never carries subprocess output or cookies."""

    def __init__(self, status: int, detail: str):
        self.status = status
        super().__init__(detail)


def valid_link(value: str) -> str:
    """Accept only a Telemost join URI, never arbitrary command-line input."""
    p = urlsplit(value.strip())
    if (
        p.scheme != "https"
        or p.netloc != "telemost.yandex.ru"
        or not re.fullmatch(r"/j/[A-Za-z0-9_-]+", p.path)
        or p.query
        or p.fragment
    ):
        raise TelemostError(502, "Invalid Telemost join link")
    return value.strip()


def validate_id(value: str) -> str:
    if not re.fullmatch(r"[a-f0-9]{32}", value):
        raise TelemostError(404, "Access not found")
    return value


class SystemdDriver:
    """Restricted subprocess adapter. No shell, raw logs stay on the host."""

    @staticmethod
    def _run(*args: str) -> str:
        try:
            p = subprocess.run(
                args, capture_output=True, text=True, timeout=25, check=False
            )
        except (OSError, subprocess.SubprocessError):
            raise TelemostError(502, "Service control unavailable") from None
        if p.returncode:
            raise TelemostError(502, "Service operation failed")
        return p.stdout

    def control(self, action: str, unit: str) -> None:
        if action not in {"start", "restart", "stop"} or not re.fullmatch(
            r"telemost-creator(?:@[a-f0-9]{32})?\.service", unit
        ):
            raise TelemostError(400, "Invalid service operation")
        self._run("systemctl", action, unit)

    def active(self, unit: str) -> bool:
        state = self._run(
            "systemctl", "show", unit, "--property=ActiveState", "--value"
        ).strip()
        return state not in {"inactive", "failed", ""}

    def readiness(self, unit: str) -> str:
        invocation = self._run(
            "systemctl", "show", unit, "--property=InvocationID", "--value"
        ).strip()
        if not re.fullmatch(r"[a-f0-9]{32}", invocation):
            return "waiting"
        logs = self._run(
            "journalctl",
            "_SYSTEMD_INVOCATION_ID=" + invocation,
            "-n",
            "200",
            "--no-pager",
            "-o",
            "cat",
        )
        if re.search(r"(?i)(status[=: ]+(401|403)|unauthorized|cookie.*expired)", logs):
            return "auth_required"
        if (
            "[pub] connection state: connected" in logs
            and "[sub] connection state: connected" in logs
        ):
            return "ready"
        return "waiting"


class TelemostManager:
    """SQLite registry + one reconciler. Reservations include pending stops."""

    def __init__(
        self,
        root: Path,
        instances: Path,
        *,
        driver=None,
        maximum: int = 2,
        startup_timeout: float = 50,
    ):
        self.root, self.instances = Path(root), Path(instances)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.instances.mkdir(parents=True, exist_ok=True, mode=0o750)
        self.db_path = self.root / "telemost.sqlite3"
        self.driver = driver or SystemdDriver()
        self.maximum = maximum
        self.startup_timeout = startup_timeout
        self.stopping = threading.Event()
        self.thread = None
        self.lock_file = None
        with self.db() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS accesses (
                id TEXT PRIMARY KEY, label TEXT NOT NULL, unit TEXT UNIQUE NOT NULL,
                desired INTEGER NOT NULL, status TEXT NOT NULL, link TEXT,
                operation TEXT, revision INTEGER NOT NULL DEFAULT 0,
                request_key TEXT UNIQUE, error TEXT,
                created REAL NOT NULL, updated REAL NOT NULL)""")
        if os.name != "nt":
            # The web UI shares the SQLite registry through one dedicated group.
            # It contains bearer meeting links; no other local users get access.
            try:
                import grp

                web_gid = grp.getgrnam("amnezia-web").gr_gid
                os.chown(self.root, 0, web_gid)
                self.root.chmod(0o770)
                self.db_path.chmod(0o660)
                os.chown(self.db_path, 0, web_gid)
            except KeyError:
                self.db_path.chmod(0o600)

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.db_path, timeout=15)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def get(self, access_id: str) -> dict:
        validate_id(access_id)
        with self.db() as c:
            row = c.execute(
                "SELECT * FROM accesses WHERE id=?", (access_id,)
            ).fetchone()
        if not row:
            raise TelemostError(404, "Access not found")
        return dict(row)

    def list(self) -> list[dict]:
        with self.db() as c:
            return [
                dict(r) for r in c.execute("SELECT * FROM accesses ORDER BY created")
            ]

    def _reserve(self, c, exclude: str = ""):
        count = c.execute(
            """SELECT count(*) FROM accesses WHERE id!=? AND
            (desired=1 OR status IN ('creating','ready','revoking'))""",
            (exclude,),
        ).fetchone()[0]
        if count >= self.maximum:
            raise TelemostError(409, f"Creator limit reached ({self.maximum})")

    def create(self, label: str, request_key: str) -> dict:
        label = label.strip()
        if not label or len(label) > 80 or any(ord(x) < 32 for x in label):
            raise TelemostError(
                400, "Device name must contain 1–80 printable characters"
            )
        if not re.fullmatch(r"[A-Za-z0-9:_-]{1,120}", request_key):
            raise TelemostError(400, "Invalid idempotency key")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            existing = c.execute(
                "SELECT * FROM accesses WHERE request_key=?", (request_key,)
            ).fetchone()
            if existing:
                if existing["label"] != label:
                    raise TelemostError(409, "Idempotency key already used")
                return dict(existing)
            self._reserve(c)
            access_id, now = uuid.uuid4().hex, time.time()
            c.execute(
                """INSERT INTO accesses
                (id,label,unit,desired,status,operation,request_key,created,updated)
                VALUES (?,?,?,1,'creating','start',?,?,?)""",
                (
                    access_id,
                    label,
                    f"telemost-creator@{access_id}.service",
                    request_key,
                    now,
                    now,
                ),
            )
        return self.get(access_id)

    def action(self, access_id: str, action: str) -> dict:
        validate_id(access_id)
        if action not in {"restart", "recreate", "revoke"}:
            raise TelemostError(400, "Invalid action")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                "SELECT * FROM accesses WHERE id=?", (access_id,)
            ).fetchone()
            if not row:
                raise TelemostError(404, "Access not found")
            if row["status"] == "revoked":
                if action == "revoke":
                    return dict(row)
                raise TelemostError(409, "Revoked access cannot be restarted")
            if row["operation"]:
                if action == "revoke" and row["operation"] == "revoke":
                    return dict(row)
                if action != "revoke":
                    raise TelemostError(409, "Operation already pending")
            if action != "revoke":
                self._reserve(c, access_id)
            c.execute(
                """UPDATE accesses SET desired=?,status=?,operation=?,
                revision=revision+1,error=NULL,updated=? WHERE id=?""",
                (
                    0 if action == "revoke" else 1,
                    "revoking" if action == "revoke" else "creating",
                    action,
                    time.time(),
                    access_id,
                ),
            )
        return self.get(access_id)

    def _prepare(self, row: dict, reset: bool = False):
        base = self.instances / row["id"]
        runtime = base / "runtime"
        runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
        link_path = runtime / "call-link.txt"
        if reset:
            link_path.unlink(missing_ok=True)
        config = {"link": None if reset else row["link"]}
        temp = base / "config.json.tmp"
        temp.write_text(json.dumps(config), encoding="utf-8")
        temp.chmod(0o640)
        if os.name != "nt":
            import grp
            import pwd

            uid = pwd.getpwnam("whitelist-bypass").pw_uid
            gid = grp.getgrnam("whitelist-bypass").gr_gid
            os.chown(base, 0, gid)
            base.chmod(0o750)
            os.chown(runtime, uid, gid)
            os.chown(temp, 0, gid)
        temp.replace(base / "config.json")

    def import_legacy(self, label: str, link: str) -> dict:
        """Register the live original process without restarting or duplicating it."""
        link = valid_link(link)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            old = c.execute(
                "SELECT * FROM accesses WHERE unit=?", ("telemost-creator.service",)
            ).fetchone()
            if old:
                return dict(old)
            self._reserve(c)
            access_id, now = uuid.uuid4().hex, time.time()
            c.execute(
                """INSERT INTO accesses
                (id,label,unit,desired,status,link,created,updated)
                VALUES (?,?,?,1,'ready',?,?,?)""",
                (access_id, label, "telemost-creator.service", link, now, now),
            )
        row = self.get(access_id)
        self._prepare(row)
        return row

    def _finish(self, row, status, *, link=None, error=None):
        with self.db() as c:
            result = c.execute(
                """UPDATE accesses SET status=?,link=?,error=?,
                operation=NULL,updated=? WHERE id=? AND revision=?""",
                (status, link, error, time.time(), row["id"], row["revision"]),
            )
            return bool(result.rowcount)

    def _current(self, row) -> bool:
        fresh = self.get(row["id"])
        return fresh["revision"] == row["revision"] and bool(fresh["desired"])

    def step(self):
        """One serialized job; safe to resume after API/process restart."""
        for row in self.list():
            if not row["operation"]:
                if (
                    row["desired"]
                    and row["status"] in {"ready", "creating"}
                    and not self.driver.active(row["unit"])
                ):
                    with self.db() as c:
                        c.execute(
                            """UPDATE accesses SET operation='start',
                            status='creating' WHERE id=? AND revision=?
                            AND operation IS NULL""",
                            (row["id"], row["revision"]),
                        )
                continue
            try:
                operation = row["operation"]
                if operation == "revoke" or not row["desired"]:
                    self.driver.control("stop", row["unit"])
                    if self.driver.active(row["unit"]):
                        raise TelemostError(502, "Service is still stopping")
                    self._finish(row, "revoked")
                    return
                if operation in {"restart", "recreate"}:
                    self.driver.control("stop", row["unit"])
                    if self.driver.active(row["unit"]):
                        raise TelemostError(502, "Service is still stopping")
                if not self._current(row):
                    return
                self._prepare(row, reset=operation == "recreate")
                if operation == "recreate":
                    with self.db() as c:
                        c.execute(
                            "UPDATE accesses SET link=NULL WHERE id=? AND revision=?",
                            (row["id"], row["revision"]),
                        )
                self.driver.control("start", row["unit"])
                deadline = time.monotonic() + self.startup_timeout
                while time.monotonic() < deadline and not self.stopping.is_set():
                    if not self._current(row):
                        self.driver.control("stop", row["unit"])
                        return
                    state = self.driver.readiness(row["unit"])
                    if state == "auth_required":
                        self.driver.control("stop", row["unit"])
                        self._finish(
                            row,
                            "auth_required",
                            error="Refresh Yandex session on the server",
                        )
                        return
                    path = self.instances / row["id"] / "runtime/call-link.txt"
                    if state == "ready" and path.exists():
                        links = path.read_text(encoding="utf-8").splitlines()
                        if links:
                            link = valid_link(links[-1])
                            if self._finish(row, "ready", link=link):
                                self._prepare(self.get(row["id"]))
                            return
                    if not self.driver.active(row["unit"]):
                        raise TelemostError(502, "Creator failed to start")
                    self.stopping.wait(0.5)
                if not self.stopping.is_set():
                    self.driver.control("stop", row["unit"])
                    self._finish(
                        row,
                        "error",
                        link=row["link"],
                        error="Creator readiness timed out",
                    )
            except Exception:  # noqa: BLE001 - contain worker failures without leaking secrets
                if not row["desired"]:
                    # Keep the reservation and retry until a stop is confirmed.
                    with self.db() as c:
                        c.execute(
                            """UPDATE accesses SET status='revoking',
                            error='Stop pending; retrying', updated=?
                            WHERE id=? AND revision=?""",
                            (time.time(), row["id"], row["revision"]),
                        )
                    return
                # Do not expose cookies, join URIs or raw platform responses.
                if row["desired"]:
                    try:
                        self.driver.control("stop", row["unit"])
                    except TelemostError:
                        pass
                self._finish(
                    row,
                    "error",
                    link=row["link"],
                    error="Creator operation failed; check server privately",
                )
            return

    def start(self):
        if os.name != "nt":
            import fcntl

            self.lock_file = (self.root / "manager.lock").open("a")
            fcntl.flock(self.lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _loop(self):
        while not self.stopping.is_set():
            try:
                self.step()
            except Exception:  # noqa: BLE001 - contain worker failures without leaking secrets
                logging.getLogger("amnezia.telemost").error(
                    "Telemost reconciliation failed; retrying (details suppressed)"
                )
            self.stopping.wait(1)

    def stop(self):
        self.stopping.set()
        if self.thread:
            self.thread.join(timeout=30)
        if self.lock_file and (not self.thread or not self.thread.is_alive()):
            self.lock_file.close()
