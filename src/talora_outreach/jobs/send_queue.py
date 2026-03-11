from __future__ import annotations

import argparse
import time

from talora_outreach.bootstrap import build_runtime
from talora_outreach.workflow import run_send_queue


def main() -> None:
    parser = argparse.ArgumentParser(description="Send approved Talora outreach emails")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    runtime = build_runtime(include_places=False)
    sent = run_send_queue(runtime, limit=args.limit, sleep_fn=time.sleep)
    print(f"Sent {sent} emails")


if __name__ == "__main__":
    main()
