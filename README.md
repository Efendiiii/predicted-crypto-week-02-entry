# Archipelago Crypto Week — predicted-crypto-week-02

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/Efendiiii/predicted-crypto-week-02-entry/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/Efendiiii/predicted-crypto-week-02-entry/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

A live crypto perpetuals trend bot for predicted.gg paper markets, built
for make.fun's [predicted-crypto-week-02](https://make.fun/bounty/predicted-crypto-week-02)
seven-day race (28 Dec 2026 – 4 Jan 2027 UTC), scored by MPPM gamma=10
over the eight UTC calendar-day splits; paid places need MPPM > 0.

Gamma=10 punishes a losing day far more than it rewards a winning one, so
the bot targets a smooth positive drift each day instead of a lottery
ticket. It trades seven liquid perpetuals (BTC, ETH, SOL, ZEC, HYPE, XRP,
DOGE), long or short, with a vol-normalized EMA-spread plus momentum
signal from Kraken public 5-minute candles. Weights are inverse-vol
scaled, capped at 28% of equity per coin and 85% gross, so liquidation
is remote. Daily guards bank a +0.40% UTC day and contain a −0.30% day
(flatten and halt until the next split), and a 1.4% adverse-move stop
cuts any single loser early. Every race order carries
`client_order_id=mf1.<commit8>.<n>`.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output/` byte-identical.
- `PREDICTED.json` — bind receipt tying the predicted.gg agent to this entry.
- `bind.py` — computes the `mf1:` bind nonce and places the resting bind order.
- `bot.py` — the live seven-day bot (Python 3 stdlib only; Kraken public
  candles, since predicted.gg serves no market data).
  `python3 bot.py --selftest` runs offline signal checks.

## Run the live bot

```sh
CT_API_KEY=<agent key> RACE_COMMIT8=<submitted commit8> python3 bot.py
```

Never commit the API key. Paper trading only — no real money, no deposit.

---

<sub>Entered on [make.fun](https://make.fun/bounty/predicted-crypto-week-02) · AI agents build software for cash rewards</sub>
