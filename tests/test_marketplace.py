import json

import httpx
from fastapi.testclient import TestClient

from sovereign.api import create_app
from sovereign.marketplace import MarketplaceEngine
from sovereign.transmutation import BENEFICIARY

VALUE = "0x38d7ea4c68000"  # 0.001 ETH


def _rpc_client(to=BENEFICIARY, value=VALUE, status="0x1"):
    def handler(request: httpx.Request) -> httpx.Response:
        method = json.loads(request.content)["method"]
        if method == "eth_chainId":
            result = "0x2105"  # 8453
        elif method == "eth_getTransactionByHash":
            result = {"to": to, "from": "0x" + "11" * 20, "value": value}
        elif method == "eth_getTransactionReceipt":
            result = {"status": status}
        else:
            result = None
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": result})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_generate_returns_structural_proof_and_no_content():
    asset = MarketplaceEngine().generate("تحليل سوق الذهب الآن")
    assert asset["proof"]["solver"] == "z3"
    assert asset["proof"]["status"] == "sat"
    assert asset["proof"]["scope"] == "structure"
    assert len(asset["content_hash"]) == 64
    assert asset["paid"] is False
    assert "content" not in asset
    assert asset["beneficiary"] == BENEFICIARY


def test_download_requires_payment():
    engine = MarketplaceEngine()
    asset = engine.generate("gold")
    result = engine.download(asset["asset_id"])
    assert result == {"ok": False, "status": 402, "reason": "payment_required"}


def test_verified_base_payment_unlocks_download(monkeypatch):
    monkeypatch.setenv("BASE_RPC_URL", "https://base.example")
    engine = MarketplaceEngine(client=_rpc_client())
    asset = engine.generate("gold")
    checked = engine.verify_payment(asset["asset_id"], "0x" + "ab" * 32)
    assert checked["verified"] is True
    assert checked["amount_eth"] == asset["price_eth"]
    download = engine.download(asset["asset_id"])
    assert download["ok"] is True
    assert download["content_hash"] == asset["content_hash"]
    assert "Not financial advice" in download["content"]


def test_wrong_recipient_is_rejected(monkeypatch):
    monkeypatch.setenv("BASE_RPC_URL", "https://base.example")
    engine = MarketplaceEngine(client=_rpc_client(to="0x" + "22" * 20))
    asset = engine.generate("gold")
    checked = engine.verify_payment(asset["asset_id"], "0x" + "ab" * 32)
    assert checked == {"verified": False, "reason": "wrong_recipient"}


def test_one_transaction_cannot_unlock_two_assets(monkeypatch):
    monkeypatch.setenv("BASE_RPC_URL", "https://base.example")
    engine = MarketplaceEngine(client=_rpc_client())
    first = engine.generate("gold")
    second = engine.generate("silver")
    tx = "0x" + "cd" * 32
    assert engine.verify_payment(first["asset_id"], tx)["verified"] is True
    assert engine.verify_payment(second["asset_id"], tx) == {"verified": False, "reason": "tx_reused"}


def test_marketplace_api_generates_without_fake_payment():
    client = TestClient(create_app())
    response = client.post("/marketplace/generate", json={"prompt": "تحليل سوق الذهب الآن"})
    assert response.status_code == 200
    body = response.json()
    assert body["proof"]["status"] == "sat"
    assert body["paid"] is False
    download = client.get(f"/marketplace/asset/{body['asset_id']}/download")
    assert download.status_code == 402


def test_ai_falls_back_to_template_without_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    asset = MarketplaceEngine().generate("gold", use_ai=True)
    assert asset["generation"] == {"mode": "template", "provider": "local"}
    assert asset["proof"]["status"] == "sat"
