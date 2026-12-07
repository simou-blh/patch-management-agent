"""Tests de conformite au AGENT_INTEGRATION_CONTRACT v1.0 (checklist de l'enseignant)."""
import importlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
H_A = {"X-Tenant-Id": "tenant-a", "Authorization": "Bearer key-a"}
H_B = {"X-Tenant-Id": "tenant-b", "Authorization": "Bearer key-b"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import main

    importlib.reload(main)  # nouvelle base SQLite isolee par test
    return TestClient(main.app, raise_server_exceptions=False)


def assert_envelope(resp):
    body = resp.json()
    assert set(body) == {"status", "data", "error"}, body
    assert body["status"] in ("ok", "error")
    return body


def test_manifest_valid():
    m = json.loads((ROOT / "agent.manifest.json").read_text(encoding="utf-8"))
    assert m["filiere"] == "cybersecurite"
    assert m["slug"] and m["team_name"]
    for key in ("health", "activate", "deactivate", "status", "config_schema", "exchange_notify", "base_url"):
        assert key in m["endpoints"]
    assert m["produces"] == [] and m["consumes"] == []


def test_health_and_config_schema(client):
    assert assert_envelope(client.get("/health"))["status"] == "ok"
    assert assert_envelope(client.get("/config-schema"))["data"]["type"] == "object"


def test_activate_status_deactivate(client):
    assert assert_envelope(client.post("/tenant/activate", json={"config": {}}, headers=H_A))["data"]["activated"]
    assert assert_envelope(client.get("/tenant/tenant-a/status"))["data"]["state"] == "running"
    body = assert_envelope(client.post("/tenant/deactivate", headers=H_A))
    assert body["data"] == {"deactivated": True, "data_purged": True}
    r = client.get("/tenant/tenant-a/status")
    assert r.status_code == 404 and assert_envelope(r)["status"] == "error"


def test_errors_use_envelope(client):
    r = client.post("/tenant/activate", json={"config": {}})  # X-Tenant-Id manquant
    assert r.status_code == 400 and assert_envelope(r)["status"] == "error"
    r = client.post("/tenant/activate", content="pas du json", headers={"Content-Type": "application/json"})
    assert assert_envelope(r)["status"] == "error"


def test_tenant_isolation_and_purge(client):
    client.post("/tenant/activate", json={"config": {}}, headers=H_A)
    client.post("/tenant/activate", json={"config": {}}, headers=H_B)
    # A ne peut pas lire le statut de B
    r = client.get("/tenant/tenant-b/status", headers=H_A)
    assert r.status_code == 403 and assert_envelope(r)["status"] == "error"
    # desactiver A ne touche pas B
    client.post("/tenant/deactivate", headers=H_A)
    assert client.get("/tenant/tenant-b/status").status_code == 200
    assert client.get("/tenant/tenant-a/status").status_code == 404