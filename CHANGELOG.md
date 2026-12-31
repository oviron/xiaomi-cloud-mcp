# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-31

First release.

### Added

- `list_devices` and `get_device`: devices of any Mi Home region (cn, de, us, ru, sg, i2) with home, room, spec and
  current property values.
- `set_property` and `call_action`: control by the names from miot-spec.org instead of `siid`, `piid` and `aiid`.
- `light`: power, brightness, white temperature and color of a lamp in one call.
- `rename_device` and `set_room`: edit the home in the account.
- `login` by QR code or link, with `--png`; `status` shows the stored account. The service token is renewed
  automatically.
- Support for MCP SDK 1.x and 2.x on Python 3.11 to 3.14.

[Unreleased]: https://github.com/oviron/xiaomi-cloud-mcp/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/oviron/xiaomi-cloud-mcp/releases/tag/v0.1.0
