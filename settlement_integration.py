"""Server-side integration for the DingTalk settlement module."""
import base64
import hashlib
import hmac
import json
import os
import time
import urllib.request
import uuid

SETTLEMENT_AUDIENCE = "dingtalk-settlement"
SETTLEMENT_REVOKE_AUDIENCE = "dingtalk-settlement-revoke"


def settlement_role(user):
    """Map the host account to the first-phase shared-ledger permission."""
    if user["role"] == "city":
        return "admin"
    if user["role"] == "branch" and user["grid_id"] is None:
        return "operator"
    if user["role"] == "branch":
        return "viewer"
    return None


def _b64encode(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _mint_ticket(subject, name, role, secret, audience):
    if not secret or len(secret) < 32:
        raise ValueError("SETTLEMENT_SSO_SECRET is missing or too short")
    now = int(time.time())
    payload = {
        "sub": str(subject),
        "name": str(name)[:100],
        "role": role,
        "aud": audience,
        "iat": now,
        "exp": now + 60,
        "jti": str(uuid.uuid4()),
    }
    encoded = _b64encode(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
    return encoded + "." + _b64encode(signature)


def create_settlement_ticket(user, secret):
    role = settlement_role(user)
    if not role:
        raise ValueError("This account has no settlement permission")
    return _mint_ticket(user["id"], user["display_name"] or user["username"], role, secret, SETTLEMENT_AUDIENCE)


def revoke_settlement_sessions(user_id, secret, origin, internal_base=None, timeout=2):
    """Revoke all module sessions for a host user using a one-time backend ticket."""
    base = (internal_base or os.environ.get("SETTLEMENT_INTERNAL_BASE_URL", "http://127.0.0.1:3010/settlement/")).rstrip("/") + "/"
    ticket = _mint_ticket(user_id, "主网站权限同步", "viewer", secret, SETTLEMENT_REVOKE_AUDIENCE)
    request = urllib.request.Request(
        base + "api/sso/revoke",
        data=json.dumps({"ticket": ticket}, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Origin": origin.rstrip("/"),
            "X-Requested-With": "SettlementModule",
            "Cache-Control": "no-store",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError("Settlement session revocation failed")
    return int(result.get("revoked", 0))
