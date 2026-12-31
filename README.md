<div align="center">

<a href="https://github.com/oviron/xiaomi-cloud-mcp"><img src="https://raw.githubusercontent.com/oviron/oviron/main/brand/banner-xiaomi-cloud-mcp.jpg" alt="Xiaomi Cloud MCP: your Mi Home devices as tools for AI agents" width="100%"></a>

**English** · [Русский](README.ru.md)

<p>
<a href="https://github.com/oviron/xiaomi-cloud-mcp/releases/latest"><img src="https://img.shields.io/github/v/release/oviron/xiaomi-cloud-mcp?style=flat-square&labelColor=162B3D&color=FF8A3D" alt="Latest release"></a>
<a href="https://github.com/oviron/xiaomi-cloud-mcp/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/oviron/xiaomi-cloud-mcp/ci.yml?branch=main&label=CI&style=flat-square&labelColor=162B3D" alt="CI"></a>
<img src="https://img.shields.io/badge/python-3.11--3.14-2B6CB0?style=flat-square&labelColor=162B3D" alt="Python 3.11-3.14">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2B6CB0?style=flat-square&labelColor=162B3D" alt="MIT license"></a>
</p>

</div>

# xiaomi-cloud-mcp

An MCP server that lets an AI agent see and control the devices of your Xiaomi Mi Home account: Yeelight, Mijia and
others in the Xiaomi ecosystem, in any cloud region (cn, de, us, ru, sg, i2). It uses the same cloud API as the Mi Home
app, so it works from anywhere, not only from the home network.

Property and action names come from the public [miot-spec.org](https://miot-spec.org) catalog, so the agent works with
`light` and `brightness` instead of raw `siid` and `piid` numbers. You sign in with a QR code or a link; the server
never sees your password.

**Status:** beta. Python 3.11-3.14, MCP SDK 1.x and 2.x; tested in CI on Linux and macOS, not tested on Windows.
Unofficial: not affiliated with Xiaomi, and the app API it uses is undocumented and can change.

## Example

> Make the desk lamp warm and dim.

The agent calls (example, the names are made up):

```text
light(device="desk lamp", brightness=30, color_temp_k=2700)
  -> {"device": "Desk lamp", "set": {"on": true, "brightness": 30, "color-temperature": 2700}}
```

## What it reads and what it changes

- **Reads:** the devices of the account with their id, name, model, home, room and online state, the spec of a device
  and the values of its readable properties, except the `device-information` service.
- **Changes:** any writable property and any action in a device's spec. That includes appliances, not only lamps.
- **Changes in the account:** `rename_device` and `set_room` edit the home itself, so the new name or room shows up in
  the Mi Home app.

What the tools return goes to the AI model your client uses. Tools that change something are marked as such for the
client, so it can ask you before each call.

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git. uv downloads a suitable Python if there
is none.

```bash
uv tool install git+https://github.com/oviron/xiaomi-cloud-mcp
```

If the shell does not find the command afterwards, run `uv tool update-shell` and open a new terminal.

To stay on one release, add its tag: `@v0.1.2` at the end of the address.
[Releases](https://github.com/oviron/xiaomi-cloud-mcp/releases) also have the wheel, `SHA256SUMS` and a build
attestation, which you can check with the GitHub CLI:

```bash
gh release download v0.1.2 --repo oviron/xiaomi-cloud-mcp --pattern '*.whl'
gh attestation verify xiaomi_cloud_mcp-0.1.2-py3-none-any.whl --repo oviron/xiaomi-cloud-mcp
```

## Sign in

```bash
xiaomi-cloud-mcp login
xiaomi-cloud-mcp status
```

`login` prints a QR code and a link. Scan the code with the scan icon in the Mi Home or Xiaomi Home app, or open the
link and sign in. Xiaomi sets how long the code is valid, about five minutes. `--png qr.png` saves the code as an image
instead. `status` shows the stored user id and regions.

The login is stored in `~/.config/xiaomi-cloud-mcp/account.json`, see [Security](#security-and-revoking-access).

## Connect a client

The server talks to the client over stdio; the client starts it by itself.

**Claude Code**

```bash
claude mcp add --scope user xiaomi-cloud -- xiaomi-cloud-mcp
```

**Codex**

```bash
codex mcp add xiaomi-cloud -- xiaomi-cloud-mcp
```

or in `~/.codex/config.toml`:

```toml
[mcp_servers.xiaomi-cloud]
command = "xiaomi-cloud-mcp"
```

**Claude Desktop**

Open **Settings > Developer > Edit Config**, add the server to `claude_desktop_config.json`, then quit and reopen the
app. Desktop apps often do not see the `PATH` of your terminal, so put the full path here; `which xiaomi-cloud-mcp`
prints it.

```json
{
  "mcpServers": {
    "xiaomi-cloud": {
      "command": "/full/path/to/xiaomi-cloud-mcp"
    }
  }
}
```

**Cursor**

In `~/.cursor/mcp.json`, or `.cursor/mcp.json` for one project:

```json
{
  "mcpServers": {
    "xiaomi-cloud": {
      "type": "stdio",
      "command": "/full/path/to/xiaomi-cloud-mcp"
    }
  }
}
```

## Tools

| Tool            | Access     | What it does                                                                                               |
| --------------- | ---------- | ---------------------------------------------------------------------------------------------------------- |
| `list_devices`  | read       | Devices with id, name, model, online state, home and room                                                  |
| `get_device`    | read       | One device: its spec without `device-information` and the values of readable properties the cloud returned |
| `set_property`  | **change** | Set a property by service and property name (or id)                                                        |
| `call_action`   | **change** | Run an action by service and action name (or id)                                                           |
| `light`         | **change** | Lamp shortcut: on/off, brightness, white temperature, RGB color                                            |
| `rename_device` | **change** | Rename a device in the account                                                                             |
| `set_room`      | **change** | Move a device to another existing room of its home                                                         |

`device` is an id, a name, or a part of a name that fits only one device.

## Configuration

Nothing is required. Environment variables:

| Variable              | Default                                   | Purpose                                          |
| --------------------- | ----------------------------------------- | ------------------------------------------------ |
| `XIAOMI_CLOUD_CONFIG` | `~/.config/xiaomi-cloud-mcp/account.json` | Where the login is stored                        |
| `XIAOMI_CLOUD_CACHE`  | `~/.cache/xiaomi-cloud-mcp`               | Device specs from miot-spec.org, kept for 7 days |

For a second account, log in with `XIAOMI_CLOUD_CONFIG` set to another file and add the server to the client once more
under another name with the same variable:

```bash
XIAOMI_CLOUD_CONFIG=~/.config/xiaomi-cloud-mcp/second.json xiaomi-cloud-mcp login
claude mcp add --scope user xiaomi-cloud-2 -e XIAOMI_CLOUD_CONFIG="$HOME/.config/xiaomi-cloud-mcp/second.json" -- xiaomi-cloud-mcp
```

## How it works

1. `login` stores the account's pass token. The server renews the short-lived service token from it by itself.
2. On first use it asks all six regions for devices and remembers the ones that have any.
3. Requests are signed and RC4-encrypted the way the Mi Home app does it.
4. For each model it downloads the spec from miot-spec.org and uses it to turn names into ids and to check that a
   property can be written.

It connects to `account.xiaomi.com`, `sts.api.io.mi.com`, `api.io.mi.com` with its regional hosts, and `miot-spec.org`,
which learns the type of your devices but gets no account data.

## Limits

- A model without a released spec on miot-spec.org is listed, but cannot be read or controlled.
- The device list is kept while the server runs. After adding a device in the app, call `list_devices` with
  `refresh=true`.
- Regions are remembered at first use. If you later add devices in another region, log in again and restart the MCP
  server or the client.
- `set_room` works with rooms that already exist; it does not create new ones.

## Security and revoking access

The pass token gives access to your Xiaomi account and is long-lived. It is kept in plain text in
`~/.config/xiaomi-cloud-mcp/account.json`, readable only by your user (mode `0600`). Do not share or commit this file.
If the folder does not exist, the server creates it with mode `0700`; it does not change the permissions of an existing
folder.

To cut off access, change the password at [id.mi.com](https://id.mi.com). Xiaomi's help says this signs you out on all
devices where the old password is still used. It has not been tested with this server's token.

To report a vulnerability, see the [security policy](https://github.com/oviron/.github/blob/main/SECURITY.md).

## Update and uninstall

```bash
uv tool upgrade xiaomi-cloud-mcp
```

Restart the client afterwards. What changed is in the [changelog](CHANGELOG.md).

To remove everything, including the stored login:

```bash
claude mcp remove --scope user xiaomi-cloud   # or: codex mcp remove xiaomi-cloud
uv tool uninstall xiaomi-cloud-mcp
rm -r ~/.config/xiaomi-cloud-mcp
rm -r ~/.cache/xiaomi-cloud-mcp
```

Uninstalling does not end the login on the server side; see [above](#security-and-revoking-access) for that.

## Troubleshooting

| Message                           | What to do                                                                                                                                                                            |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `not logged in`                   | Run `xiaomi-cloud-mcp login`.                                                                                                                                                         |
| `the Xiaomi login has expired`    | The pass token no longer works. Run `xiaomi-cloud-mcp login`, then restart the MCP server or the client.                                                                              |
| `no devices on any Xiaomi server` | No region returned devices. Either the account has none (check that it is the one the Mi Home app uses), or the requests failed: try again, then log in again and restart the server. |
| `no MIoT spec for model ...`      | miot-spec.org has no released spec for this model, see [Limits](#limits).                                                                                                             |
| `device ... matches N devices`    | The message lists the matching names. Use a longer part of the name or the id.                                                                                                        |
| `QR login timed out`              | The code has expired. Run `login` again.                                                                                                                                              |
| `request to ... failed: ...`      | No connection to that server of Xiaomi or to miot-spec.org, or no answer in time. Check the network. A change may still have gone through: look at the device before repeating it.    |

If the client cannot start the server at all, use the full path to the command, as in the Claude Desktop example.

## Development

```bash
git clone https://github.com/oviron/xiaomi-cloud-mcp
cd xiaomi-cloud-mcp
uv run pytest                            # offline, no account needed
uv run --with 'mcp<2' python -m pytest   # the same with MCP SDK 1.x
uv run ruff check . && uv run ruff format --check .
uv build
```

A `v*` tag builds the package and publishes the GitHub release.
[Contributing guide](https://github.com/oviron/.github/blob/main/CONTRIBUTING.md).

## Related projects

- [yandex-station-mcp](https://github.com/oviron/yandex-station-mcp): speech, Alice commands and volume on Yandex
  Stations.
- [tuya-sharing-mcp](https://github.com/oviron/tuya-sharing-mcp): Tuya devices from Smart Life and Tuya Smart.
- [yandex-iot-mcp](https://github.com/oviron/yandex-iot-mcp): Yandex Smart Home devices, groups and scenarios through
  the official API.
- [dreame-cli](https://github.com/oviron/dreame-cli): CLI and MCP server for Dreame robot vacuums.

## License and credits

[MIT](LICENSE). Request signing and RC4 encryption follow
[Xiaomi-cloud-tokens-extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor) (MIT). Device specs
come from [miot-spec.org](https://miot-spec.org).
