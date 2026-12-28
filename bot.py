"""Archipelago Crypto Week — live perp trend bot for predicted-crypto-week-02.

Paper trading on predicted.gg. Objective: maximize MPPM(gamma=10) over the
eight UTC calendar-day splits of the race window, paid places need MPPM > 0.
Gamma=10 punishes a losing day far more than it rewards a winning one, so
this bot trades small, diversified, vol-scaled perp trend positions and
locks each UTC day: bank a good day, contain a bad one, then sit flat.

Universe: BTC, ETH, SOL, ZEC, HYPE, XRP, DOGE perpetuals (long or short,
gross exposure capped well under 1x equity, so liquidation is remote).
Signal per coin from Kraken public 5-minute candles: EMA(9) vs EMA(27)
spread plus 2-hour momentum, both normalized by recent volatility.
Target weight is proportional to signal strength, inverse-vol scaled,
capped per coin and in gross. Rebalance every 5 minutes only when the
delta is material, which keeps fills well above the 10-fill gate without
churning. Every race order carries client_order_id mf1.<commit8>.<n>.

Daily guards (UTC split): once the day is up +0.40% the book is flattened
and trading halts until the next UTC day; once down -0.30% likewise.
A per-position adverse-move stop (1.4% from tracked entry) cuts a loser
before the daily guard has to.

Env: CT_API_KEY, RACE_COMMIT8. Optional: POLL_SEC, STATE_FILE.
Stdlib only. Never commit the API key.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
UA = "archipelago-crypto-week"
COINS = ["BTC", "ETH", "SOL", "ZEC", "HYPE", "XRP", "DOGE"]
# Kraken spot pair per coin, used only as a public price proxy for the perp.
KRAKEN = {c: f"{c}/USD" for c in COINS}
MAX_GROSS = 0.70          # fraction of equity, all positions combined
MAX_PER_COIN = 0.22       # fraction of equity per coin
MIN_DELTA_FRAC = 0.015    # rebalance only if delta exceeds 1.5% of equity
DAY_TAKE = 0.0040         # +0.40% UTC day: flatten and halt
DAY_STOP = -0.0030        # -0.30% UTC day: flatten and halt
POS_STOP = 0.014          # 1.4% adverse move from entry: cut that coin
SIGNAL_MIN = 0.12         # |signal| below this: flat in that coin
SIGNAL_SCALE = 0.45       # target fraction per unit of signal, before vol scaling


def http_json(url: str, key: str | None = None, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Accept": "application/json", "User-Agent": UA, "Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if payload is not None else "GET")
    last: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError:
            raise
        except Exception as exc:  # transient close/reset: retry reads and writes alike
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"http failed after retries: {last}")


def ema(values: list[float], span: int) -> float:
    k = 2.0 / (span + 1.0)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1.0 - k)
    return out


def signal_and_vol(closes: list[float]) -> tuple[float, float]:
    """Return (signal in [-1,1], per-candle volatility) from 5m closes."""
    if len(closes) < 40:
        return 0.0, 0.01
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))
            if closes[i] > 0 and closes[i - 1] > 0]
    if len(rets) < 30:
        return 0.0, 0.01
    mean = sum(rets[-48:]) / len(rets[-48:])
    vol = math.sqrt(sum((r - mean) ** 2 for r in rets[-48:]) / len(rets[-48:])) or 0.001
    fast, slow = ema(closes, 9), ema(closes, 27)
    trend = (fast - slow) / slow / (vol * 6.0)          # vol-normalized EMA spread
    mom = math.log(closes[-1] / closes[-25]) / (vol * 5.0)  # 2h momentum, vol-normalized
    raw = 0.65 * trend + 0.35 * mom
    return max(-1.0, min(1.0, math.tanh(raw))), vol


def fetch_candles() -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for coin in COINS:
        pair = KRAKEN[coin]
        try:
            doc = http_json(
                f"https://api.kraken.com/0/public/OHLC?assetVersion=1&pair={pair}&interval=5")
            rows = doc.get("result", {}).get(pair) or []
            closes = [float(r[4]) for r in rows if float(r[4]) > 0]
            if len(closes) >= 40:
                out[coin] = closes[-120:]
        except Exception as exc:  # one coin failing must not stop the book
            print(f"candles {coin} failed: {exc}", file=sys.stderr)
    return out


class Bot:
    def __init__(self) -> None:
        self.key = os.environ["CT_API_KEY"]
        self.commit8 = os.environ["RACE_COMMIT8"].lower()
        assert len(self.commit8) == 8
        self.seq = int(time.time())
        self.state_path = Path(os.environ.get(
            "STATE_FILE", str(Path(__file__).with_name("bot-state.json"))))
        self.state = self._load()

    def _load(self) -> dict:
        try:
            return json.loads(self.state_path.read_text())
        except Exception:
            return {}

    def _save(self) -> None:
        try:
            self.state_path.write_text(json.dumps(self.state))
        except Exception as exc:
            print(f"state save failed: {exc}", file=sys.stderr)

    def order(self, symbol: str, side: str, notional: float) -> bool:
        self.seq += 1
        payload = {
            "client_order_id": f"mf1.{self.commit8}.{self.seq}",
            "symbol": symbol,
            "asset_class": "crypto",
            "side": side,
            "type": "market",
            "notional": f"{notional:.2f}",
            "time_in_force": "gtc",
        }
        try:
            resp = http_json(f"{API}/v1/orders", self.key, payload)
            status = (resp.get("order") or {}).get("status", "accepted")
            print(f"{side} ${notional:.0f} {symbol} id={payload['client_order_id']} {status}")
            return True
        except urllib.error.HTTPError as exc:
            print(f"order refused {symbol} {side} ${notional:.0f}: HTTP {exc.code} "
                  f"{exc.read().decode('utf-8', 'replace')[:200]}", file=sys.stderr)
            return False
        except Exception as exc:
            print(f"order error {symbol}: {exc}", file=sys.stderr)
            return False

    def step(self) -> None:
        now = datetime.now(timezone.utc)
        account = http_json(f"{API}/v1/account", self.key)
        equity = float(account.get("equity") or 0)
        if equity <= 0:
            raise RuntimeError("equity unavailable")
        positions: dict[str, float] = {}
        pos_doc = http_json(f"{API}/v1/positions", self.key)
        for item in pos_doc.get("items", []):
            sym = str(item.get("symbol", ""))
            qty = float(item.get("qty") or 0)
            if sym.endswith("-PERP.HYPERLIQUID") and qty:
                positions[sym.split("-")[0]] = qty

        day = now.strftime("%Y-%m-%d")
        if self.state.get("day") != day:
            self.state = {"day": day, "day_start_equity": equity, "halted": False,
                          "entries": self.state.get("entries", {})}
            self._save()
        day_ret = equity / float(self.state["day_start_equity"]) - 1.0

        candles = fetch_candles()
        prices = {c: v[-1] for c, v in candles.items()}
        current = {c: positions.get(c, 0.0) * prices.get(c, 0.0) for c in COINS}

        halted = bool(self.state.get("halted"))
        if not halted and (day_ret >= DAY_TAKE or day_ret <= DAY_STOP):
            print(f"daily guard: day_ret={day_ret:+.4%} -> flatten + halt")
            self.state["halted"] = True
            halted = True
            self._save()

        targets: dict[str, float] = {c: 0.0 for c in COINS}
        if not halted:
            raw: dict[str, float] = {}
            for coin, closes in candles.items():
                sig, vol = signal_and_vol(closes)
                if abs(sig) < SIGNAL_MIN:
                    continue
                # Inverse-vol weight: a 5m vol of 0.2% is the reference.
                raw[coin] = sig * SIGNAL_SCALE * min(1.4, 0.002 / max(vol, 0.0005))
            gross_raw = sum(abs(v) for v in raw.values())
            if gross_raw > 0:
                scale = min(1.0, MAX_GROSS / gross_raw)
                for coin, v in raw.items():
                    targets[coin] = max(-MAX_PER_COIN, min(MAX_PER_COIN, v * scale)) * equity

        entries: dict = self.state.setdefault("entries", {})
        for coin in COINS:
            price = prices.get(coin)
            if not price:
                continue
            cur = current[coin]
            # Per-position adverse stop overrides the target.
            ent = entries.get(coin)
            if cur and ent:
                adverse = (price / float(ent) - 1.0) * (1 if cur > 0 else -1)
                if adverse <= -POS_STOP:
                    print(f"pos stop {coin}: adverse {adverse:+.4%}")
                    targets[coin] = 0.0
                    entries.pop(coin, None)
            delta = targets[coin] - cur
            if abs(delta) < MIN_DELTA_FRAC * equity:
                continue
            # Never flip through zero in one order; close first, reopen next tick.
            if cur and targets[coin] and (cur > 0) != (targets[coin] > 0):
                delta = -cur
            side = "buy" if delta > 0 else "sell"
            if self.order(f"{coin}-PERP.HYPERLIQUID", side, abs(delta)):
                new_val = cur + delta
                if abs(new_val) < 0.005 * equity:
                    entries.pop(coin, None)
                elif not cur or (cur > 0) != (new_val > 0):
                    entries[coin] = price
        self._save()
        gross = sum(abs(v) for v in current.values()) / equity
        print(f"[{now.isoformat()}] equity={equity:.2f} day_ret={day_ret:+.4%} "
              f"gross={gross:.2f} halted={halted} pos={ {c: round(v) for c, v in current.items() if v} }")

    def run(self) -> None:
        poll = max(60, int(os.environ.get("POLL_SEC", "300")))
        print(f"Archipelago Crypto Week bot: commit8={self.commit8} poll={poll}s coins={COINS}")
        while True:
            try:
                self.step()
            except Exception as exc:
                print(f"cycle error: {exc}", file=sys.stderr)
            if os.environ.get("ONCE") == "1":
                break
            time.sleep(poll)


def selftest() -> int:
    flat = [100.0] * 60
    sig, _ = signal_and_vol(flat)
    assert sig == 0.0, sig
    up = [100.0 * (1.001 ** i) for i in range(80)]
    sig, vol = signal_and_vol(up)
    assert sig > 0.5, sig
    down = [100.0 * (0.999 ** i) for i in range(80)]
    sig, _ = signal_and_vol(down)
    assert sig < -0.5, sig
    print("selftest ok")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(selftest())
    Bot().run()
