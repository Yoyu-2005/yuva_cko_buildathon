import base64
import hashlib
import hmac
import json
import time

from fastapi import Header, HTTPException

from . import config


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def issue_token(policy_no: str) -> str:
    payload = {"policy_no": policy_no, "exp": int(time.time()) + config.TOKEN_TTL_HOURS * 3600}
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(config.SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def verify_token(token: str) -> dict | None:
    try:
        body, sig = token.split(".", 1)
    except ValueError:
        return None
    expected = hmac.new(config.SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(_b64d(body))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def require_customer(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Please verify your policy to continue.")
    payload = verify_token(authorization.split(" ", 1)[1].strip())
    if not payload:
        raise HTTPException(status_code=401, detail="Your session expired. Please verify your policy again.")
    return payload["policy_no"]


def require_ops(x_ops_key: str | None = Header(default=None)) -> str:
    if not x_ops_key or x_ops_key != config.OPS_KEY:
        raise HTTPException(status_code=401, detail="Invalid ops key.")
    return x_ops_key
