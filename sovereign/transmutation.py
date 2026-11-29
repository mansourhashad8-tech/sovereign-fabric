"""Integration adapters for Lean 4, SP1, Flashbots, and Aave/Morpho.

This is a control plane, not a money printer. It can turn an intent into a
Lean 4 request specification and it can call real adapters when they are
installed. With no Lean binary, no SP1 wrapper, no relay, and no vault, it
returns a blocked trace with no proof hash and no transaction hash.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any

BENEFICIARY = "0xe3d1c7dcd5e95b6441716b65f9c46b73e91b4d47"


def _normalize_digits(text: str) -> str:
    table = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    return text.translate(table)


def _parse_amount(text: str) -> int | None:
    lowered = _normalize_digits(text).casefold()
    match = re.search(r"(\d[\d,]*)\s*(million|billion|thousand|k|m|b|مليون|مليار|ألف|الف)", lowered)
    if match:
        value = int(match.group(1).replace(",", ""))
        unit = match.group(2)
        multiplier = 1_000_000 if unit in {"million", "m", "مليون"} else 1_000_000_000 if unit in {"billion", "b", "مليار"} else 1_000 if unit in {"thousand", "k", "ألف", "الف"} else 1
        return value * multiplier
    if re.search(r"\b(a|one)?\s*million\b|مليون", lowered):
        return 1_000_000
    if re.search(r"\b(a|one)?\s*billion\b|مليار", lowered):
        return 1_000_000_000
    if re.search(r"\b(a|one)?\s*thousand\b|ألف|الف", lowered):
        return 1_000
    match = re.search(r"\d[\d,]*", lowered)
    return int(match.group(0).replace(",", "")) if match else None


def _parse_asset(text: str) -> str:
    lowered = text.casefold()
    return "ETH" if any(token in lowered for token in ("eth", "ether", "إيثيريوم", "ايثيريوم")) else "USDC"


class LeanAdapter:
    def status(self) -> dict[str, Any]:
        binary = os.environ.get("LEAN_BIN", "").strip() or shutil.which("lean")
        available = bool(binary)
        version = None
        if available:
            try:
                proc = subprocess.run(
                    [binary, "--version"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
                version = (proc.stdout or proc.stderr).strip().splitlines()[0] if (proc.stdout or proc.stderr).strip() else None
            except Exception:
                version = None
        return {"available": available, "binary": binary, "version": version, "ok": available}

    def check(self, source: str) -> dict[str, Any]:
        status = self.status()
        if not status["available"]:
            return {"ok": False, "status": "blocked", "reason": "Lean binary is not installed"}
        path = None
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".lean", delete=False, encoding="utf-8") as handle:
                handle.write(source)
                path = handle.name
            proc = subprocess.run(
                [status["binary"], path],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            return {
                "ok": proc.returncode == 0,
                "status": "checked" if proc.returncode == 0 else "failed",
                "returncode": proc.returncode,
                "stdout": proc.stdout[-2000:],
                "stderr": proc.stderr[-2000:],
            }
        except Exception as exc:
            return {"ok": False, "status": "failed", "reason": type(exc).__name__}
        finally:
            if path and os.path.exists(path):
                os.unlink(path)


class Sp1Adapter:
    def status(self) -> dict[str, Any]:
        binary = os.environ.get("SP1_BIN", "").strip() or shutil.which("sp1")
        cargo = shutil.which("cargo")
        return {
            "available": bool(binary),
            "binary": binary,
            "cargo": bool(cargo),
            "ok": bool(binary),
            "adapter_contract": "SP1_BIN prove <lean-file> -> JSON with proof_hash",
        }

    def prove_source(self, source: str) -> dict[str, Any]:
        path = None
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".lean", delete=False, encoding="utf-8") as handle:
                handle.write(source)
                path = handle.name
            return self.prove(path)
        finally:
            if path and os.path.exists(path):
                os.unlink(path)

    def prove(self, lean_path: str) -> dict[str, Any]:
        status = self.status()
        if not status["available"]:
            return {"ok": False, "status": "blocked", "reason": "SP1 wrapper is not installed"}
        try:
            proc = subprocess.run(
                [status["binary"], "prove", lean_path],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            payload = json.loads((proc.stdout or "{}").strip() or "{}")
            proof_hash = payload.get("proof_hash")
            return {
                "ok": bool(proc.returncode == 0 and proof_hash),
                "status": "proved" if proc.returncode == 0 and proof_hash else "failed",
                "proof_hash": proof_hash,
                "stderr": proc.stderr[-2000:],
            }
        except Exception as exc:
            return {"ok": False, "status": "failed", "reason": type(exc).__name__}


class FlashbotsAdapter:
    def status(self) -> dict[str, Any]:
        endpoint = os.environ.get("SUAVE_ENDPOINT", "").strip() or os.environ.get("FLASHBOTS_RELAY", "").strip()
        return {"configured": bool(endpoint), "ok": bool(endpoint), "endpoint_set": bool(endpoint)}

    def submit(self, proof_hash: str) -> dict[str, Any]:
        if not self.status()["configured"]:
            return {"ok": False, "status": "blocked", "reason": "no Flashbots/SUAVE endpoint configured"}
        return {
            "ok": False,
            "status": "blocked",
            "reason": "relay submission adapter requires a signed bundle and a funded account",
        }


class VaultAdapter:
    def status(self) -> dict[str, Any]:
        rpc = bool(os.environ.get("RPC_URL", "").strip())
        market = os.environ.get("AAVE_POOL", "").strip() or os.environ.get("MORPHO_BLUE", "").strip()
        executor = os.environ.get("SOVEREIGN_VAULT_EXECUTOR", "").strip()
        return {
            "rpc_configured": rpc,
            "market_configured": bool(market),
            "executor_configured": bool(executor),
            "ok": bool(rpc and market and executor),
        }

    def settle(self, proof_hash: str, amount: int, asset: str) -> dict[str, Any]:
        status = self.status()
        if not status["ok"]:
            return {
                "ok": False,
                "status": "blocked",
                "reason": "vault needs RPC_URL, AAVE_POOL or MORPHO_BLUE, and SOVEREIGN_VAULT_EXECUTOR",
            }
        return {
            "ok": False,
            "status": "blocked",
            "reason": "a proof of a request is not collateral; the vault has no verified liquidity or credit",
        }


class TransmutationEngine:
    def __init__(self, store=None) -> None:
        self.store = store
        self.lean = LeanAdapter()
        self.sp1 = Sp1Adapter()
        self.flashbots = FlashbotsAdapter()
        self.vault = VaultAdapter()

    def formalize(self, intent: str, beneficiary: str = BENEFICIARY) -> dict[str, Any]:
        text = str(intent).strip()
        if not text:
            raise ValueError("intent must not be empty")
        if beneficiary != BENEFICIARY:
            raise ValueError("beneficiary is locked to the sovereign address")
        amount = _parse_amount(text)
        asset = _parse_asset(text)
        if amount is None:
            return {
                "ok": False,
                "status": "blocked",
                "reason": "no amount was found in the intent",
                "beneficiary": BENEFICIARY,
                "asset": asset,
                "lean_source": None,
                "theorem_name": None,
                "cash_claim": False,
            }
        theorem = "request_spec"
        source = f'''/-- The request, not a payment. -/
structure SovereignRequest where
  beneficiary : String
  amount : Nat
  asset : String
deriving Repr

def request : SovereignRequest := {{
  beneficiary := "{BENEFICIARY}",
  amount := {amount},
  asset := "{asset}"
}}

theorem {theorem} :
    request.beneficiary = "{BENEFICIARY}" ∧ request.amount = {amount} ∧ request.asset = "{asset}" := by
  unfold request
  simp
'''
        return {
            "ok": True,
            "status": "formalized",
            "intent_hash": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
            "beneficiary": BENEFICIARY,
            "amount": amount,
            "asset": asset,
            "theorem_name": theorem,
            "lean_source": source,
            "proof_obligation": "Lean checks the request record; it does not prove funding or liquidity.",
            "cash_claim": False,
        }

    def preflight(self) -> dict[str, Any]:
        checks = {
            "lean": self.lean.status(),
            "sp1": self.sp1.status(),
            "flashbots": self.flashbots.status(),
            "vault": self.vault.status(),
            "node": {"ok": bool(shutil.which("node")), "binary": shutil.which("node")},
            "docker": {"ok": bool(shutil.which("docker")), "binary": shutil.which("docker")},
        }
        missing = [name for name, check in checks.items() if not check.get("ok")]
        return {
            "checks": checks,
            "ready": not missing,
            "missing": missing,
            "beneficiary": BENEFICIARY,
            "note": "ready means the adapters and credentials exist; it is not a guarantee of profit or liquidity",
        }

    def execute(self, intent: str, beneficiary: str = BENEFICIARY) -> dict[str, Any]:
        formal = self.formalize(intent, beneficiary)
        preflight = self.preflight()
        stages = [
            {
                "stage": "formalize",
                "status": formal["status"],
                "ok": formal["ok"],
            }
        ]
        lean_result = {"ok": False, "status": "blocked", "reason": "no Lean source"}
        if formal["ok"] and formal["lean_source"]:
            lean_result = self.lean.check(formal["lean_source"])
        stages.append({"stage": "lean_check", "status": lean_result["status"], "ok": lean_result["ok"]})

        proof_hash = None
        if lean_result["ok"]:
            proof = self.sp1.prove_source(formal["lean_source"])
            proof_hash = proof.get("proof_hash")
            stages.append({"stage": "sp1_prove", "status": proof["status"], "ok": proof["ok"]})
        else:
            stages.append({"stage": "sp1_prove", "status": "blocked", "ok": False})

        tx_hash = None
        if proof_hash:
            relay = self.flashbots.submit(proof_hash)
            stages.append({"stage": "flashbots_submit", "status": relay["status"], "ok": relay["ok"]})
            if relay["ok"]:
                tx_hash = relay.get("tx_hash")
        else:
            stages.append({"stage": "flashbots_submit", "status": "blocked", "ok": False})

        settlement = {"ok": False, "status": "blocked", "reason": "no proof"}
        if proof_hash:
            settlement = self.vault.settle(proof_hash, formal.get("amount", 0), formal.get("asset", "USDC"))
        stages.append({"stage": "vault_settle", "status": settlement["status"], "ok": settlement["ok"]})

        blocked = any(not stage["ok"] for stage in stages)
        result = {
            "status": "blocked" if blocked else "submitted",
            "intent_hash": formal.get("intent_hash"),
            "lean_source": formal.get("lean_source"),
            "proof_hash": proof_hash,
            "tx_hash": tx_hash,
            "cash_delivered": 0,
            "physical_effect": False,
            "guaranteed_success": False,
            "stages": stages,
            "preflight": preflight,
            "settlement": settlement,
            "ui": {
                "lean_output": formal.get("lean_source"),
                "proof_hash": proof_hash,
                "tx_hash": tx_hash,
                "available": bool(proof_hash and tx_hash),
            },
            "note": "A request specification and a proof are not cash. No transaction is fabricated.",
        }
        if self.store is not None:
            self.store.record_event(
                "transmutation.run",
                {
                    "intent_hash": result["intent_hash"],
                    "status": result["status"],
                    "proof_hash": proof_hash,
                    "tx_hash": tx_hash,
                    "cash_delivered": 0,
                    "at": time.time(),
                },
            )
        return result

    def ui(self) -> dict[str, Any]:
        return {
            "fields": ["lean_output", "proof_hash", "tx_hash"],
            "values": {"lean_output": None, "proof_hash": None, "tx_hash": None},
            "available": False,
            "text_allowed": False,
            "note": "only three facts may be displayed; no narrative response",
        }
