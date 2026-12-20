"""Read-only application integration. Store OAuth tokens only in an OS keyring."""

import argparse
import gzip
import json
import os
import secrets
import time
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from app.core.config import settings
from app.core.indian import IST, now_ist

SERVICE = "ArthaLens.Upstox"
MASTER = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
DEFAULT_MASTER = Path("data/upstox/nse.json")


def expiry(now):
    local = now.astimezone(IST)
    boundary = local.replace(hour=3, minute=30, second=0, microsecond=0)
    return boundary if local < boundary else boundary + timedelta(days=1)


def credential():
    if settings.broker_access_token:
        return settings.broker_access_token, None
    if os.getenv("BMA_UPSTOX_KEYRING") != "1" or not settings.broker_api_key:
        return "", None
    import keyring

    entry = keyring.get_password(SERVICE, settings.broker_api_key)
    if not entry:
        return "", None
    item = json.loads(entry)
    until = datetime.fromisoformat(item["until"])
    return (item["token"] if now_ist() < until else ""), until


def callback_code(path, redirect, state):
    parsed = urlsplit(path)
    args = parse_qs(parsed.query)
    states = args.get("state", [])
    codes = args.get("code", [])
    if (
        parsed.path != redirect.path
        or len(states) != 1
        or not secrets.compare_digest(states[0].encode(), state.encode())
        or len(codes) != 1
        or "error" in args
    ):
        return None
    return codes[0]


def login():
    import keyring

    uri = os.getenv("BMA_UPSTOX_REDIRECT_URI", "http://127.0.0.1:18744/callback")
    redirect = urlsplit(uri)
    if (
        redirect.hostname != "127.0.0.1"
        or not redirect.port
        or redirect.scheme != "http"
        or redirect.username
        or redirect.query
        or redirect.fragment
        or not redirect.path
    ):
        raise ValueError("Register an explicit loopback callback URL")
    if not settings.broker_api_key or not settings.broker_api_secret:
        raise ValueError("Missing broker client credentials")
    state = secrets.token_urlsafe(32)
    codes = []

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            code = callback_code(self.path, redirect, state)
            valid = bool(code and self.headers.get("Host") == redirect.netloc)
            self.send_response(200 if valid else 400)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if valid:
                codes.append(code)
                self.wfile.write(b"Callback received. Close this window and check the terminal.")
            else:
                self.wfile.write(b"Invalid callback")

    params = {"response_type": "code", "client_id": settings.broker_api_key, "redirect_uri": uri, "state": state}
    with HTTPServer(("127.0.0.1", redirect.port), Callback) as server:
        server.timeout = 1
        deadline = time.monotonic() + 180
        if not webbrowser.open("https://api.upstox.com/v2/login/authorization/dialog?" + urlencode(params)):
            raise RuntimeError("Unable to launch local browser")
        while not codes and time.monotonic() < deadline:
            server.handle_request()
    if not codes:
        raise TimeoutError("OAuth callback timed out")
    issued = now_ist()
    response = httpx.post(
        "https://api.upstox.com/v2/login/authorization/token",
        timeout=20,
        data={
            "code": codes[0],
            "client_id": settings.broker_api_key,
            "client_secret": settings.broker_api_secret,
            "redirect_uri": uri,
            "grant_type": "authorization_code",
        },
    )
    if response.status_code != 200:
        raise RuntimeError("Broker rejected authorisation. Start a new login.")
    token = response.json().get("access_token")
    if not token:
        raise RuntimeError("Missing access token")
    until = expiry(issued)
    keyring.set_password(SERVICE, settings.broker_api_key, json.dumps({"token": token, "until": until.isoformat()}))
    print("Stored in OS keyring until", until.isoformat())


def sync_master(path=DEFAULT_MASTER):
    response = httpx.get(MASTER, timeout=40)
    response.raise_for_status()
    payload = response.content
    rows = json.loads(gzip.decompress(payload) if payload.startswith(b"\x1f\x8b") else payload)
    mapping = {}
    for row in rows:
        segment = row["segment"]
        if segment != "NSE_INDEX" and not (segment == "NSE_EQ" and row["instrument_type"] == "EQ"):
            continue
        symbol = row["trading_symbol"].strip().upper()
        key = row["instrument_key"]
        if not symbol or not key.startswith(segment + "|") or mapping.setdefault(symbol, key) != key:
            raise ValueError("Unexpected or ambiguous instrument master")
    if "RELIANCE" not in mapping or len(mapping) < 500:
        raise ValueError("Incomplete instrument master")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix("." + secrets.token_hex(8) + ".pending")
    temp.write_text(json.dumps(mapping, sort_keys=True), encoding="utf-8")
    temp.replace(path)
    return len(mapping)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("login", "forget", "status", "sync"))
    args = parser.parse_args()
    if args.action == "sync":
        print(sync_master(), "mapped NSE instruments")
    elif args.action == "login":
        login()
    elif args.action == "forget":
        import keyring

        keyring.delete_password(SERVICE, settings.broker_api_key)
    else:
        token, until = credential()
        print("Credential available" if token else "Login required", until or "Expiry unknown")


if __name__ == "__main__":
    main()
