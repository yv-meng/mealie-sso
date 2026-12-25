"""Wallabag 适配器：/status 健康检查 + 条目/标签/用户/登录 webhook 事件归一化。"""

import re
from urllib.parse import urlparse

name = "wallabag"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/status" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
    if "tag" in low:
        if any(w in low for w in ("delete", "remove")):
            return "tag-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "tag-created", "low"
        return "tag-updated", "low"
    if "login" in low or "auth" in low:
        if any(w in low for w in ("fail", "invalid", "denied", "lock")):
            return "login-failed", "high"
        return "login-success", "low"
    if "user" in low or "account" in low:
        if any(w in low for w in ("delete", "remove", "disable")):
            return "user-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "user-created", "medium"
        return "user-updated", "medium"
    if "entry" in low or "item" in low or "article" in low:
        if any(w in low for w in ("fail", "error", "timeout", "unreachable")):
            return "entry-failed", "high"
        if any(w in low for w in ("delete", "remove")):
            return "entry-deleted", "medium"
        if any(w in low for w in ("create", "add", "new", "save")):
            return "entry-created", "low"
        if "archive" in low:
            return "entry-archived", "low"
        if any(w in low for w in ("star", "favorite", "bookmark")):
            return "entry-starred", "low"
        if "read" in low:
            return "entry-read", "low"
        if any(w in low for w in ("update", "edit", "change")):
            return "entry-updated", "low"
        return "entry-event", "medium"
    if "fetch" in low and any(w in low for w in ("fail", "error", "timeout")):
        return "fetch-failed", "high"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "wallabag", "event": "unknown", "severity": "medium",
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
    for key in ("data", "payload", "entry", "item", "tag", "user"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    entry = payload.get("entry") if isinstance(payload.get("entry"), dict) else {}
    if not entry and category.lower().startswith(("entry", "item", "article")):
        entry = data

    title = _text(
        entry.get("title") or entry.get("name") or data.get("title") or data.get("name")
        or payload.get("title") or payload.get("name") or "",
        140,
    )
    url = _text(entry.get("url") or payload.get("url") or data.get("url") or "", 200)
    ident = _text(entry.get("id") or payload.get("id") or data.get("id") or "", 60)
    actor = _text(
        payload.get("user") or payload.get("actor") or payload.get("username")
        or (payload.get("user") if isinstance(payload.get("user"), str) else "")
        or (entry.get("user") if isinstance(entry.get("user"), str) else "")
        or data.get("user") or "",
        80,
    )
    if not actor and isinstance(payload.get("user"), dict):
        actor = _text(payload["user"].get("name") or payload["user"].get("username") or payload["user"].get("email") or "", 80)
    tags = entry.get("tags") or payload.get("tags") or data.get("tags") or []
    if isinstance(tags, list):
        tag_txt = ",".join(_text(t if isinstance(t, str) else (t.get("name") or t.get("label") if isinstance(t, dict) else t), 30) for t in tags[:6])
    else:
        tag_txt = _text(tags, 80)
    error_txt = _text(payload.get("error") or payload.get("message") or data.get("error") or data.get("message") or "", 140)
    host = ""
    if url:
        try:
            host = (urlparse(url).hostname or "").lower()
        except ValueError:
            host = ""

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = title or url or ident or _text(payload.get("name") or "", 80) or "entry"
    if family == "entry":
        title_out = f"Wallabag entry {verb}: {label}"
        project = host or label
    elif family == "tag":
        title_out = f"Wallabag tag {verb}: {label}"
        project = label
    elif family == "user":
        title_out = f"Wallabag user {verb}: {actor or label}"
        project = actor or label
    elif event == "login-failed":
        title_out = f"Wallabag login failed: {actor or 'unknown user'}"
        project = actor or "Wallabag auth"
    elif event == "login-success":
        title_out = f"Wallabag login: {actor or 'unknown user'}"
        project = actor or "Wallabag auth"
    elif event == "fetch-failed":
        title_out = f"Wallabag fetch failed: {label}"
        project = host or label
    else:
        title_out = f"Wallabag {verb}: {label}"
        project = host or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if ident:
        bits.append(f"id={ident}")
    if url:
        bits.append(f"url={url}")
    if tag_txt:
        bits.append(f"tags={tag_txt}")
    if actor:
        bits.append(f"user={actor}")
    if error_txt:
        bits.append(f"error={error_txt}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "wallabag",
        "event": event,
        "severity": severity,
        "title": title_out[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": url,
    }
