from __future__ import annotations

import argparse

from talora_outreach.phase1 import run_phase1_google_smoke


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Google side of the Phase 1 smoke test")
    parser.add_argument("--keyword", default="peluquería")
    parser.add_argument("--zone", default="Palermo")
    parser.add_argument("--max-results", type=int, default=5)
    parser.add_argument("--copy-limit", type=int, default=5)
    args = parser.parse_args()

    results = run_phase1_google_smoke(
        keyword=args.keyword,
        zone=args.zone,
        max_results=args.max_results,
        copy_limit=args.copy_limit,
    )
    print(f"Inserted leads: {results['inserted']}")
    print(f"Processed leads for review: {results['processed']}")
    print("Next step: revisar Google Sheets, marcar approve_send=YES en 1-3 leads y luego correr send_queue.")


if __name__ == "__main__":
    main()
