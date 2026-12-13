"""MIoT specs from miot-spec.org: what each model's services, properties and actions mean."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import httpx

SPEC_URL = "https://miot-spec.org/miot-spec-v2"
CACHE_TTL = 7 * 24 * 3600


def cache_dir() -> Path:
    env = os.environ.get("XIAOMI_CLOUD_CACHE")
    return Path(env).expanduser() if env else Path.home() / ".cache" / "xiaomi-cloud-mcp"


def _urn_name(urn: str) -> str:
    """`urn:miot-spec-v2:property:brightness:00000003:yeelink-color:1` -> `brightness`."""
    parts = urn.split(":")
    return parts[3] if len(parts) > 3 else urn


class Specs:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self._transport = transport
        self._instances: dict[str, str] | None = None
        self._specs: dict[str, dict[str, Any]] = {}

    async def _get_json(self, url: str, cache_name: str) -> Any:
        path = cache_dir() / cache_name
        if path.exists() and time.time() - path.stat().st_mtime < CACHE_TTL:
            return json.loads(path.read_text())
        async with httpx.AsyncClient(timeout=30, transport=self._transport) as c:
            r = await c.get(url)
            r.raise_for_status()
            data = r.json()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return data

    async def urn_for(self, model: str) -> str | None:
        if self._instances is None:
            data = await self._get_json(f"{SPEC_URL}/instances?status=released", "instances.json")
            best: dict[str, tuple[int, str]] = {}
            for inst in data.get("instances", []):
                m, v = inst.get("model"), int(inst.get("version", 0))
                if m and (m not in best or v > best[m][0]):
                    best[m] = (v, inst["type"])
            self._instances = {m: t for m, (_, t) in best.items()}
        return self._instances.get(model)

    async def for_model(self, model: str) -> dict[str, Any] | None:
        """A compact spec: services with named properties and actions."""
        if model in self._specs:
            return self._specs[model]
        urn = await self.urn_for(model)
        if not urn:
            return None
        safe = urn.replace(":", "_")
        raw = await self._get_json(f"{SPEC_URL}/instance?type={urn}", f"spec_{safe}.json")
        services = []
        for s in raw.get("services", []):
            props = []
            for p in s.get("properties", []):
                prop = {
                    "piid": p["iid"],
                    "name": _urn_name(p["type"]),
                    "description": p.get("description", ""),
                    "format": p.get("format"),
                    "access": p.get("access", []),
                }
                if p.get("unit") and p["unit"] != "none":
                    prop["unit"] = p["unit"]
                if p.get("value-range"):
                    prop["range"] = p["value-range"]
                if p.get("value-list"):
                    prop["values"] = {v["value"]: v["description"] for v in p["value-list"]}
                props.append(prop)
            actions = [
                {
                    "aiid": a["iid"],
                    "name": _urn_name(a["type"]),
                    "description": a.get("description", ""),
                    "in": a.get("in", []),
                }
                for a in s.get("actions", [])
            ]
            services.append(
                {
                    "siid": s["iid"],
                    "name": _urn_name(s["type"]),
                    "description": s.get("description", ""),
                    "properties": props,
                    "actions": actions,
                }
            )
        spec = {"urn": urn, "services": services}
        self._specs[model] = spec
        return spec


def find_service(spec: dict[str, Any], ref: str | int) -> dict[str, Any]:
    for s in spec["services"]:
        if str(s["siid"]) == str(ref) or s["name"] == ref:
            return s
    names = [f"{s['siid']}:{s['name']}" for s in spec["services"]]
    raise KeyError(f"no service {ref!r}; services: {names}")


def find_property(service: dict[str, Any], ref: str | int) -> dict[str, Any]:
    for p in service["properties"]:
        if str(p["piid"]) == str(ref) or p["name"] == ref:
            return p
    names = [f"{p['piid']}:{p['name']}" for p in service["properties"]]
    raise KeyError(f"no property {ref!r} in {service['name']}; properties: {names}")


def find_action(service: dict[str, Any], ref: str | int) -> dict[str, Any]:
    for a in service["actions"]:
        if str(a["aiid"]) == str(ref) or a["name"] == ref:
            return a
    names = [f"{a['aiid']}:{a['name']}" for a in service["actions"]]
    raise KeyError(f"no action {ref!r} in {service['name']}; actions: {names}")
