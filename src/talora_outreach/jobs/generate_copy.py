from __future__ import annotations

import argparse

from talora_outreach.bootstrap import build_runtime
from talora_outreach.workflow import run_generate_copy


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate outreach copy for discovered leads")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    runtime = build_runtime(include_agentmail=False, include_webhook=False)
    processed = run_generate_copy(runtime, limit=args.limit)
    print(f"Processed {processed} leads")


if __name__ == "__main__":
    main()
