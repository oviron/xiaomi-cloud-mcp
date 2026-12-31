# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.2] - 2026-12-31

### Fixed

- A failed tool call tells the agent the reason: a network failure of the Xiaomi cloud or of miot-spec.org. With MCP SDK 2.x the agent saw only `Error executing tool`. Failures are named by their type only, because their text can hold a token.
- A device list that failed halfway is read again instead of being taken for the complete one, and overlapping refreshes no longer bring back old data.
- A region that did not answer during the first search for devices is asked again. Before, it was left out until the next login.

## [0.1.1] - 2026-12-31

### Added

- The server reports its version to the client.

### Fixed

- Saving the login no longer changes the permissions of an existing folder, for example one set in `XIAOMI_CLOUD_CONFIG`. A folder the server creates still gets mode `0700`.
- The lower bound of the MCP SDK is 1.21.1. Older versions were allowed but do not start with current Pydantic.
- README: corrected the advice for an expired login and other details.

## [0.1.0] - 2026-12-31

First release.

### Added

- `list_devices` and `get_device`: devices of any Mi Home region (cn, de, us, ru, sg, i2) with home, room, spec and current property values.
- `set_property` and `call_action`: control by the names from miot-spec.org instead of `siid`, `piid` and `aiid`.
- `light`: power, brightness, white temperature and color of a lamp in one call.
- `rename_device` and `set_room`: edit the home in the account.
- `login` by QR code or link, with `--png`; `status` shows the stored account. The service token is renewed automatically.
- Support for MCP SDK 1.x and 2.x on Python 3.11 to 3.14.

[Unreleased]: https://github.com/oviron/xiaomi-cloud-mcp/compare/v0.1.2...HEAD
[0.1.2]: https://github.com/oviron/xiaomi-cloud-mcp/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/oviron/xiaomi-cloud-mcp/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/oviron/xiaomi-cloud-mcp/releases/tag/v0.1.0
