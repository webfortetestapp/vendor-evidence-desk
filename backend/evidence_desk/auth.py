"""Demo sign-in: mock users, one team each, and a signed session cookie.

This shows how team workspaces behave; it is NOT real security. The demo accounts and
their passwords are listed on the sign-in page on purpose. For real use, replace DEMO_USERS
with an identity provider and set EVIDENCE_SESSION_SECRET.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import asdict, dataclass

from fastapi import HTTPException, Request

COOKIE_NAME = "ved_session"
SESSION_TTL_S = 7 * 24 * 3600
# Without EVIDENCE_SESSION_SECRET a fixed demo secret is used, so sessions survive restarts and
# work across serverless instances. Fine for public demo accounts; set a real secret otherwise.
SECRET = os.environ.get("EVIDENCE_SESSION_SECRET", "vendor-evidence-desk-demo-secret").encode()

TEAMS = {
    "ops": {"name": "Operations", "focus": "e-signature tools"},
    "marketing": {"name": "Marketing", "focus": "email marketing tools"},
}


@dataclass(frozen=True)
class User:
    email: str
    name: str
    team: str

    def public(self) -> dict:
        return {**asdict(self), "team_name": TEAMS[self.team]["name"], "team_focus": TEAMS[self.team]["focus"]}


DEMO_USERS: dict[str, tuple[str, User]] = {
    "alex@example.com": ("ops-demo", User("alex@example.com", "Alex Rivera", "ops")),
    "sam@example.com": ("marketing-demo", User("sam@example.com", "Sam Okafor", "marketing")),
}


def demo_accounts() -> list[dict]:
    """Shown on the sign-in page so anyone with the demo link can get in."""
    return [{**u.public(), "password": pw} for pw, u in DEMO_USERS.values()]


def authenticate(email: str, password: str) -> User | None:
    entry = DEMO_USERS.get(email.strip().lower())
    if entry and hmac.compare_digest(entry[0].encode(), password.encode()):
        return entry[1]
    return None


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_token(user: User, now: float | None = None) -> str:
    payload = _b64(json.dumps({"sub": user.email, "exp": int((now or time.time()) + SESSION_TTL_S)}).encode())
    sig = _b64(hmac.new(SECRET, payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def read_token(token: str | None, now: float | None = None) -> User | None:
    if not token or token.count(".") != 1:
        return None
    payload, sig = token.split(".")
    expected = _b64(hmac.new(SECRET, payload.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(_unb64(payload))
    except ValueError:
        return None
    if data.get("exp", 0) < (now or time.time()):
        return None
    entry = DEMO_USERS.get(data.get("sub", ""))
    return entry[1] if entry else None


def current_user(request: Request) -> User:
    """FastAPI dependency: the signed-in user, or 401."""
    user = read_token(request.cookies.get(COOKIE_NAME))
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user
