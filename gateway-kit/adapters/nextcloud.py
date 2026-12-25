"""Nextcloud 适配器：/status.php 健康检查 + 文件/分享/用户/登录 webhook 事件归一化。"""

import re

name = "nextcloud"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/status.php" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _event_of(raw: str) -> tuple[str, str]:
    """把 Nextcloud 事件类名/类型名映射为 (event, severity)。"""
    low = str(raw or "").lower()
    if "failedlogin" in low or ("login" in low and ("fail" in low or "invalid" in low)):
        return "login-failed", "high"
    if "postlogin" in low or "login" in low or "loggedin" in low:
        return "login-success", "low"
    if "usercreated" in low or "usercreated" in low.replace("_", ""):
        return "user-created", "medium"
    if "userdeleted" in low or "disable" in low and "user" in low:
        return "user-deleted", "high"
    if "password" in low and ("change" in low or "reset" in low or "update" in low):
        return "password-changed", "high"
    if "share" in low:
        if any(w in low for w in ("delete", "removed", "expire", "revoke")):
            return "share-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "share-created", "medium"
        return "share-updated", "medium"
    if "beforenodedeleted" in low or "nodedeleted" in low:
        return "file-deleted", "high"
    if "nodecreated" in low or "beforenodecreated" in low:
        return "file-created", "low"
    if "noderenamed" in low:
        return "file-renamed", "low"
    if "nodecopied" in low:
        return "file-copied", "low"
    if "nodemoved" in low:
        return "file-moved", "low"
    if "nodewritten" in low or "nodetouched" in low or "nodechanged" in low:
        return "file-updated", "low"
    if "noderead" in low or "fileaccess" in low:
        return "file-accessed", "low"
    return (_slug(raw.split("\\")[-1].split(".")[-1]) if raw else "unknown"), "medium"


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "nextcloud", "event": "unknown", "severity": "medium",
                "title": str(payload)[:120], "body": "", "project": "", "actor": "", "url": ""}

    raw = ""
    for key in ("event", "type", "eventName", "action", "subject"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            raw = val.strip()
            break

    data = {}
    for key in ("data", "payload", "params", "object"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload

    node = data.get("node") if isinstance(data.get("node"), dict) else {}
    share = data.get("share") if isinstance(data.get("share"), dict) else {}

    path = _text(
        data.get("path") or node.get("path") or data.get("file") or data.get("fileName")
        or data.get("name") or data.get("target") or "",
        200,
    )
    user = _text(
        data.get("user") or data.get("userId") or data.get("actor") or data.get("uid")
        or share.get("uidOwner") or payload.get("user") or payload.get("actor") or "",
        80,
    )
    share_with = _text(
        data.get("shareWith") or data.get("share_with") or share.get("shareWith")
        or share.get("sharedWith") or data.get("recipient") or "",
        80,
    )
    url = _text(payload.get("url") or data.get("url") or "", 200)

    event, severity = _event_of(raw)
    short = _text(raw.split("\\")[-1].split(".")[-1] if raw else "", 80)
    target = path or user or share_with or "event"

    if event.startswith("file-"):
        action = event.split("-", 1)[1]
        title = f"Nextcloud file {action}: {target}"
        project = path.rsplit("/", 1)[0] if "/" in path else (path or "Nextcloud files")
    elif event.startswith("share-"):
        action = event.split("-", 1)[1]
        with_txt = f" with {share_with}" if share_with else ""
        title = f"Nextcloud share {action}: {target}{with_txt}"
        project = path or share_with or "Nextcloud sharing"
        severity = severity
    elif event.startswith("user-"):
        title = f"Nextcloud {event.replace('-', ' ')}: {user or target}"
        project = user or "Nextcloud users"
    elif event == "login-failed":
        title = f"Nextcloud login failed: {user or 'unknown user'}"
        project = user or "Nextcloud auth"
    elif event == "login-success":
        title = f"Nextcloud login: {user or 'unknown user'}"
        project = user or "Nextcloud auth"
    elif event == "password-changed":
        title = f"Nextcloud password changed: {user or target}"
        project = user or "Nextcloud auth"
        severity = "high"
    else:
        label = short or raw or "event"
        title = f"Nextcloud {label}: {target}"
        project = target if target != "event" else ""

    bits = []
    if short:
        bits.append(f"event={short}")
    if user:
        bits.append(f"user={user}")
    if path:
        bits.append(f"path={path}")
    if share_with:
        bits.append(f"shareWith={share_with}")
    for extra_key in ("oldPath", "oldpath", "renameFrom", "message", "reason", "ip", "ipAddress"):
        v = _text(data.get(extra_key) or payload.get(extra_key) or "", 120)
        if v:
            bits.append(f"{extra_key}={v}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "nextcloud",
        "event": event,
        "severity": severity,
        "title": title[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": user,
        "url": url,
    }
