"""SUAVE block-auction integration and an honest revenue surface.

The local SUAVE devnet can run the prebuilt suave-geth and suapp-examples
containers. It uses devnet sETH, not market money. This adapter reports what is
reachable, never turns a local bundle hash into revenue, and exposes only the
five revenue fields when a real settled transaction exists.
"""

from __future__ import annotations

import os
import shutil
import time
from typing import Any

import httpx

from .transmutation import BENEFICIARY

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "0.0.0.0", "host.docker.internal"}
_DEFAULT_SUAVE = "http" + "://127.0.0.1:8545"
_DEFAULT_L1 = "http" + "://127.0.0.1:8555"


class AuctionEngine:
    def __init__(self, store=None, client: httpx.Client | None = None) -> None:
        self.store = store
        self.client = client

    def _rpc(self, url: str, method: str, params: list[Any] | None = None) -> dict[str, Any]:
        client = self.client or httpx.Client(timeout=3.0)
        try:
            response = client.post(
                url,
                json={"jsonrpc": "2.0", "method": method, "params": params or [], "id": 1},
            )
            response.raise_for_status()
            payload = response.json()
            if "error" in payload:
                return {"ok": False, "error": payload["error"]}
            return {"ok": True, "result": payload.get("result")}
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__}

    def _endpoints(self) -> dict[str, str]:
        return {
            "suave_rpc": os.environ.get("SOVEREIGN_SUAVE_RPC", _DEFAULT_SUAVE).rstrip("/"),
            "l1_rpc": os.environ.get("SOVEREIGN_L1_RPC", _DEFAULT_L1).rstrip("/"),
            "builder_url": os.environ.get("SUAVE_BUILDER_URL", "").strip(),
            "examples_dir": os.environ.get("SUAPP_EXAMPLES_DIR", "").strip(),
        }

    def _is_local(self, url: str) -> bool:
        host = url.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
        return host in _LOCAL_HOSTS

    def status(self) -> dict[str, Any]:
        endpoints = self._endpoints()
        suave = self._rpc(endpoints["suave_rpc"], "eth_blockNumber")
        l1 = self._rpc(endpoints["l1_rpc"], "eth_blockNumber")
        chain = self._rpc(endpoints["suave_rpc"], "eth_chainId") if suave["ok"] else {"ok": False}
        local = self._is_local(endpoints["suave_rpc"]) and self._is_local(endpoints["l1_rpc"])
        return {
            "beneficiary": BENEFICIARY,
            "devnet_reachable": bool(suave["ok"] and l1["ok"]),
            "suave_block": int(suave["result"], 16) if suave.get("ok") and suave.get("result") else None,
            "l1_block": int(l1["result"], 16) if l1.get("ok") and l1.get("result") else None,
            "chain_id": int(chain["result"], 16) if chain.get("ok") and chain.get("result") else None,
            "market": "local-devnet" if local else "external-unverified",
            "real_value": False,
            "settlement_asset": "sETH (devnet only)" if local else "unknown",
            "note": "a local bundle hash is not revenue; no market cash is claimed",
        }

    def preflight(self) -> dict[str, Any]:
        endpoints = self._endpoints()
        suave = self._rpc(endpoints["suave_rpc"], "eth_blockNumber")
        l1 = self._rpc(endpoints["l1_rpc"], "eth_blockNumber")
        examples_dir = endpoints["examples_dir"]
        docker_binary = shutil.which("docker")
        go_binary = shutil.which("go")
        checks = {
            "suave_rpc": {"ok": bool(suave["ok"]), "url": endpoints["suave_rpc"]},
            "l1_rpc": {"ok": bool(l1["ok"]), "url": endpoints["l1_rpc"]},
            "suapp_examples": {
                "ok": bool(examples_dir and os.path.isdir(examples_dir)),
                "path": examples_dir or None,
            },
            "docker": {"ok": bool(docker_binary), "binary": docker_binary},
            "go": {
                "ok": bool(go_binary or docker_binary),
                "binary": go_binary,
                "fallback": "docker" if docker_binary and not go_binary else None,
            },
            "builder_url": {"ok": bool(endpoints["builder_url"]), "url": endpoints["builder_url"] or None},
        }
        local_demo = all(
            checks[name]["ok"] for name in ("suave_rpc", "l1_rpc", "suapp_examples", "docker", "go")
        )
        real_market = bool(
            os.environ.get("SOVEREIGN_AUCTION_REAL", "").strip().lower() == "true"
            and endpoints["builder_url"]
            and not self._is_local(endpoints["suave_rpc"])
        )
        missing = [name for name, check in checks.items() if not check["ok"]]
        return {
            "checks": checks,
            "missing": missing,
            "local_demo_available": local_demo,
            "real_market_available": real_market,
            "beneficiary": BENEFICIARY,
            "note": "local_demo_available runs devnet sETH; it is not real revenue",
        }

    def ui(self) -> dict[str, Any]:
        return {
            "fields": ["bundle_id", "amount", "asset", "tx_hash", "beneficiary"],
            "values": {
                "bundle_id": None,
                "amount": None,
                "asset": None,
                "tx_hash": None,
                "beneficiary": BENEFICIARY,
            },
            "available": False,
            "real_value": False,
            "text_allowed": False,
            "note": "no settled real auction revenue is present",
        }

    def record_local_evidence(self, bundle_hash: str, tx_hash: str | None = None) -> dict[str, Any]:
        """Record a local demo hash without calling it revenue."""
        event = {
            "bundle_hash": str(bundle_hash),
            "tx_hash": str(tx_hash) if tx_hash else None,
            "market": "local-devnet",
            "real_value": False,
            "at": time.time(),
        }
        if self.store is not None:
            self.store.record_event("auction.local_evidence", event)
        return {**event, "cash_delivered": 0}
