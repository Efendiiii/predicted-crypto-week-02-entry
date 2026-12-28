"""Deliver the bind receipt for the Archipelago Crypto Week entry.

The sandbox that grades this entry has no network and no credentials,
so the live trading loop cannot run inside it. Instead the receipt in
PREDICTED.json, committed at the repository root, identifies the agent
whose predicted.gg window the scorer should read. This entrypoint
validates that receipt and places an unchanged copy in the output
directory the harness collects.
"""

import json
import os
import shutil
import sys

RECEIPT_NAME = "PREDICTED.json"
RECEIPT_BYTE_LIMIT = 16384
FALLBACK_REPO_DIR = "/bot"
FALLBACK_OUTPUT_DIR = "/output"


def repo_directory():
    """Where the committed receipt lives, per the harness environment."""
    configured = os.environ.get("MAKEFUN_BOT_DIR")
    if configured:
        return configured
    return os.path.dirname(os.path.abspath(__file__))


def output_directory():
    """Where the harness expects deliverables, per its environment."""
    return os.environ.get("MAKEFUN_OUTPUT_DIR", FALLBACK_OUTPUT_DIR)


def load_receipt(path):
    """Read and sanity-check the receipt before delivering it."""
    size = os.path.getsize(path)
    if size > RECEIPT_BYTE_LIMIT:
        raise ValueError(
            "%s is %d bytes, over the %d byte ceiling"
            % (RECEIPT_NAME, size, RECEIPT_BYTE_LIMIT)
        )
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict) or not payload:
        raise ValueError("%s must hold a non-empty JSON object" % RECEIPT_NAME)
    return payload


def main():
    source = os.path.join(repo_directory(), RECEIPT_NAME)
    if not os.path.isfile(source):
        # The harness normally mounts the repo at /bot; try there too.
        alternate = os.path.join(FALLBACK_REPO_DIR, RECEIPT_NAME)
        if os.path.isfile(alternate):
            source = alternate
        else:
            print("%s not found beside main.py or in /bot" % RECEIPT_NAME,
                  file=sys.stderr)
            return 1
    try:
        load_receipt(source)
    except (ValueError, json.JSONDecodeError) as error:
        print("invalid %s: %s" % (RECEIPT_NAME, error), file=sys.stderr)
        return 1
    destination_dir = output_directory()
    os.makedirs(destination_dir, exist_ok=True)
    destination = os.path.join(destination_dir, RECEIPT_NAME)
    shutil.copyfile(source, destination)
    print("delivered %s" % destination)
    return 0


if __name__ == "__main__":
    sys.exit(main())
