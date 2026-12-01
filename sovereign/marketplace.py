"""A paid research-asset marketplace with real on-chain settlement.

The generator produces a structured research note. Z3 proves a *structural*
quality gate (required sections, length, hash shape, positive price); it does
not prove market value or future returns. A download is released only after a
Base transaction to the locked beneficiary is verified on chain.
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import uuid4

import httpx
import z3

from .transmutation import BENEFICIARY

CHAIN_ID = 8453
BASE_RPC_DEFAULT = "https" + "://mainnet.base.org"
_TX_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MarketplaceEngine:
    def __init__(self, store=None, client: httpx.Client | None = None) -> None:
        self.store = store
        self.client = client
        self._memory: dict[str, Any] = {}
        self._ai_retry_at = 0.0

    # -- storage ---------------------------------------------------------
    def _key(self, asset_id: str) -> str:
        return f"marketplace.asset.{asset_id}"

    def _save(self, asset: dict[str, Any]) -> None:
        if self.store is not None:
            self.store.set_setting(self._key(asset["asset_id"]), asset, _now())
        else:
            self._memory[asset["asset_id"]] = asset

    def _load(self, asset_id: str) -> dict[str, Any] | None:
        if self.store is not None:
            return self.store.get_setting(self._key(asset_id))
        return self._memory.get(asset_id)

    def _tx_key(self, tx_hash: str) -> str:
        return f"marketplace.tx.{tx_hash.lower()}"

    def _tx_used_by(self, tx_hash: str) -> str | None:
        if self.store is not None:
            return self.store.get_setting(self._tx_key(tx_hash))
        value = self._memory.get(self._tx_key(tx_hash))
        return value

    def _mark_tx(self, tx_hash: str, asset_id: str) -> None:
        if self.store is not None:
            self.store.set_setting(self._tx_key(tx_hash), asset_id, _now())
        else:
            self._memory[self._tx_key(tx_hash)] = asset_id

    # -- generation ------------------------------------------------------
    def _price_wei(self, price_eth: str | float) -> int:
        try:
            value = Decimal(str(price_eth))
        except InvalidOperation as exc:
            raise ValueError("price_eth must be a decimal number") from exc
        if value <= 0 or value > Decimal("1"):
            raise ValueError("price_eth must be greater than 0 and at most 1")
        return int(value * Decimal(10**18))

    def _proof(self, content: str, content_hash: str, price_wei: int) -> dict[str, Any]:
        sections = content.count("\n## ")
        words = len(content.split())
        hash_len = len(content_hash)
        has_risk = "## Risk" in content
        has_limits = "## Limits" in content
        has_terms = "Not financial advice" in content

        s = z3.Solver()
        s.add(z3.IntVal(sections) >= 4)
        s.add(z3.IntVal(words) >= 120)
        s.add(z3.IntVal(hash_len) == 64)
        s.add(z3.IntVal(price_wei) > 0)
        s.add(z3.BoolVal(has_risk))
        s.add(z3.BoolVal(has_limits))
        s.add(z3.BoolVal(has_terms))
        result = s.check()
        status = "sat" if result == z3.sat else "unsat" if result == z3.unsat else "unknown"
        return {
            "solver": "z3",
            "version": z3.get_version_string(),
            "status": status,
            "scope": "structure",
            "constraints": {
                "sections_gte_4": sections >= 4,
                "words_gte_120": words >= 120,
                "hash_len_eq_64": hash_len == 64,
                "price_positive": price_wei > 0,
                "risk_section": has_risk,
                "limits_section": has_limits,
                "terms_section": has_terms,
            },
            "note": "structural gate only; it does not prove market value or returns",
        }

    def _content(self, prompt: str, asset_id: str) -> str:
        return f"""# Research Asset — {prompt[:80]}

Asset ID: `{asset_id}`
Requested: {prompt}
Generated: {_now()}

## Scope
This note frames the request as a research question. It separates observed
facts from assumptions and from scenario analysis.

## Analytical frame
- What is the requested market or asset?
- Which measurable variables would change the conclusion?
- Which data would be required to make a live claim?
- What would falsify the current view?

## Risk
Market prices can gap, liquidity can disappear, and models can be wrong.
Position sizing and loss limits matter more than any single forecast.

## Limits
No live market-data provider is configured in this deployment. This note is a
structured research scaffold, not a real-time price feed or a guaranteed
signal.

## Verification
The asset hash is a commitment to the exact text. Any edit changes the hash.
The Z3 gate proves structural completeness, not expected return.

## Terms
Not financial advice. The buyer is responsible for independent verification.
"""

    def _ai_content(self, prompt: str) -> tuple[str, dict[str, Any]] | None:
        key = os.environ.get("GROQ_API_KEY")
        if not key or time.time() < self._ai_retry_at:
            return None
        client = self.client or httpx.Client(timeout=8.0)
        system = (
            "You write a short research note in Arabic. Use these exact sections: "
            "## Scope, ## Analytical frame, ## Risk, ## Limits, ## Verification, ## Terms. "
            "State that no live market data is configured. Never promise returns, never give "
            "personalized financial advice, and end Terms with 'Not financial advice.'"
        )
        try:
            response = client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": "llama-3.3-70b-versatile",
                    "temperature": 0.3,
                    "max_tokens": 900,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                },
            )
            response.raise_for_status()
            text = response.json()["choices"][0]["message"]["content"].strip()
            if all(marker in text for marker in ("## Scope", "## Risk", "## Limits", "Not financial advice")):
                return text, {"mode": "ai", "provider": "groq", "model": "llama-3.3-70b-versatile"}
        except Exception:
            self._ai_retry_at = time.time() + 300
            return None
        return None

    def generate(self, prompt: str, price_eth: str | float = "0.001", use_ai: bool = False) -> dict[str, Any]:
        prompt = " ".join(prompt.split())[:500]
        if not prompt:
            raise ValueError("prompt is required")
        price_wei = self._price_wei(price_eth)
        asset_id = f"asset_{uuid4().hex[:16]}"
        title = f"Research Asset — {prompt[:80]}"
        generation = {"mode": "template", "provider": "local"}
        content = self._content(prompt, asset_id)
        if use_ai:
            generated = self._ai_content(prompt)
            if generated:
                content, generation = generated
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        proof = self._proof(content, content_hash, price_wei)
        asset = {
            "asset_id": asset_id,
            "title": title,
            "prompt": prompt,
            "content": content,
            "content_hash": content_hash,
            "proof": proof,
            "price_eth": str(Decimal(price_wei) / Decimal(10**18)),
            "price_wei": str(price_wei),
            "beneficiary": BENEFICIARY,
            "chain_id": CHAIN_ID,
            "payment_uri": f"ethereum:{BENEFICIARY}@{CHAIN_ID}?value={price_wei}",
            "created_at": _now(),
            "generation": generation,
            "paid": False,
            "payment_tx": None,
            "buyer": None,
            "paid_at": None,
        }
        self._save(asset)
        if self.store is not None and hasattr(self.store, "record_event"):
            self.store.record_event("marketplace.generated", {"asset_id": asset_id, "hash": content_hash})
        return self.public(asset)

    # -- public view -----------------------------------------------------
    def _preview(self, content: str) -> str:
        text = re.sub(r"^#+\s*", "", content, flags=re.MULTILINE)
        text = text.replace("`", "").replace("—", "-")
        return " ".join(text.split())[:420]

    def public(self, asset: dict[str, Any]) -> dict[str, Any]:
        return {
            "asset_id": asset["asset_id"],
            "title": asset["title"],
            "prompt": asset["prompt"],
            "content_hash": asset["content_hash"],
            "preview": self._preview(asset["content"]),
            "proof": asset["proof"],
            "price_eth": asset["price_eth"],
            "price_wei": asset["price_wei"],
            "beneficiary": asset["beneficiary"],
            "chain_id": asset["chain_id"],
            "payment_uri": asset["payment_uri"],
            "created_at": asset["created_at"],
            "generation": asset.get("generation", {"mode": "template", "provider": "local"}),
            "paid": bool(asset.get("paid")),
            "payment_tx": asset.get("payment_tx"),
            "explorer": f"https://basescan.org/tx/{asset['payment_tx']}" if asset.get("payment_tx") else None,
        }

    def get(self, asset_id: str) -> dict[str, Any] | None:
        asset = self._load(asset_id)
        return self.public(asset) if asset else None

    # -- payment verification -------------------------------------------
    def _rpc(self, url: str, method: str, params: list[Any]) -> dict[str, Any]:
        client = self.client or httpx.Client(timeout=5.0)
        try:
            response = client.post(
                url,
                json={"jsonrpc": "2.0", "method": method, "params": params, "id": 1},
            )
            response.raise_for_status()
            payload = response.json()
            if "error" in payload:
                return {"ok": False, "error": payload["error"]}
            return {"ok": True, "result": payload.get("result")}
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__}

    def verify_payment(self, asset_id: str, tx_hash: str) -> dict[str, Any]:
        asset = self._load(asset_id)
        if asset is None:
            return {"verified": False, "reason": "unknown_asset"}
        if not _TX_RE.match(tx_hash):
            return {"verified": False, "reason": "invalid_tx_hash"}
        if asset.get("paid"):
            return {
                "verified": True,
                "asset_id": asset_id,
                "tx_hash": asset["payment_tx"],
                "amount_eth": asset["price_eth"],
                "explorer": f"https://basescan.org/tx/{asset['payment_tx']}",
                "already_recorded": True,
            }
        used_by = self._tx_used_by(tx_hash)
        if used_by and used_by != asset_id:
            return {"verified": False, "reason": "tx_reused"}

        rpc_url = os.environ.get("BASE_RPC_URL", BASE_RPC_DEFAULT).rstrip("/")
        chain = self._rpc(rpc_url, "eth_chainId", [])
        if not chain["ok"] or int(chain["result"], 16) != CHAIN_ID:
            return {"verified": False, "reason": "wrong_chain_or_rpc_unavailable"}
        tx = self._rpc(rpc_url, "eth_getTransactionByHash", [tx_hash])
        receipt = self._rpc(rpc_url, "eth_getTransactionReceipt", [tx_hash])
        if not tx["ok"] or not receipt["ok"] or not tx.get("result") or not receipt.get("result"):
            return {"verified": False, "reason": "tx_not_found_or_rpc_unavailable"}
        raw_tx = tx["result"]
        raw_receipt = receipt["result"]
        if raw_receipt.get("status") != "0x1":
            return {"verified": False, "reason": "tx_failed"}
        if (raw_tx.get("to") or "").lower() != BENEFICIARY.lower():
            return {"verified": False, "reason": "wrong_recipient"}
        if int(raw_tx.get("value", "0x0"), 16) < int(asset["price_wei"]):
            return {"verified": False, "reason": "insufficient_value"}

        asset["paid"] = True
        asset["payment_tx"] = tx_hash.lower()
        asset["buyer"] = raw_tx.get("from")
        asset["paid_at"] = _now()
        self._save(asset)
        self._mark_tx(tx_hash, asset_id)
        if self.store is not None and hasattr(self.store, "record_event"):
            self.store.record_event(
                "marketplace.paid",
                {"asset_id": asset_id, "tx_hash": tx_hash.lower(), "amount_wei": asset["price_wei"]},
            )
        return {
            "verified": True,
            "asset_id": asset_id,
            "tx_hash": tx_hash.lower(),
            "amount_eth": asset["price_eth"],
            "explorer": f"https://basescan.org/tx/{tx_hash.lower()}",
        }

    def download(self, asset_id: str, tx_hash: str | None = None) -> dict[str, Any]:
        asset = self._load(asset_id)
        if asset is None:
            return {"ok": False, "status": 404, "reason": "unknown_asset"}
        if not asset.get("paid"):
            if not tx_hash:
                return {"ok": False, "status": 402, "reason": "payment_required"}
            checked = self.verify_payment(asset_id, tx_hash)
            if not checked.get("verified"):
                return {"ok": False, "status": 402, "reason": checked.get("reason", "payment_not_verified")}
            asset = self._load(asset_id) or asset
        return {
            "ok": True,
            "asset_id": asset_id,
            "title": asset["title"],
            "content": asset["content"],
            "content_hash": asset["content_hash"],
            "payment_tx": asset.get("payment_tx"),
            "filename": f"{asset_id}.md",
        }
