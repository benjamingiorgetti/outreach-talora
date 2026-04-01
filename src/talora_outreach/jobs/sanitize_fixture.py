from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


EMAIL_RE = re.compile(r"(?P<local>[A-Z0-9._%+\-]+)@(?P<domain>[A-Z0-9.\-]+\.[A-Z]{2,})", re.IGNORECASE)
SECRET_KEYS = {
    "authorization",
    "api_key",
    "apikey",
    "secret",
    "signature",
    "svix-signature",
    "svix-id",
    "svix-timestamp",
    "webhook_secret",
}
DROP_CONTAINER_KEYS = {"headers"}
ID_KEYS = {
    "id",
    "thread_id",
    "message_id",
    "calendar_event_id",
    "booking_attempt_token",
    "event_id",
}
NAME_KEYS = {"name", "from_name", "business_name", "full_name"}


class FixtureSanitizer:
    def __init__(self):
        self.replacements: dict[tuple[str, str], str] = {}

    def sanitize(self, value: Any, *, key_path: tuple[str, ...] = ()) -> Any:
        if isinstance(value, dict):
            return self._sanitize_dict(value, key_path=key_path)
        if isinstance(value, list):
            return [self.sanitize(item, key_path=key_path) for item in value]
        if isinstance(value, str):
            return self._sanitize_string(value, key_path=key_path)
        return value

    def _sanitize_dict(self, value: dict[str, Any], *, key_path: tuple[str, ...]) -> dict[str, Any]:
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            normalized_key = key.lower()
            if normalized_key in DROP_CONTAINER_KEYS:
                continue
            if normalized_key in SECRET_KEYS:
                continue
            sanitized[key] = self.sanitize(item, key_path=(*key_path, normalized_key))
        return sanitized

    def _sanitize_string(self, value: str, *, key_path: tuple[str, ...]) -> str:
        key = key_path[-1] if key_path else ""
        if key in SECRET_KEYS:
            return ""
        if key in ID_KEYS:
            return self._deterministic_replace("id", value, prefix=self._prefix_for_key(key))
        if key in NAME_KEYS:
            return self._deterministic_replace("name", value, prefix="name")
        sanitized = EMAIL_RE.sub(lambda match: self._fake_email(match.group(0)), value)
        if key.endswith("email") and sanitized == value:
            return self._fake_email(value)
        return sanitized

    def _fake_email(self, value: str) -> str:
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:8]
        return f"user-{digest}@example.test"

    def _deterministic_replace(self, kind: str, value: str, *, prefix: str) -> str:
        cache_key = (kind, value)
        if cache_key in self.replacements:
            return self.replacements[cache_key]
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:10]
        replacement = f"{prefix}_{digest}"
        self.replacements[cache_key] = replacement
        return replacement

    @staticmethod
    def _prefix_for_key(key: str) -> str:
        if key == "thread_id":
            return "thr"
        if key == "message_id":
            return "msg"
        if key == "calendar_event_id":
            return "evt"
        if key == "booking_attempt_token":
            return "token"
        if key == "event_id":
            return "event"
        return "id"


def sanitize_payload(payload: Any) -> Any:
    return FixtureSanitizer().sanitize(payload)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sanitize a real provider payload into a replayable fixture")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--kind", required=True, choices=["agentmail_webhook", "calendar_event", "calendar_freebusy"])
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    payload = json.loads(input_path.read_text())
    sanitized = sanitize_payload(payload)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(sanitized, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
