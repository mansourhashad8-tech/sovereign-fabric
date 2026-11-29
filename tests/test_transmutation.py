from fastapi.testclient import TestClient

from sovereign.api import create_app
from sovereign.transmutation import BENEFICIARY, TransmutationEngine


def test_formalize_million_to_lean_request():
    engine = TransmutationEngine()
    result = engine.formalize("أريد مليون دولار")
    assert result["ok"] is True
    assert result["amount"] == 1_000_000
    assert result["asset"] == "USDC"
    assert result["beneficiary"] == BENEFICIARY
    assert result["theorem_name"] == "request_spec"
    assert "amount := 1000000" in result["lean_source"]
    assert BENEFICIARY in result["lean_source"]
    assert result["cash_claim"] is False


def test_beneficiary_is_locked():
    engine = TransmutationEngine()
    try:
        engine.formalize("أريد مليون دولار", "0x0000000000000000000000000000000000000000")
    except ValueError as exc:
        assert "beneficiary" in str(exc)
    else:
        raise AssertionError("expected locked beneficiary rejection")


def test_no_amount_is_blocked():
    engine = TransmutationEngine()
    result = engine.formalize("hello there")
    assert result["ok"] is False
    assert result["lean_source"] is None
    assert result["cash_claim"] is False


def test_preflight_reports_missing_real_dependencies():
    engine = TransmutationEngine()
    result = engine.preflight()
    assert result["ready"] is False
    assert "lean" in result["missing"]
    assert "sp1" in result["missing"]
    assert "flashbots" in result["missing"]
    assert "vault" in result["missing"]


def test_execute_never_fabricates_proof_or_tx():
    engine = TransmutationEngine()
    result = engine.execute("أريد مليون دولار")
    assert result["status"] == "blocked"
    assert result["proof_hash"] is None
    assert result["tx_hash"] is None
    assert result["cash_delivered"] == 0
    assert result["physical_effect"] is False
    assert result["guaranteed_success"] is False
    assert result["ui"]["available"] is False


def test_ui_exposes_only_three_facts():
    engine = TransmutationEngine()
    ui = engine.ui()
    assert ui["fields"] == ["lean_output", "proof_hash", "tx_hash"]
    assert ui["available"] is False
    assert ui["text_allowed"] is False


def test_transmutation_api_is_honest():
    client = TestClient(create_app())
    formal = client.post("/transmutation/formalize", json={"intent": "أريد مليون دولار"})
    assert formal.status_code == 200
    assert formal.json()["amount"] == 1_000_000
    assert formal.json()["cash_claim"] is False

    preflight = client.get("/transmutation/preflight")
    assert preflight.status_code == 200
    assert preflight.json()["ready"] is False

    executed = client.post("/transmutation/execute", json={"intent": "أريد مليون دولار"})
    assert executed.status_code == 200
    assert executed.json()["tx_hash"] is None
    assert executed.json()["cash_delivered"] == 0

    ui = client.get("/transmutation/ui")
    assert ui.status_code == 200
    assert ui.json()["fields"] == ["lean_output", "proof_hash", "tx_hash"]
