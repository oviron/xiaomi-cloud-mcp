"""Command line: run the MCP server (default) or log in by QR code."""

from __future__ import annotations

import argparse
import sys

from .cloud import CloudError, config_path, load_account, start_qr_login, wait_qr_login


def _login(args: argparse.Namespace) -> int:
    import httpx
    import segno

    login = start_qr_login()
    if args.png:
        png = httpx.get(login.qr_image_url, timeout=20).content
        with open(args.png, "wb") as f:
            f.write(png)
        print(f"QR code saved to {args.png}", file=sys.stderr)
    else:
        segno.make_qr(login.login_url).terminal(compact=True)
    print(
        "Scan it with the Mi Home or Xiaomi Home app (scan icon), or open this link and sign in:\n"
        f"  {login.login_url}",
        file=sys.stderr,
    )
    account = wait_qr_login(login)
    print(f"Logged in as user {account['user_id']}; saved to {config_path()}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="xiaomi-cloud-mcp", description=__doc__)
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("login", help="log in to a Xiaomi account by QR code or link")
    p.add_argument("--png", help="save the QR code as PNG instead of printing it")
    sub.add_parser("status", help="show the stored account")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "login":
            return _login(args)
        if args.cmd == "status":
            acc = load_account()
            if not acc:
                print("not logged in", file=sys.stderr)
                return 1
            print(f"user {acc['user_id']}, servers {acc.get('servers') or 'not discovered yet'}")
            return 0
    except CloudError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    from .server import mcp

    mcp.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
