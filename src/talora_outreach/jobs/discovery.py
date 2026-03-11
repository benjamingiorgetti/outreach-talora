from __future__ import annotations

import argparse

from talora_outreach.bootstrap import build_runtime
from talora_outreach.workflow import run_discovery


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Talora outreach discovery")
    parser.add_argument("--keywords", nargs="*", default=None)
    parser.add_argument("--zones", nargs="*", default=None)
    parser.add_argument("--max-results-per-query", type=int, default=10)
    args = parser.parse_args()
    runtime = build_runtime(include_agentmail=False, include_webhook=False)
    inserted = run_discovery(runtime, args.keywords, args.zones, args.max_results_per_query)
    print(f"Inserted {inserted} leads")


if __name__ == "__main__":
    main()
