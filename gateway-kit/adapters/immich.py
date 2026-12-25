"""Immich 适配器：/api/server-info/ping 健康检查 + 资产/分享/相册/用户/备份/任务 webhook 事件归一化。"""

import re

name = "immich"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/api/server-info/ping" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    """把 Immich type/action（或事件串）映射为 (event, severity)。"""
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
    if "fail" in low or "error" in low:
        if "backup" in low:
            return "backup-failed", "high"
        if "job" in low or "queue" in low:
            return "job-failed", "high"
        if "login" in low or "auth" in low:
            return "login-failed", "high"
        if "backup" in low:
            return "backup-failed", "high"
        return "error", "high"
    if "backup" in low:
        if any(w in low for w in ("complete", "success", "done", "finish")):
            return "backup-completed", "low"
        return "backup-event", "medium"
    if "job" in low or "queue" in low or "task" in low:
        if any(w in low for w in ("success", "complete", "done", "finish")):
            return "job-completed", "low"
        return "job-event", "medium"
    if "login" in low or "auth" in low:
        if any(w in low for w in ("fail", "invalid", "denied", "lock")):
            return "login-failed", "high"
        return "login-success", "low"
    if "share" in low:
        if any(w in low for w in ("delete", "remove", "revoke", "expire")):
            return "share-deleted", "high"
        if any(w in low for w in ("create", "add", "new", "share")):
            return "share-created", "medium"
        return "share-updated", "medium"
    if "album" in low:
        if any(w in low for w in ("delete", "remove")) and "asset" not in low:
            return "album-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "album-created", "low"
        return "album-updated", "low"
    if "user" in low or "account" in low:
        if "password" in low:
            return "password-changed", "high"
        if any(w in low for w in ("delete", "remove", "disable")):
            return "user-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "user-created", "medium"
        return "user-updated", "medium"
    if "asset" in low or "photo" in low or "video" in low or "media" in low or "file" in low:
        if any(w in low for w in ("delete", "trash", "remove")):
            return "asset-deleted", "high"
        if any(w in low for w in ("upload", "create", "add", "new", "import")):
            return "asset-uploaded", "low"
        if "favorite" in low:
            return "asset-favorited", "low"
        if any(w in low for w in ("restore", "recover")):
            return "asset-restored", "medium"
        if any(w in low for w in ("update", "edit", "rename", "metadata")):
            return "asset-updated", "low"
        return "asset-event", "medium"
    if "library" in low:
        if "delete" in low or "remove" in low:
            return "library-deleted", "high"
        return "library-event", "medium"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "immich", "event": "unknown", "severity": "medium",
                "title": str(payload)[:120], "body": "", "project": "", "actor": "", "url": ""}

    category = _text(payload.get("type") or payload.get("category") or payload.get("resource") or "", 60)
    action = _text(payload.get("action") or payload.get("operation") or payload.get("verb") or "", 60)
    raw_single = ""
    for key in ("event", "eventName", "name", "eventType"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            raw_single = val.strip()
            break
    raw = ".".join(x for x in (category, action) if x) if (category and action) else (raw_single or category or action or "unknown")
    if not category and raw_single:
        parts = re.split(r"[._:\s/]+", raw_single)
        category = parts[0] if parts else ""
        action = parts[1] if len(parts) > 1 else ""

    data = {}
    for key in ("data", "payload", "asset", "share", "album", "user", "backup"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    asset = payload.get("asset") if isinstance(payload.get("asset"), dict) else data

    label = _text(
        asset.get("originalFileName") or asset.get("fileName") or asset.get("name")
        or data.get("originalFileName") or data.get("fileName") or data.get("path")
        or data.get("albumName") or data.get("title") or data.get("name")
        or payload.get("originalFileName") or payload.get("fileName") or payload.get("albumName")
        or payload.get("title") or payload.get("id") or payload.get("assetId") or "",
        120,
    )
    ident = _text(
        asset.get("id") or data.get("id") or data.get("assetId") or data.get("albumId")
        or data.get("shareId") or data.get("userId") or payload.get("id") or payload.get("assetId") or "",
        80,
    )
    actor = _text(
        payload.get("ownerId") or payload.get("userId") or payload.get("user") or payload.get("actor")
        or data.get("ownerId") or data.get("userId") or data.get("user") or payload.get("email")
        or data.get("email") or "",
        80,
    )
    url = _text(payload.get("url") or data.get("url") or "", 200)

    event, severity = _classify(category, action, raw)
    verb = event.split("-", 1)[1] if "-" in event else event
    family = event.split("-", 1)[0]
    if family == "asset":
        title = f"Immich asset {verb}: {label or ident or 'asset'}"
        project = label or ident or "Immich library"
        project = project.rsplit("/", 1)[0] if "/" in project else project
    elif family == "share":
        title = f"Immich share {verb}: {label or ident or 'share'}"
        project = label or ident or "Immich sharing"
    elif family == "album":
        title = f"Immich album {verb}: {label or ident or 'album'}"
        project = label or ident or "Immich albums"
    elif family == "user":
        title = f"Immich user {verb}: {actor or label or ident or 'user'}"
        project = actor or "Immich users"
    elif event == "login-failed":
        title = f"Immich login failed: {actor or 'unknown user'}"
        project = actor or "Immich auth"
    elif event == "login-success":
        title = f"Immich login: {actor or 'unknown user'}"
        project = actor or "Immich auth"
    elif event == "password-changed":
        title = f"Immich password changed: {actor or label or 'user'}"
        project = actor or "Immich auth"
    elif family in ("backup", "job", "library"):
        title = f"Immich {family} {verb}: {label or ident or family}"
        project = label or ident or f"Immich {family}"
    else:
        title = f"Immich {verb}: {label or ident or 'event'}"
        project = label or ident or ""

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if actor:
        bits.append(f"user={actor}")
    if label:
        bits.append(f"item={label}")
    if ident:
        bits.append(f"id={ident}")
    for extra in ("message", "error", "reason", "ip", "ipAddress", "count", "duplicates"):
        v = _text(payload.get(extra) or data.get(extra) or "", 120)
        if v:
            bits.append(f"{extra}={v}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "immich",
        "event": event,
        "severity": severity,
        "title": title[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": url,
    }
