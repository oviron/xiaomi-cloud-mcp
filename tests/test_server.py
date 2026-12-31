import asyncio
import base64
import json
import stat
import subprocess
import sys
from importlib.metadata import version

import httpx
import pytest

from xiaomi_cloud_mcp import cloud, server, spec

SPEC = {
    "type": "urn:miot-spec-v2:device:light:0000A001:yeelink-color:1",
    "services": [
        {
            "iid": 1,
            "type": "urn:miot-spec-v2:service:device-information:00007801:yeelink-color:1",
            "properties": [],
            "actions": [],
        },
        {
            "iid": 2,
            "type": "urn:miot-spec-v2:service:light:00007802:yeelink-color:1",
            "properties": [
                {
                    "iid": 1,
                    "type": "urn:miot-spec-v2:property:on:00000006:yeelink-color:1",
                    "format": "bool",
                    "access": ["read", "write"],
                },
                {
                    "iid": 2,
                    "type": "urn:miot-spec-v2:property:brightness:00000003:yeelink-color:1",
                    "format": "uint8",
                    "access": ["read", "write"],
                    "value-range": [1, 100, 1],
                },
                {
                    "iid": 3,
                    "type": "urn:miot-spec-v2:property:color-temperature:0000000F:yeelink-color:1",
                    "format": "uint32",
                    "access": ["read", "write"],
                    "value-range": [1700, 6500, 1],
                },
            ],
            "actions": [
                {"iid": 1, "type": "urn:miot-spec-v2:action:toggle:00002811:yeelink:1", "in": []}
            ],
        },
    ],
}


def test_rc4_roundtrip_and_drop():
    key = b"0123456789abcdef"
    data = b'{"code":0,"result":[]}'
    enc = cloud.rc4(key, data)
    assert enc != data and cloud.rc4(key, enc) == data


def test_encrypted_request_decrypts_back():
    ssec = base64.b64encode(b"s" * 16).decode()
    nonce = cloud.gen_nonce(1_700_000_000_000)
    fields = cloud.encrypt_params("/home/device_list", ssec, nonce, {"data": '{"a":1}'})
    assert set(fields) == {"data", "rc4_hash__", "signature", "ssecurity", "_nonce"}
    key = base64.b64decode(cloud.signed_nonce(ssec, nonce))
    assert cloud.rc4(key, base64.b64decode(fields["data"])) == b'{"a":1}'
    body = base64.b64encode(cloud.rc4(key, b'{"code":0}')).decode()
    assert cloud.decrypt_body(ssec, nonce, body) == {"code": 0}


class FakeCloud:
    def __init__(self):
        self.account = {"servers": ["ru"]}
        self.sets = []
        self.moved = set()

    async def homes(self, server):
        return [
            {
                "name": "Мой дом",
                "dids": [],
                "roomlist": [
                    {
                        "id": "r1",
                        "name": "Спальня",
                        "dids": [d for d in ("1", "2") if d not in self.moved],
                    },
                    {"id": "r2", "name": "Кухня", "dids": list(self.moved)},
                ],
            }
        ]

    async def move_to_room(self, server, room, did):
        assert room["id"] == "r2"
        self.moved.add(did)

    async def devices(self, server):
        return [
            {"did": "1", "name": "Люстра 1", "model": "yeelink.light.color1", "isOnline": True},
            {"did": "2", "name": "Люстра 2", "model": "yeelink.light.color1", "isOnline": True},
        ]

    async def get_props(self, server, params):
        return [{**p, "code": 0, "value": 50} for p in params]

    async def set_props(self, server, params):
        self.sets.append(params)
        return [{**p, "code": 0} for p in params]


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setenv("XIAOMI_CLOUD_CACHE", str(tmp_path))
    fc = FakeCloud()
    monkeypatch.setattr(server, "_cloud", fc)
    server._devices.clear()
    (tmp_path / "instances.json").write_text(
        json.dumps(
            {"instances": [{"model": "yeelink.light.color1", "version": 1, "type": SPEC["type"]}]}
        )
    )
    (tmp_path / f"spec_{SPEC['type'].replace(':', '_')}.json").write_text(json.dumps(SPEC))
    monkeypatch.setattr(server, "specs", spec.Specs())
    return fc


async def test_devices_have_rooms_and_names_resolve(fake):
    devs = await server.list_devices()
    assert {d["room"] for d in devs} == {"Спальня"}
    assert (await server._device("люстра 2"))["did"] == "2"
    with pytest.raises(server.XiaomiError, match="matches 2"):
        await server._device("Люстра")


async def test_get_device_reads_values(fake):
    dev = await server.get_device("Люстра 1")
    light = next(s for s in dev["services"] if s["name"] == "light")
    assert {p["name"]: p["value"] for p in light["properties"]}["brightness"] == 50


async def test_light_sets_on_and_clamps(fake):
    res = await server.light("Люстра 1", brightness=40, color_temp_k=9000)
    assert res["set"] == {"on": True, "brightness": 40, "color-temperature": 6500}
    assert [p["piid"] for p in fake.sets[0]] == [1, 2, 3]
    with pytest.raises(server.XiaomiError, match="no \\['color'\\]"):
        await server.light("Люстра 1", rgb="#ff0000")


async def test_set_property_by_name(fake):
    await server.set_property("Люстра 2", "light", "on", False)
    assert fake.sets[-1] == [{"did": "2", "siid": 2, "piid": 1, "value": False}]


async def test_set_room_moves_and_reads_back(fake):
    res = await server.set_room("Люстра 2", "кухня")
    assert res == {"device": "Люстра 2", "room": "Кухня"}
    with pytest.raises(server.XiaomiError, match="rooms"):
        await server.set_room("Люстра 1", "Ванная")


def test_server_reports_its_version():
    init = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        },
    }
    with subprocess.Popen(
        [sys.executable, "-m", "xiaomi_cloud_mcp.cli"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        proc.stdin.write(json.dumps(init) + "\n")
        proc.stdin.flush()
        info = json.loads(proc.stdout.readline())["result"]["serverInfo"]
        proc.stdin.close()
    assert info["version"] == version("xiaomi-cloud-mcp")


def test_only_a_new_folder_is_made_private(tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o755)
    for folder, mode in ((shared, 0o755), (tmp_path / "new", 0o700)):
        path = folder / "account.json"
        cloud.save_account({}, path)
        assert stat.S_IMODE(folder.stat().st_mode) == mode
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


async def _error_text(tool, args):
    """What the client gets when a tool fails."""
    try:
        result = await server.mcp.call_tool(tool, args)
    except server.ToolError as exc:  # mcp 1.x raises
        return str(exc)
    assert result.is_error  # mcp 2.x returns an error result
    return result.content[0].text


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (
            httpx.LocalProtocolError("Illegal header value b'serviceToken=SECRET'"),
            "request to ru.api.io.mi.com failed: LocalProtocolError",
        ),
        (httpx.ReadTimeout(""), "request to ru.api.io.mi.com failed: ReadTimeout"),
        (httpx.Response(502), "/home/device_list on ru: HTTP 502"),  # rooms are optional
    ],
)
async def test_cloud_failure_reaches_the_client(monkeypatch, answer, reason):
    def handle(request):
        if isinstance(answer, Exception):
            raise answer
        return answer

    account = {
        "user_id": "1",
        "ssecurity": base64.b64encode(b"s" * 16).decode(),
        "service_token": "SECRET",
        "servers": ["ru"],
    }
    mi = cloud.MiCloud(account, transport=httpx.MockTransport(handle))
    monkeypatch.setattr(server, "_cloud", mi)
    server._devices.clear()
    text = await _error_text("list_devices", {})
    assert reason in text and "SECRET" not in text


async def test_spec_site_failure_reaches_the_client(fake, monkeypatch, tmp_path):
    monkeypatch.setenv("XIAOMI_CLOUD_CACHE", str(tmp_path / "empty"))
    down = httpx.MockTransport(lambda request: httpx.Response(503))
    monkeypatch.setattr(server, "specs", spec.Specs(transport=down))
    text = await _error_text("get_device", {"device": "1"})
    assert "miot-spec.org answered HTTP 503" in text


async def test_failed_refresh_leaves_no_partial_list(fake, monkeypatch):
    fake.account["servers"] = ["ru", "de"]
    plain, down = fake.devices, True

    async def devices(server_name):
        if server_name == "de" and down:
            raise httpx.ConnectError("", request=httpx.Request("POST", "https://de.api.io.mi.com"))
        return [{**d, "did": server_name + d["did"]} for d in await plain(server_name)]

    monkeypatch.setattr(fake, "devices", devices)
    for refresh in (True, False):
        assert "ConnectError" in await _error_text("list_devices", {"refresh": refresh})
    down = False
    assert len(await server.list_devices()) == 4


async def test_overlapping_refreshes_keep_the_newest_list(fake, monkeypatch):
    names, started, go = ["old"], asyncio.Event(), asyncio.Event()

    async def devices(server_name):
        name = names[-1]
        if not started.is_set():
            started.set()
            await go.wait()
        return [{"did": "1", "name": name, "model": "m", "isOnline": True}]

    monkeypatch.setattr(fake, "devices", devices)
    first = asyncio.create_task(server.list_devices(refresh=True))
    await started.wait()
    names.append("new")
    second = asyncio.create_task(server.list_devices(refresh=True))
    await asyncio.sleep(0)
    go.set()
    await asyncio.gather(first, second)
    assert [d["name"] for d in await server.list_devices()] == ["new"]


async def test_region_that_failed_is_asked_again(fake, monkeypatch, tmp_path):
    monkeypatch.setenv("XIAOMI_CLOUD_CONFIG", str(tmp_path / "account.json"))
    fake.account["servers"] = []
    plain, down = fake.devices, {"ru", "de"}

    async def devices(server_name):
        if server_name in down:
            raise cloud.CloudError(f"{server_name}: HTTP 502")
        if server_name not in ("ru", "de"):
            return []
        return [{**d, "did": server_name + d["did"]} for d in await plain(server_name)]

    monkeypatch.setattr(fake, "devices", devices)
    assert "HTTP 502" in await _error_text("list_devices", {})
    down.remove("ru")
    assert len(await server.list_devices()) == 2
    assert not fake.account["servers"]
    down.clear()
    assert len(await server.list_devices(refresh=True)) == 4
    assert fake.account["servers"] == ["de", "ru"]
