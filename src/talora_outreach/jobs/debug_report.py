from __future__ import annotations

import argparse

from talora_outreach.bootstrap import build_runtime
from talora_outreach.config import Settings
from talora_outreach.debug_report import cli_debug_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Print an operator-friendly debug report for a lead")
    parser.add_argument("--lead-id", required=True)
    args = parser.parse_args()

    runtime = build_runtime(Settings.from_env())
    snapshot = runtime.sheets.build_debug_snapshot(args.lead_id)
    if snapshot is None:
        raise SystemExit(1)
    print(cli_debug_report(snapshot))


if __name__ == "__main__":
    main()
