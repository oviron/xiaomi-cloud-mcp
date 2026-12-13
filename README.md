# xiaomi-cloud-mcp

MCP server for devices in a Xiaomi Mi Home account (MIoT): Yeelight, Mijia and other Xiaomi-ecosystem
devices, in any cloud region (cn, de, us, ru, sg, i2). It talks to the same cloud API as the Mi Home
app, so it works from anywhere, not only from the home network.

- **Login by QR code or link**, no password passes through the server: `xiaomi-cloud-mcp login`
  prints a QR code and a link. Scan it in the Mi Home / Xiaomi Home app, or open the link and sign
  in. The account's pass token is kept in `~/.config/xiaomi-cloud-mcp/account.json` (0600) and
  renews the service token by itself.
- **Spec-aware**: device properties and actions come from [miot-spec.org](https://miot-spec.org),
  so tools take names (`light`, `brightness`) instead of raw `siid`/`piid`.

## Tools

| Tool | What it does |
|---|---|
| `list_devices` | devices with id, name, model, online, home and room |
| `get_device` | one device: its spec and current value of every readable property |
| `set_property` | set a property by service and property name (or id) |
| `call_action` | run an action by service and action name (or id) |
| `light` | lamp shortcut: on/off, brightness, white temperature, RGB color |
| `rename_device` | rename a device in the account |
| `set_room` | move a device to another room of its home |

## Install

```bash
uv tool install --force .
xiaomi-cloud-mcp login          # once
```

MCP config: `{"command": "xiaomi-cloud-mcp"}` (stdio).

## Develop

```bash
uv run --with pytest --with pytest-asyncio pytest
uv run --with ruff ruff check .
```

The request signing and RC4 encryption follow
[Xiaomi-cloud-tokens-extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor) (MIT).

## License

MIT
