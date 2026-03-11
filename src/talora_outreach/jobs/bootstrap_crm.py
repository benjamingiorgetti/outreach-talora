from __future__ import annotations

import argparse

from talora_outreach.phase1 import run_google_preflight


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Google config and bootstrap the CRM sheet schema")
    args = parser.parse_args()
    _ = args
    checks = run_google_preflight()
    failed = False
    for check in checks:
        status = "OK" if check.ok else "FAIL"
        print(f"[{status}] {check.name}: {check.details}")
        failed = failed or not check.ok
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
