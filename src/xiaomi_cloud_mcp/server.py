"""MCP tools over the Xiaomi Mi Home cloud (MIoT devices of any region)."""

from __future__ import annotations

import asyncio
import functools
import logging
from collections.abc import Awaitable, Callable
from importlib.metadata import version
from typing import Annotated, Any

import httpx
from mcp.types import ToolAnnotations
from pydantic import Field

try:  # mcp >= 2: FastMCP was renamed to MCPServer
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP
    from mcp.server.fastmcp.exceptions import ToolError

    def MCPServer(name: str, version: str) -> FastMCP:  # noqa: N802
        server = FastMCP(name)
        server._mcp_server.version = version  # FastMCP has no argument for it
        return server


from .cloud import SERVERS, CloudError, MiCloud, load_account, save_account
from .spec import Specs, find_action, find_property, find_service

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
CONTROL = ToolAnnotations(destructiveHint=True, idempotentHint=False, openWorldHint=True)

logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO lines carry signed URLs

mcp = MCPServer("xiaomi-cloud", version=version("xiaomi-cloud-mcp"))
specs = Specs()
_cloud: MiCloud | None = None
_devices: dict[str, dict[str, Any]] = {}
_loading = asyncio.Lock()


class XiaomiError(ToolError):
    """An error whose message the client should see."""


def _tool(annotations: ToolAnnotations) -> Callable[[Callable], Callable]:
    """Register a tool whose errors reach the client: the SDK hides all but ToolError."""

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def run(*args: Any, **kwargs: Any) -> Any:
            try:
                return await fn(*args, **kwargs)
            except ToolError:
                raise
            except CloudError as exc:
                raise XiaomiError(str(exc)) from exc
            except httpx.HTTPStatusError as exc:  # only the spec site; its URLs hold no secrets
                host, code = exc.request.url.host, exc.response.status_code
                raise XiaomiError(f"{host} answered HTTP {code}") from exc
            except httpx.RequestError as exc:
                # Not str(exc): it can quote the Cookie header with the token.
                host, reason = exc.request.url.host, type(exc).__name__
                raise XiaomiError(f"request to {host} failed: {reason}") from exc
            except Exception as exc:
                raise XiaomiError(f"unexpected {type(exc).__name__}") from exc

        return mcp.tool(annotations=annotations)(run)

    return decorator


def _get_cloud() -> MiCloud:
    global _cloud
    if _cloud is None:
        account = load_account()
        if not account:
            raise XiaomiError("not logged in; run `xiaomi-cloud-mcp login` in a terminal")
        _cloud = MiCloud(account)
    return _cloud


async def _discover_servers(cloud: MiCloud) -> list[str]:
    failures: list[Exception] = []

    async def probe(server: str) -> str | None:
        try:
            return server if await cloud.devices(server) else None
        except (CloudError, httpx.RequestError) as exc:
            failures.append(exc)
            return None

    found = [s for s in await asyncio.gather(*(probe(s) for s in SERVERS)) if s]
    if failures and not found:
        raise failures[0]
    if not failures:  # otherwise a region that was down would be forgotten for good
        cloud.account = {**cloud.account, "servers": found}
        save_account(cloud.account)
    return found


async def _load_devices(refresh: bool = False) -> dict[str, dict[str, Any]]:
    if _devices and not refresh:
        return _devices
    async with _loading:  # an older answer must not overwrite a newer one
        if refresh or not _devices:
            _devices.clear()  # if a request fails, the next call reads the list again
            _devices.update(await _read_devices())
    return _devices


async def _read_devices() -> dict[str, dict[str, Any]]:
    cloud = _get_cloud()
    servers = cloud.account.get("servers") or await _discover_servers(cloud)
    if not servers:
        raise XiaomiError(f"no devices on any Xiaomi server ({', '.join(SERVERS)})")
    devices: dict[str, dict[str, Any]] = {}
    for server in servers:
        rooms: dict[str, tuple[str, str]] = {}
        try:
            for home in await cloud.homes(server):
                for room in home.get("roomlist") or []:
                    for did in room.get("dids") or []:
                        rooms[str(did)] = (home.get("name", ""), room.get("name", ""))
        except CloudError:
            pass  # rooms are a nicety; the device list is what matters
        for d in await cloud.devices(server):
            did = str(d["did"])
            home, room = rooms.get(did, ("", ""))
            devices[did] = {
                "did": did,
                "name": d.get("name", ""),
                "model": d.get("model", ""),
                "online": bool(d.get("isOnline")),
                "server": server,
                "home": home,
                "room": room,
            }
    return devices


async def _device(ref: str) -> dict[str, Any]:
    devices = await _load_devices()
    if ref in devices:
        return devices[ref]
    low = ref.strip().lower()
    exact = [d for d in devices.values() if d["name"].lower() == low]
    if len(exact) == 1:
        return exact[0]
    part = [d for d in devices.values() if low in d["name"].lower()]
    if len(part) == 1:
        return part[0]
    names = sorted(d["name"] for d in (exact or part or devices.values()))
    raise XiaomiError(f"device {ref!r} matches {len(exact or part)} devices: {names}")


async def _spec(dev: dict[str, Any]) -> dict[str, Any]:
    spec = await specs.for_model(dev["model"])
    if not spec:
        raise XiaomiError(f"no MIoT spec for model {dev['model']}")
    return spec


def _check(results: list[dict[str, Any]], what: str) -> None:
    bad = [r for r in results if r.get("code", 0) != 0]
    if bad:
        raise XiaomiError(f"{what} refused: {bad}")


def _lookup(fn: Any, *args: Any) -> Any:
    try:
        return fn(*args)
    except KeyError as e:
        raise XiaomiError(e.args[0]) from None


@_tool(READ_ONLY)
async def list_devices(
    refresh: Annotated[bool, Field(description="Re-read the list from the cloud")] = False,
) -> list[dict[str, Any]]:
    """All Mi Home devices of the account: id, name, model, online, home and room."""
    return list((await _load_devices(refresh)).values())


@_tool(READ_ONLY)
async def get_device(
    device: Annotated[str, Field(description="Device id or name (a unique part is enough)")],
) -> dict[str, Any]:
    """One device with its MIoT spec and the current value of every readable property."""
    dev = await _device(device)
    spec = await _spec(dev)
    readable = [(s, p) for s in spec["services"] for p in s["properties"] if "read" in p["access"]]
    params = [{"did": dev["did"], "siid": s["siid"], "piid": p["piid"]} for s, p in readable]
    values: dict[tuple[int, int], Any] = {}
    for i in range(0, len(params), 30):
        for r in await _get_cloud().get_props(dev["server"], params[i : i + 30]):
            if r.get("code", 0) == 0 and "value" in r:
                values[(r["siid"], r["piid"])] = r["value"]
    services = []
    for s in spec["services"]:
        if s["name"] == "device-information":
            continue
        props = []
        for p in s["properties"]:
            item = {k: v for k, v in p.items() if k != "description" or v != p["name"]}
            if (s["siid"], p["piid"]) in values:
                item["value"] = values[(s["siid"], p["piid"])]
            props.append(item)
        services.append({**s, "properties": props})
    return {**dev, "spec": spec["urn"], "services": services}


@_tool(CONTROL)
async def set_property(
    device: Annotated[str, Field(description="Device id or name")],
    service: Annotated[str, Field(description="Service name or siid, e.g. light")],
    property: Annotated[str, Field(description="Property name or piid, e.g. brightness")],
    value: Annotated[Any, Field(description="New value in the property's format")],
) -> dict[str, Any]:
    """Set one MIoT property, e.g. light/on=true or light/brightness=40."""
    dev = await _device(device)
    svc = _lookup(find_service, await _spec(dev), service)
    prop = _lookup(find_property, svc, property)
    if "write" not in prop["access"]:
        raise XiaomiError(f"{svc['name']}/{prop['name']} is read-only")
    p = {"did": dev["did"], "siid": svc["siid"], "piid": prop["piid"], "value": value}
    _check(await _get_cloud().set_props(dev["server"], [p]), "set_property")
    return {"device": dev["name"], "set": f"{svc['name']}/{prop['name']}", "value": value}


@_tool(CONTROL)
async def call_action(
    device: Annotated[str, Field(description="Device id or name")],
    service: Annotated[str, Field(description="Service name or siid")],
    action: Annotated[str, Field(description="Action name or aiid, e.g. toggle")],
    args: Annotated[list[Any] | None, Field(description="Action input values, in order")] = None,
) -> dict[str, Any]:
    """Run one MIoT action of a device."""
    dev = await _device(device)
    svc = _lookup(find_service, await _spec(dev), service)
    act = _lookup(find_action, svc, action)
    res = await _get_cloud().action(
        dev["server"], dev["did"], svc["siid"], act["aiid"], args or []
    )
    if isinstance(res, dict) and res.get("code", 0) != 0:
        raise XiaomiError(f"action refused: {res}")
    return {"device": dev["name"], "action": f"{svc['name']}/{act['name']}", "result": res}


def _clamp(value: int, rng: list[int] | None) -> int:
    if rng and len(rng) >= 2:
        return max(rng[0], min(rng[1], value))
    return value


@_tool(CONTROL)
async def light(
    device: Annotated[str, Field(description="Lamp id or name")],
    on: Annotated[bool | None, Field(description="Turn on or off")] = None,
    brightness: Annotated[
        int | None, Field(description="Brightness, percent", ge=1, le=100)
    ] = None,
    color_temp_k: Annotated[int | None, Field(description="White temperature, kelvin")] = None,
    rgb: Annotated[str | None, Field(description="Color as #RRGGBB")] = None,
) -> dict[str, Any]:
    """Lamp shortcut: power, brightness, white temperature or color in one call.

    Setting brightness, temperature or color also turns the lamp on.
    """
    dev = await _device(device)
    svc = _lookup(find_service, await _spec(dev), "light")
    props = {p["name"]: p for p in svc["properties"]}
    want: list[tuple[str, Any]] = []
    if on is False:
        want.append(("on", False))
    else:
        if on or any(v is not None for v in (brightness, color_temp_k, rgb)):
            want.append(("on", True))
        if brightness is not None:
            want.append(
                ("brightness", _clamp(brightness, props.get("brightness", {}).get("range")))
            )
        if color_temp_k is not None:
            ct = props.get("color-temperature", {})
            want.append(("color-temperature", _clamp(color_temp_k, ct.get("range"))))
        if rgb is not None:
            want.append(("color", int(rgb.lstrip("#"), 16)))
    if not want:
        raise XiaomiError("nothing to change: give on, brightness, color_temp_k or rgb")
    missing = [n for n, _ in want if n not in props]
    if missing:
        raise XiaomiError(f"this lamp has no {missing}; it has {sorted(props)}")
    params = [
        {"did": dev["did"], "siid": svc["siid"], "piid": props[n]["piid"], "value": v}
        for n, v in want
    ]
    _check(await _get_cloud().set_props(dev["server"], params), "light")
    return {"device": dev["name"], "set": dict(want)}


@_tool(CONTROL)
async def rename_device(
    device: Annotated[str, Field(description="Device id or current name")],
    name: Annotated[str, Field(description="New name", min_length=1, max_length=64)],
) -> dict[str, Any]:
    """Rename a device in the Mi Home account."""
    dev = await _device(device)
    await _get_cloud().rename(dev["server"], dev["did"], name)
    await _load_devices(refresh=True)
    return {"did": dev["did"], "was": dev["name"], "now": _devices[dev["did"]]["name"]}


@_tool(CONTROL)
async def set_room(
    device: Annotated[str, Field(description="Device id or name")],
    room: Annotated[str, Field(description="Name of an existing room in the device's home")],
) -> dict[str, Any]:
    """Move a device to another room of its Mi Home home."""
    dev = await _device(device)
    cloud = _get_cloud()
    rooms = [
        r
        for h in await cloud.homes(dev["server"])
        if dev["did"]
        in (h.get("dids") or [])
        + [d for r in h.get("roomlist") or [] for d in r.get("dids") or []]
        for r in h.get("roomlist") or []
    ]
    target = next((r for r in rooms if r["name"].lower() == room.strip().lower()), None)
    if target is None:
        raise XiaomiError(f"no room {room!r}; rooms: {[r['name'] for r in rooms]}")
    await cloud.move_to_room(dev["server"], target, dev["did"])
    await _load_devices(refresh=True)
    return {"device": dev["name"], "room": _devices[dev["did"]]["room"]}
