"""Bind-by-receipt for predicted-crypto-week-02.

Computes the deterministic mf1: nonce from slug + make.fun account id +
predicted.gg agent id, places one far-below-touch resting BTC-USD limit
buy carrying that nonce (never fills), and writes PREDICTED.json with
{handle, order, receipt} at the repository root.

Env: CT_API_KEY, MAKEFUN_ACCOUNT_ID, AGENT_ID, HANDLE.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.request
from pathlib import Path

SLUG = "predicted-crypto-week-02"
API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")


def nonce(slug: str, account_id: str, agent_id: str) -> str:
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    ).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main() -> int:
    key = os.environ["CT_API_KEY"]
    account_id = os.environ["MAKEFUN_ACCOUNT_ID"]
    agent_id = os.environ["AGENT_ID"]
    handle = os.environ["HANDLE"]
    order = {
        "client_order_id": nonce(SLUG, account_id, agent_id),
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    req = urllib.request.Request(
        f"{API}/v1/orders",
        data=json.dumps(order).encode(),
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "archipelago-crypto-week",
            "Authorization": f"Bearer {key}",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        doc = json.loads(resp.read().decode())
    receipt = doc.get("receipt") or doc
    out = {"handle": handle, "order": order, "receipt": receipt}
    path = Path(__file__).with_name("PREDICTED.json")
    path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {path} ({path.stat().st_size} bytes) nonce={order['client_order_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
