"""Drive a running server over HTTP: accounts, lookup, access control, chat and streaming."""

import sys
import time
import uuid

import _bootstrap  # noqa: F401
import httpx

BASE = "http://127.0.0.1:8000/api/v1"


def main() -> int:
    failures = 0
    started = time.monotonic()

    def check(name: str, ok: bool, detail: object = "") -> None:
        nonlocal failures, started
        failures += not ok
        seconds, started = time.monotonic() - started, time.monotonic()
        print(f"{'OK  ' if ok else 'FAIL'} {seconds:5.1f}s {name} {detail}", flush=True)

    with httpx.Client(timeout=200) as http:
        def sign_in() -> dict[str, str]:
            email, password = f"smoke-{uuid.uuid4().hex[:10]}@example.com", uuid.uuid4().hex
            http.post(f"{BASE}/auth/register", json={"email": email, "password": password})
            reply = http.post(f"{BASE}/auth/login", data={"username": email, "password": password})
            return {"Authorization": f"Bearer {reply.json()['access_token']}"}

        ready = http.get(f"{BASE}/health/ready")
        print("ready:", ready.json())
        check("ready", ready.status_code == 200)
        user, other = sign_in(), sign_in()
        chat = http.post(f"{BASE}/conversations", json={}, headers=user).json()["id"]
        url = f"{BASE}/conversations/{chat}"
        rows = http.get(f"{BASE}/hadiths/muslim/2564", headers=user).json()
        check("Muslim 2564 variants", len(rows) == 3, [row["citation"] for row in rows])
        reply = http.post(f"{url}/messages", json={"message": "Bukhari 1 dikhao"}, headers=user)
        check("exact lookup in chat", reply.json().get("status") == "answered")
        check("history", len(http.get(url, headers=user).json()["messages"]) == 2)
        check("other user gets 404", http.get(url, headers=other).status_code == 404)
        topic = http.post(f"{url}/messages", json={"message": "Sabr par hadith"}, headers=user)
        body = topic.json()
        detail = body.get("status") or body.get("error", {}).get("code")
        check("topic question", topic.status_code in {200, 429, 503}, f"{topic.status_code} {detail}")
        stream = http.post(f"{url}/messages/stream", json={"message": "Muslim 2564b"}, headers=user)
        check("stream", "event: done" in stream.text, stream.headers["content-type"])
        check("delete", http.delete(url, headers=user).status_code == 204)
        check("gone", http.get(url, headers=user).status_code == 404)
    print("failed checks:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
