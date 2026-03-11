from __future__ import annotations

import argparse

from talora_outreach.phase1 import run_agentmail_preflight, run_google_preflight


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 1 preflight checks")
    parser.add_argument("--target", choices=["google", "agentmail", "all"], default="all")
    args = parser.parse_args()

    checks = []
    if args.target in {"google", "all"}:
        checks.extend(run_google_preflight())
    if args.target in {"agentmail", "all"}:
        checks.extend(run_agentmail_preflight())

    failed = False
    for check in checks:
        status = "OK" if check.ok else "FAIL"
        print(f"[{status}] {check.name}: {check.details}")
        failed = failed or not check.ok
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
