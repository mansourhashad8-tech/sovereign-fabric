import httpx
from fastapi.testclient import TestClient

from sovereign.api import create_app
from sovereign.embodiment import EmbodimentBridge
from sovereign.store import FabricStore


def _bridge(monkeypatch, handler=None):
    store = FabricStore()
    client = httpx.Client(transport=httpx.MockTransport(handler)) if handler else None
    return store, EmbodimentBridge(store, client=client)


def test_no_device_is_configured_by_default(monkeypatch):
    for key in ("SOVEREIGN_DEVICE_URL", "SOVEREIGN_DEVICE_TOKEN", "SOVEREIGN_DEVICE_KIND"):
        monkeypatch.delenv(key, raising=False)
    store, bridge = _bridge(monkeypatch)
    try:
        status = bridge.status()
        assert status["configured"] is False
        assert status["verified"] is False
        assert status["physical_body"] is False
        assert status["physical_ready"] is False
    finally:
        store.close()


def test_plan_is_device_neutral_and_not_a_build(monkeypatch):
    store, bridge = _bridge(monkeypatch)
    try:
        plan = bridge.plan("build a robot arm", quantity=1, budget_usd=100)
        assert plan["commands"][0] == "check_emergency_stop"
        assert plan["requires_verification"] is True
        assert plan["physical_built"] is False
        assert plan["physical_effect"] is False
        assert plan["blueprint"]["materialization_status"] == "design_and_digital_twin_only"
    finally:
        store.close()


def test_execute_refuses_without_confirmation_or_device(monkeypatch):
    for key in ("SOVEREIGN_DEVICE_URL", "SOVEREIGN_DEVICE_TOKEN", "SOVEREIGN_DEVICE_KIND"):
        monkeypatch.delenv(key, raising=False)
    store, bridge = _bridge(monkeypatch)
    try:
        try:
            bridge.execute("build a robot arm", confirm=False)
        except ValueError as exc:
            assert "confirm=true" in str(exc)
        else:
            raise AssertionError("expected confirmation error")
        result = bridge.execute("build a robot arm", confirm=True)
        assert result["status"] == "blocked"
        assert result["physical_built"] is False
    finally:
        store.close()


def test_verified_device_can_accept_a_job_but_not_prove_a_build(monkeypatch):
    monkeypatch.setenv("SOVEREIGN_DEVICE_URL", "https://device.example")
    monkeypatch.setenv("SOVEREIGN_DEVICE_TOKEN", "test-token")
    monkeypatch.setenv("SOVEREIGN_DEVICE_KIND", "robot")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/identity":
            return httpx.Response(
                200,
                json={
                    "device_id": "dev-1",
                    "kind": "robot",
                    "emergency_stop": True,
                    "capabilities": ["move", "inspect"],
                },
            )
        if request.url.path == "/execute":
            return httpx.Response(200, json={"accepted": True, "device_id": "dev-1"})
        return httpx.Response(404)

    store, bridge = _bridge(monkeypatch, handler)
    try:
        probe = bridge.probe()
        assert probe["verified"] is True
        assert bridge.status()["physical_ready"] is True
        result = bridge.execute("build a robot arm", confirm=True)
        assert result["device_accepted"] is True
        assert result["physical_built"] is False
        assert result["inspection_required"] is True
    finally:
        store.close()


def test_embodiment_api_reports_no_body_and_guards_execution(monkeypatch):
    for key in ("SOVEREIGN_DEVICE_URL", "SOVEREIGN_DEVICE_TOKEN", "SOVEREIGN_DEVICE_KIND"):
        monkeypatch.delenv(key, raising=False)
    client = TestClient(create_app())
    status = client.get("/embodiment/status")
    assert status.status_code == 200
    assert status.json()["physical_body"] is False

    plan = client.post("/embodiment/plan", json={"intent": "build a robot arm"})
    assert plan.status_code == 200
    assert plan.json()["physical_built"] is False

    blocked = client.post(
        "/embodiment/execute", json={"intent": "build a robot arm", "confirm": False}
    )
    assert blocked.status_code == 400

    refused = client.post(
        "/embodiment/execute", json={"intent": "build a robot arm", "confirm": True}
    )
    assert refused.status_code == 200
    assert refused.json()["status"] == "blocked"
