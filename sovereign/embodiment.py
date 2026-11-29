"""A verified hardware-in-the-loop bridge.

No device is present by default. The bridge can probe a configured HTTPS
device, verify its identity and emergency-stop capability, produce a
device-neutral command plan, and submit a confirmed job. Acceptance by a device
is not proof that a physical object was built; inspection is still required.
"""

from __future__ import annotations

import hashlib
import os
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from .materialization import Materialization

_ALLOWED_KINDS = {"printer", "robot", "sensor", "actuator", "cell"}


class EmbodimentBridge:
    def __init__(self, store, client: httpx.Client | None = None) -> None:
        self.store = store
        self.client = client
        self.materialization = Materialization(store)
        self._verified = False
        self._device: dict[str, Any] = {}

    def _config(self) -> dict[str, str]:
        return {
            "url": os.environ.get("SOVEREIGN_DEVICE_URL", "").strip().rstrip("/"),
            "token": os.environ.get("SOVEREIGN_DEVICE_TOKEN", "").strip(),
            "kind": os.environ.get("SOVEREIGN_DEVICE_KIND", "").strip().lower(),
        }

    def _http(self) -> httpx.Client:
        return self.client or httpx.Client(timeout=6.0)

    def status(self) -> dict[str, Any]:
        config = self._config()
        return {
            "configured": bool(config["url"] and config["token"]),
            "verified": self._verified,
            "kind": self._device.get("kind") or config["kind"] or None,
            "device_id": self._device.get("device_id"),
            "physical_body": False,
            "physical_ready": bool(self._verified and self._device.get("emergency_stop")),
            "requires_human_oversight": True,
            "note": (
                "A verified device is an interface, not a body. Acceptance of a job "
                "is not proof of a completed physical object."
            ),
        }

    def probe(self) -> dict[str, Any]:
        config = self._config()
        if not config["url"] or not config["token"]:
            self._verified = False
            return {
                **self.status(),
                "ok": False,
                "reason": "SOVEREIGN_DEVICE_URL and SOVEREIGN_DEVICE_TOKEN are not configured",
            }
        parsed = urlparse(config["url"])
        if parsed.scheme != "https":
            self._verified = False
            return {
                **self.status(),
                "ok": False,
                "reason": "the device URL must use https",
            }
        try:
            response = self._http().get(
                f"{config['url']}/identity",
                headers={"Authorization": f"Bearer {config['token']}"},
            )
            response.raise_for_status()
            identity = response.json()
        except Exception as exc:
            self._verified = False
            return {
                **self.status(),
                "ok": False,
                "reason": f"device probe failed: {type(exc).__name__}",
            }
        kind = str(identity.get("kind", "")).lower()
        device_id = str(identity.get("device_id", ""))
        emergency_stop = bool(identity.get("emergency_stop"))
        capabilities = identity.get("capabilities", [])
        valid = bool(device_id and kind in _ALLOWED_KINDS and emergency_stop and isinstance(capabilities, list))
        self._verified = valid
        self._device = (
            {
                "kind": kind,
                "device_id": device_id,
                "emergency_stop": emergency_stop,
                "capabilities": capabilities if isinstance(capabilities, list) else [],
            }
            if valid
            else {}
        )
        self.store.record_event(
            "embodiment.verify",
            {
                "verified": valid,
                "kind": kind,
                "device_id": device_id,
                "emergency_stop": emergency_stop,
                "capabilities": self._device["capabilities"],
                "at": time.time(),
            },
        )
        return {
            **self.status(),
            "ok": valid,
            "reason": "identity verified" if valid else "device identity is incomplete or unsupported",
            "identity": self._device,
        }

    def plan(self, intent: str, quantity: int = 1, budget_usd: float = 0.0) -> dict[str, Any]:
        blueprint = self.materialization.blueprint(intent, quantity=quantity, budget_usd=budget_usd)
        return {
            "intent_hash": hashlib.sha256(str(intent).encode("utf-8")).hexdigest()[:16],
            "blueprint": blueprint,
            "commands": [
                "check_emergency_stop",
                "home",
                "load_feedstock",
                "execute_job",
                "inspect",
                "park",
            ],
            "requires_verification": True,
            "requires_human_oversight": True,
            "physical_built": False,
            "physical_effect": False,
            "note": "device-neutral commands; no hardware is commanded until a device is verified",
        }

    def execute(
        self,
        intent: str,
        quantity: int = 1,
        budget_usd: float = 0.0,
        confirm: bool = False,
    ) -> dict[str, Any]:
        if not confirm:
            raise ValueError("confirm=true is required for a physical job")
        status = self.status()
        if not status["verified"]:
            return {
                "status": "blocked",
                "physical_built": False,
                "physical_effect": False,
                "reason": "no verified device",
                "next_action": "configure a real HTTPS device, then call /embodiment/probe",
            }
        config = self._config()
        plan = self.plan(intent, quantity=quantity, budget_usd=budget_usd)
        job_id = f"job.{plan['intent_hash']}"
        try:
            response = self._http().post(
                f"{config['url']}/execute",
                headers={"Authorization": f"Bearer {config['token']}"},
                json={
                    "job_id": job_id,
                    "commands": plan["commands"],
                    "intent_hash": plan["intent_hash"],
                },
            )
            response.raise_for_status()
            receipt = response.json()
        except Exception as exc:
            return {
                "status": "failed",
                "physical_built": False,
                "physical_effect": False,
                "job_id": job_id,
                "reason": f"device job failed: {type(exc).__name__}",
                "next_action": "inspect the device and retry only after a fresh probe",
            }
        accepted = bool(receipt.get("accepted")) and receipt.get("device_id") == self._device.get("device_id")
        result = {
            "status": "accepted" if accepted else "rejected",
            "job_id": job_id,
            "device_id": receipt.get("device_id"),
            "device_accepted": accepted,
            "physical_built": False,
            "physical_effect": False,
            "inspection_required": True,
            "receipt": receipt,
            "note": "device acceptance is not proof of a built object; inspection is still required",
        }
        self.store.record_event(
            "embodiment.job",
            {
                "job_id": job_id,
                "status": result["status"],
                "device_accepted": accepted,
                "physical_built": False,
                "at": time.time(),
            },
        )
        return result
