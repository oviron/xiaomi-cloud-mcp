"""Xiaomi account (QR login, token renewal) and the signed Mi Home app API.

The protocol is the one the Mi Home app uses (`{server}.api.io.mi.com/app`, RC4-encrypted
requests), as documented by PiotrMachowski/Xiaomi-cloud-tokens-extractor (MIT).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import string
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

SERVERS = ("cn", "de", "us", "ru", "sg", "i2")
ACCOUNT_URL = "https://account.xiaomi.com"
TIMEOUT = 20.0


class CloudError(RuntimeError):
    """A login or API problem the user should see."""


class AuthExpired(CloudError):
    """The service token is no longer accepted."""


# --- storage --------------------------------------------------------------------------------


def config_path() -> Path:
    env = os.environ.get("XIAOMI_CLOUD_CONFIG")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".config" / "xiaomi-cloud-mcp" / "account.json"


_lock = threading.Lock()


def load_account(path: Path | None = None) -> dict[str, Any] | None:
    path = path or config_path()
    if not path.exists():
        return None
    return json.loads(path.read_text())


def save_account(data: dict[str, Any], path: Path | None = None) -> None:
    """Write atomically; the file and its folder stay private (they hold the pass token)."""
    path = path or config_path()
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)


# --- crypto ---------------------------------------------------------------------------------


def rc4(key: bytes, data: bytes) -> bytes:
    """RC4 with the first 1024 keystream bytes dropped, as the Mi Home API uses it."""
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) % 256
        s[i], s[j] = s[j], s[i]
    i = j = 0
    out = bytearray()
    for n in range(1024 + len(data)):
        i = (i + 1) % 256
        j = (j + s[i]) % 256
        s[i], s[j] = s[j], s[i]
        if n >= 1024:
            out.append(data[n - 1024] ^ s[(s[i] + s[j]) % 256])
    return bytes(out)


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def gen_nonce(millis: int) -> str:
    return _b64(os.urandom(8) + (millis // 60000).to_bytes(4, "big"))


def signed_nonce(ssecurity: str, nonce: str) -> str:
    return _b64(hashlib.sha256(base64.b64decode(ssecurity) + base64.b64decode(nonce)).digest())


def enc_signature(path: str, method: str, snonce: str, params: dict[str, str]) -> str:
    parts = [method.upper(), path]
    parts += [f"{k}={v}" for k, v in params.items()]
    parts.append(snonce)
    return _b64(hashlib.sha1("&".join(parts).encode()).digest())


def encrypt_params(path: str, ssecurity: str, nonce: str, params: dict[str, str]) -> dict:
    """`path` is the API path without the `/app` prefix, e.g. `/home/device_list`."""
    snonce = signed_nonce(ssecurity, nonce)
    params = dict(params)
    params["rc4_hash__"] = enc_signature(path, "POST", snonce, params)
    key = base64.b64decode(snonce)
    enc = {k: _b64(rc4(key, v.encode())) for k, v in params.items()}
    enc["signature"] = enc_signature(path, "POST", snonce, enc)
    enc["ssecurity"] = ssecurity
    enc["_nonce"] = nonce
    return enc


def decrypt_body(ssecurity: str, nonce: str, body: str) -> Any:
    key = base64.b64decode(signed_nonce(ssecurity, nonce))
    return json.loads(rc4(key, base64.b64decode(body)))


def _account_json(text: str) -> dict[str, Any]:
    return json.loads(text.replace("&&&START&&&", "", 1))


def _agent() -> str:
    letters = "".join(random.choices(string.ascii_lowercase, k=18))
    ident = "".join(random.choices("ABCDE", k=13))
    return f"{letters}-{ident} APP/com.xiaomi.mihome APPV/10.5.201"


# --- QR login -------------------------------------------------------------------------------


@dataclass
class QrLogin:
    qr_image_url: str
    login_url: str
    poll_url: str
    timeout: float
    client: httpx.Client


def start_qr_login() -> QrLogin:
    client = httpx.Client(timeout=TIMEOUT, follow_redirects=False)
    params = {
        "_qrsize": "480",
        "qs": "%3Fsid%3Dxiaomiio%26_json%3Dtrue",
        "callback": "https://sts.api.io.mi.com/sts",
        "_hasLogo": "false",
        "sid": "xiaomiio",
        "serviceParam": "",
        "_locale": "en_GB",
        "_dc": str(int(time.time() * 1000)),
    }
    r = client.get(f"{ACCOUNT_URL}/longPolling/loginUrl", params=params)
    data = _account_json(r.text) if r.status_code == 200 else {}
    if "qr" not in data:
        raise CloudError(f"QR login unavailable: HTTP {r.status_code}")
    return QrLogin(data["qr"], data["loginUrl"], data["lp"], float(data["timeout"]), client)


def wait_qr_login(login: QrLogin) -> dict[str, Any]:
    """Block until the code is scanned and confirmed; return and store the account."""
    deadline = time.time() + login.timeout
    while True:
        try:
            r = login.client.get(login.poll_url, timeout=15)
        except httpx.TimeoutException:
            if time.time() > deadline:
                raise CloudError("QR login timed out") from None
            continue
        if r.status_code == 200:
            break
        if time.time() > deadline:
            raise CloudError(f"QR login failed: HTTP {r.status_code}")
        time.sleep(2)
    data = _account_json(r.text)
    account = {
        "user_id": str(data["userId"]),
        "pass_token": data["passToken"],
        "ssecurity": data["ssecurity"],
        "service_token": _service_token(login.client, data["location"]),
        "servers": [],
    }
    login.client.close()
    save_account(account)
    return account


def _service_token(client: httpx.Client, location: str) -> str:
    r = client.get(location)
    token = r.cookies.get("serviceToken")
    if not token:
        raise CloudError(f"no service token from STS: HTTP {r.status_code}")
    return token


def renew(account: dict[str, Any]) -> dict[str, Any]:
    """Get a fresh service token from the long-lived pass token, without the user."""
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
        r = client.get(
            f"{ACCOUNT_URL}/pass/serviceLogin",
            params={"sid": "xiaomiio", "_json": "true"},
            cookies={"userId": account["user_id"], "passToken": account["pass_token"]},
        )
        data = _account_json(r.text)
        if data.get("code") != 0 or not data.get("location") or not data.get("ssecurity"):
            raise CloudError(
                "the Xiaomi login has expired; log in again: `xiaomi-cloud-mcp login`"
            )
        account = {
            **account,
            "ssecurity": data["ssecurity"],
            "service_token": _service_token(client, data["location"]),
        }
        if data.get("passToken"):
            account["pass_token"] = data["passToken"]
    save_account(account)
    return account


# --- API ------------------------------------------------------------------------------------


def api_base(server: str) -> str:
    return "https://" + ("" if server == "cn" else f"{server}.") + "api.io.mi.com/app"


class MiCloud:
    def __init__(self, account: dict[str, Any], transport: httpx.AsyncBaseTransport | None = None):
        self.account = account
        self._agent = _agent()
        self._transport = transport
        self._renew_lock = threading.Lock()

    async def _post(self, server: str, path: str, data: Any) -> Any:
        acc = self.account
        nonce = gen_nonce(int(time.time() * 1000))
        fields = encrypt_params(path, acc["ssecurity"], nonce, {"data": json.dumps(data)})
        headers = {
            "Accept-Encoding": "identity",
            "User-Agent": self._agent,
            "Content-Type": "application/x-www-form-urlencoded",
            "x-xiaomi-protocal-flag-cli": "PROTOCAL-HTTP2",
            "MIOT-ENCRYPT-ALGORITHM": "ENCRYPT-RC4",
        }
        cookies = {
            "userId": acc["user_id"],
            "serviceToken": acc["service_token"],
            "yetAnotherServiceToken": acc["service_token"],
            "locale": "en_US",
            "channel": "MI_APP_STORE",
        }
        async with httpx.AsyncClient(timeout=TIMEOUT, transport=self._transport) as client:
            r = await client.post(
                api_base(server) + path, params=fields, headers=headers, cookies=cookies
            )
        if r.status_code in (401, 403):
            raise AuthExpired(f"HTTP {r.status_code}")
        if r.status_code != 200:
            raise CloudError(f"{path} on {server}: HTTP {r.status_code}")
        try:
            body = decrypt_body(acc["ssecurity"], fields["_nonce"], r.text)
        except (ValueError, UnicodeDecodeError) as e:
            raise AuthExpired(f"undecryptable answer: {e}") from e
        code = body.get("code")
        if code in (2, 3):  # auth errors of the app API
            raise AuthExpired(body.get("message", "auth error"))
        if code != 0:
            raise CloudError(f"{path} on {server}: code {code} {body.get('message', '')}".strip())
        return body.get("result")

    async def call(self, server: str, path: str, data: Any) -> Any:
        try:
            return await self._post(server, path, data)
        except AuthExpired:
            with self._renew_lock:
                self.account = renew(self.account)
            return await self._post(server, path, data)

    # high-level calls

    async def homes(self, server: str) -> list[dict[str, Any]]:
        res = await self.call(
            server,
            "/v2/homeroom/gethome",
            {"fg": True, "fetch_share": True, "fetch_share_dev": True, "limit": 300, "app_ver": 7},
        )
        return (res or {}).get("homelist") or []

    async def devices(self, server: str) -> list[dict[str, Any]]:
        res = await self.call(
            server, "/home/device_list", {"getVirtualModel": False, "getHuamiDevices": 0}
        )
        return (res or {}).get("list") or []

    async def get_props(self, server: str, params: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return await self.call(server, "/miotspec/prop/get", {"params": params}) or []

    async def set_props(self, server: str, params: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return await self.call(server, "/miotspec/prop/set", {"params": params}) or []

    async def action(self, server: str, did: str, siid: int, aiid: int, args: list) -> Any:
        return await self.call(
            server,
            "/miotspec/action",
            {"params": {"did": did, "siid": siid, "aiid": aiid, "in": args}},
        )

    async def rename(self, server: str, did: str, name: str) -> Any:
        return await self.call(
            server,
            "/device/rename",
            {"did": did, "newName": name, "is_group": False, "app_version": 1},
        )

    async def move_to_room(self, server: str, room: dict[str, Any], did: str) -> Any:
        """Add a device to a room (it leaves its old room); keeps the room's look."""
        return await self.call(
            server,
            "/homeroom/ctrroom",
            {
                "type": "set",
                "id": room["id"],
                "name": room["name"],
                "icon": room.get("icon", ""),
                "background": room.get("background", ""),
                "add": [did],
            },
        )
