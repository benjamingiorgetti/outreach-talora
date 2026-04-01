from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

import httpx


@dataclass(slots=True)
class SendResult:
    message_id: str
    thread_id: str
    raw: dict[str, Any]


class AgentMailClient:
    def __init__(self, api_key: str, inbox_id: str, base_url: str = "https://api.agentmail.to/v0", client: httpx.Client | None = None):
        if not api_key:
            raise RuntimeError("AGENTMAIL_API_KEY is required")
        if not inbox_id:
            raise RuntimeError("AGENTMAIL_INBOX_ID is required")
        self.api_key = api_key
        self.inbox_id = inbox_id
        self.base_url = base_url.rstrip("/")
        self.client = client or httpx.Client(timeout=20.0)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def get_inbox(self) -> dict[str, Any]:
        return self._request("GET", f"/inboxes/{self.inbox_id}")

    def list_labels(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/labels")
        return data.get("labels", []) if isinstance(data, dict) else []

    def create_label(self, name: str) -> dict[str, Any]:
        return self._request("POST", "/labels", json={"name": name})

    def ensure_label(self, name: str) -> None:
        try:
            labels = self.list_labels()
        except httpx.HTTPError:
            return
        if any(label.get("name") == name for label in labels):
            return
        try:
            self.create_label(name)
        except httpx.HTTPError:
            return

    def send_initial(self, to: str, subject: str, text: str, from_name: str, labels: list[str] | None = None, client_id: str | None = None) -> SendResult:
        payload = {
            "to": [to],
            "subject": subject,
            "text": text,
            "from_name": from_name,
            "labels": labels or [],
        }
        if client_id:
            payload["client_id"] = client_id
        data = self._request("POST", f"/inboxes/{self.inbox_id}/messages/send", json=payload)
        message = data.get("message", data)
        thread = data.get("thread", {})
        return SendResult(
            message_id=message.get("message_id") or message.get("id") or "",
            thread_id=thread.get("thread_id") or thread.get("id") or message.get("thread_id") or "",
            raw=data,
        )

    def get_thread(self, thread_id: str) -> dict[str, Any]:
        return self._request("GET", f"/threads/{thread_id}")

    def get_message(self, message_id: str) -> dict[str, Any]:
        return self._request("GET", f"/inboxes/{self.inbox_id}/messages/{message_id}")

    def reply_to_message(self, message_id: str, text: str, from_name: str, labels: list[str] | None = None) -> SendResult:
        payload = {"text": text, "from_name": from_name, "labels": labels or []}
        data = self._request("POST", f"/inboxes/{self.inbox_id}/messages/{message_id}/reply", json=payload)
        message = data.get("message", data)
        thread = data.get("thread", {})
        return SendResult(
            message_id=message.get("message_id") or message.get("id") or "",
            thread_id=thread.get("thread_id") or thread.get("id") or message.get("thread_id") or "",
            raw=data,
        )

    def reply_to_thread(self, thread_id: str, text: str, from_name: str, labels: list[str] | None = None) -> SendResult:
        thread = self.get_thread(thread_id)
        messages = thread.get("messages", [])
        if not messages:
            raise RuntimeError(f"Thread {thread_id} has no messages to reply to")
        last_message = messages[-1]
        message_id = last_message.get("message_id") or last_message.get("id")
        if not message_id:
            raise RuntimeError(f"Thread {thread_id} did not expose a reply target")
        return self.reply_to_message(message_id=message_id, text=text, from_name=from_name, labels=labels)

    def _request(self, method: str, path: str, json: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self.client.request(
            method,
            f"{self.base_url}{path}",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=json,
        )
        response.raise_for_status()
        if not response.content:
            return {}
        return response.json()


def extract_inbound_content(message: dict[str, Any]) -> dict[str, str]:
    text = str(message.get("text") or message.get("body") or "").strip()
    html = str(message.get("html") or message.get("body_html") or "").strip()
    if not text and html:
        text = _html_to_text(html)
    return {
        "raw_text": text,
        "html": html,
    }


def _html_to_text(html: str) -> str:
    collapsed = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    stripped = re.sub(r"<[^>]+>", " ", collapsed)
    normalized = re.sub(r"\s+", " ", stripped)
    return normalized.strip()
