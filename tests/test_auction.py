import json
import shutil

import httpx
from fastapi.testclient import TestClient

from sovereign.api import create_app
from sovereign.auction import AuctionEngine
from sovereign.transmutation import BENEFICIARY


def _client():
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        method = payload.get("method")
        result = {"eth_blockNumber": "0x4", "eth_chainId": "0x1"}.get(method, "0x0")
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": result})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_status_reports_local_devnet_without_real_value():
    engine = AuctionEngine(client=_client())
    status = engine.status()
    assert status["devnet_reachable"] is True
    assert status["market"] == "local-devnet"
    assert status["suave_block"] == 4
    assert status["real_value"] is False
    assert status["beneficiary"] == BENEFICIARY


def test_preflight_reports_local_demo_available(monkeypatch, tmp_path):
    monkeypatch.setenv("SUAPP_EXAMPLES_DIR", str(tmp_path))
    monkeypatch.setenv("SUAVE_BUILDER_URL", "http://host.docker.internal:1234")
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    engine = AuctionEngine(client=_client())
    result = engine.preflight()
    assert result["local_demo_available"] is True
    assert result["real_market_available"] is False
    assert result["missing"] == []


def test_ui_exposes_only_revenue_fields():
    engine = AuctionEngine(client=_client())
    ui = engine.ui()
    assert ui["fields"] == ["bundle_id", "amount", "asset", "tx_hash", "beneficiary"]
    assert ui["available"] is False
    assert ui["real_value"] is False
    assert ui["values"]["beneficiary"] == BENEFICIARY


def test_local_bundle_evidence_is_not_cash():
    engine = AuctionEngine(client=_client())
    result = engine.record_local_evidence("0x" + "11" * 32, "0x" + "22" * 32)
    assert result["market"] == "local-devnet"
    assert result["real_value"] is False
    assert result["cash_delivered"] == 0


def test_auction_api_has_no_fake_revenue():
    client = TestClient(create_app())
    ui = client.get("/auction/ui")
    assert ui.status_code == 200
    assert ui.json()["available"] is False
    assert ui.json()["real_value"] is False
