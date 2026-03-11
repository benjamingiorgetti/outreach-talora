from __future__ import annotations

import argparse

from talora_outreach.bootstrap import build_runtime
from talora_outreach.workflow import run_followups


def main() -> None:
    parser = argparse.ArgumentParser(description="Send Talora outreach follow-ups")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    runtime = build_runtime(include_places=False)
    sent = run_followups(runtime, limit=args.limit)
    print(f"Sent {sent} follow-ups")


if __name__ == "__main__":
    main()
