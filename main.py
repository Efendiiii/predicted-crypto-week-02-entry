"""Sandbox entrypoint for predicted-crypto-week-02 (Python 3.13).

The make.fun sandbox is network-isolated and holds no secrets, so this
program does one job: copy the committed PREDICTED.json bind receipt from
the repository root (/bot) to /output/PREDICTED.json byte for byte. The
house scorer then reads the signed predicted.gg window for the bound
agent. The live crypto bot (bot.py) runs outside the sandbox on the
entrant's own machine across the seven-day race; nothing it does is
executed here.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

MAX_BIND_BYTES = 16384  # hard gate: bind_file size ceiling


def main() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    src = bot_dir / "PREDICTED.json"
    if not src.is_file():
        print(f"PREDICTED.json missing in {bot_dir}", file=sys.stderr)
        return 1
    if src.stat().st_size > MAX_BIND_BYTES:
        print("PREDICTED.json exceeds 16384 bytes", file=sys.stderr)
        return 1
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, output_dir / "PREDICTED.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
