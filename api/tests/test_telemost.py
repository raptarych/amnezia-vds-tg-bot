"""Capacity, durable lifecycle and authenticated API regression tests."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.telemost import TelemostError, TelemostManager

LINK = "https://telemost.yandex.ru/j/123456789"


class FakeDriver:
    def __init__(self):
        self.running = set()
        self.calls = []
        self.after_start = lambda: None
        self.fail_stop = False

    def active(self, unit):
        return unit in self.running

    def control(self, action, unit):
        self.calls.append((action, unit))
        if action == "stop":
            if self.fail_stop:
                raise TelemostError(502, "Stop failed")
            self.running.discard(unit)
        else:
            self.running.add(unit)
            self.after_start()

    def readiness(self, unit):
        return "ready"


@pytest.fixture
def manager(tmp_path, monkeypatch):
    m = TelemostManager(
        tmp_path / "db",
        tmp_path / "instances",
        driver=FakeDriver(),
        startup_timeout=0.1,
    )
    # Platform-neutral fake filesystem ownership; production unit uses Linux ownership.
    original = m._prepare
    if __import__("os").name != "nt":

        def prepare(row, reset=False):
            import os

            real = os.chown
            monkeypatch.setattr(os, "chown", lambda *a: None)
            import grp
            import pwd

            monkeypatch.setattr(
                pwd, "getpwnam", lambda _: type("U", (), {"pw_uid": 0})()
            )
            monkeypatch.setattr(
                grp, "getgrnam", lambda _: type("G", (), {"gr_gid": 0})()
            )
            original(row, reset)
            monkeypatch.setattr(os, "chown", real)

        monkeypatch.setattr(m, "_prepare", prepare)
    return m


def start_ready(m, row, link=LINK):
    def write():
        p = m.instances / row["id"] / "runtime/call-link.txt"
        p.write_text(link)

    m.driver.after_start = write
    m.step()
    assert m.get(row["id"])["status"] == "ready"


def test_concurrent_capacity_and_idempotency(manager):
    def reserve(i):
        try:
            return manager.create(f"Device {i}", f"request:{i}")
        except TelemostError as exc:
            assert exc.status == 409
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = [r for r in pool.map(reserve, range(8)) if r]
    assert len(rows) == 2
    r = rows[0]
    assert manager.create(r["label"], r["request_key"])["id"] == r["id"]
    assert len(manager.list()) == 2


def test_restart_keeps_link_recreate_replaces_and_revoke_isolates(manager):
    first = manager.create("Phone", "one")
    start_ready(manager, first)
    second = manager.create("Tablet", "two")
    start_ready(manager, second, LINK + "2")
    manager.action(first["id"], "restart")
    start_ready(manager, first)
    import json

    config = json.loads((manager.instances / first["id"] / "config.json").read_text())
    assert config["link"] == LINK
    manager.action(first["id"], "recreate")
    start_ready(manager, first, LINK + "3")
    assert manager.get(first["id"])["link"] == LINK + "3"
    manager.action(first["id"], "revoke")
    manager.step()
    assert manager.get(first["id"])["status"] == "revoked"
    assert manager.get(first["id"])["link"] is None
    assert manager.driver.active(second["unit"])
    with pytest.raises(TelemostError):
        manager.action(first["id"], "restart")
    manager.step()
    assert not manager.driver.active(first["unit"])


def test_failed_stop_keeps_slot_and_retries(manager):
    first = manager.create("Phone", "one")
    start_ready(manager, first)
    manager.create("Tablet", "two")
    manager.action(first["id"], "revoke")
    manager.driver.fail_stop = True
    manager.step()
    assert manager.get(first["id"])["status"] == "revoking"
    with pytest.raises(TelemostError):
        manager.create("Third", "three")
    manager.driver.fail_stop = False
    manager.step()
    assert manager.get(first["id"])["status"] == "revoked"
    manager.create("Third", "three")


def test_revoke_during_creation_never_publishes_link(manager):
    row = manager.create("Phone", "one")
    manager.driver.after_start = lambda: manager.action(row["id"], "revoke")
    manager.step()
    assert manager.get(row["id"])["link"] is None
    manager.step()
    assert manager.get(row["id"])["status"] == "revoked"
    assert not manager.driver.active(row["unit"])


def test_import_and_api_restart_preserve_live_creator(manager):
    manager.driver.running.add("telemost-creator.service")
    row = manager.import_legacy("Existing phone", LINK)
    assert not manager.driver.calls
    another = TelemostManager(manager.root, manager.instances, driver=manager.driver)
    assert another.get(row["id"])["link"] == LINK
    another.step()
    assert not manager.driver.calls
    assert another.import_legacy("Again", LINK)["id"] == row["id"]


def test_reconciliation_recovers_stopped_desired_service(manager):
    row = manager.create("Phone", "one")
    start_ready(manager, row)
    manager.driver.running.clear()
    manager.step()
    assert manager.get(row["id"])["operation"] == "start"
    start_ready(manager, row)
    assert manager.get(row["id"])["link"] == LINK


def test_api_auth_capacity_and_qr(manager, tmp_path, monkeypatch):
    secret = tmp_path / "secret"
    secret.write_text("test-secret")
    monkeypatch.setenv("AMNEZIA_API_SECRET_FILE", str(secret))
    get_settings.cache_clear()
    app.state.telemost = manager
    client = TestClient(app)
    url = "/telemost/accesses"
    try:
        assert client.get(url).status_code == 401
        headers = {"X-API-Secret": "test-secret", "Idempotency-Key": "one"}
        r = client.post(url, json={"label": "Phone"}, headers=headers)
        assert r.status_code == 202
        assert r.headers["cache-control"] == "no-store"
        row = manager.get(r.json()["id"])
        start_ready(manager, row)
        r = client.get(url + "/" + row["id"] + "/qr", headers=headers)
        assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
        assert client.get(url + "/invalid", headers=headers).status_code == 404
        client.post(
            url, json={"label": "Tablet"}, headers={**headers, "Idempotency-Key": "two"}
        )
        assert (
            client.post(
                url,
                json={"label": "Third"},
                headers={**headers, "Idempotency-Key": "three"},
            ).status_code
            == 409
        )
    finally:
        app.state.telemost = None
        get_settings.cache_clear()
