"""Miniflux 适配器：/healthcheck 健康检查 + 条目/订阅源/用户/登录/分类/集成 webhook 事件归一化。"""

import re

name = "miniflux"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/healthcheck" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
    if "feed" in low:
        if any(w in low for w in ("fail", "error", "refused", "timeout", "unreachable")):
            return "feed-failed", "high"
        if any(w in low for w in ("delete", "remove")):
            return "feed-deleted", "high"
        if any(w in low for w in ("create", "add", "new", "subscribe")):
            return "feed-created", "low"
        if any(w in low for w in ("update", "refresh", "fetch", "crawl")):
            return "feed-updated", "low"
        return "feed-event", "medium"
    if "login" in low or "auth" in low:
        if any(w in low for w in ("fail", "invalid", "denied", "lock")):
            return "login-failed", "high"
        return "login-success", "low"
    if "password" in low:
        return "password-changed", "high"
    if "user" in low or "account" in low:
        if any(w in low for w in ("delete", "remove", "disable")):
            return "user-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "user-created", "medium"
        return "user-updated", "medium"
    if "categor" in low:
        if any(w in low for w in ("delete", "remove")):
            return "category-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "category-created", "low"
        return "category-updated", "low"
    if "integration" in low:
        if any(w in low for w in ("delete", "remove")):
            return "integration-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "integration-created", "low"
        return "integration-updated", "low"
    if "api" in low and ("key" in low or "token" in low):
        if any(w in low for w in ("delete", "revoke", "remove")):
            return "api-key-deleted", "medium"
        return "api-key-created", "medium"
    if "entry" in low or "item" in low or "article" in low:
        if any(w in low for w in ("delete", "remove", "purge")):
            return "entry-deleted", "medium"
        if any(w in low for w in ("create", "add", "new", "fetch")):
            return "entry-created", "low"
        if any(w in low for w in ("star", "bookmark", "favorite", "save")):
            return "entry-starred", "low"
        if "update" in low or "edit" in low or "change" in low:
            return "entry-updated", "low"
        if "read" in low:
            return "entry-read", "low"
        return "entry-event", "medium"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "miniflux", "event": "unknown", "severity": "medium",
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
    for key in ("data", "payload", "entry", "feed", "user"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    entry = payload.get("entry") if isinstance(payload.get("entry"), dict) else {}
    feed = payload.get("feed") if isinstance(payload.get("feed"), dict) else {}
    if not entry and category.lower().startswith(("entry", "item", "article")):
        entry = data
    if not feed and category.lower() == "feed":
        feed = data
    if not feed and isinstance(entry.get("feed"), dict):
        feed = entry["feed"]

    title = _text(
        entry.get("title") or feed.get("title") or data.get("title")
        or payload.get("title") or payload.get("name") or "",
        140,
    )
    feed_name = _text(
        feed.get("title") or entry.get("feed_title") or payload.get("feed_title")
        or payload.get("feedTitle") or data.get("feed_title") or "",
        100,
    )
    ident = _text(entry.get("id") or feed.get("id") or payload.get("id") or data.get("id") or "", 60)
    actor = _text(
        payload.get("user") or payload.get("username") or payload.get("user_name") or payload.get("actor")
        or entry.get("user") or data.get("user") or payload.get("userName") or "",
        80,
    )
    url = _text(entry.get("url") or payload.get("url") or data.get("url") or "", 200)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = title or feed_name or ident or "item"
    if family == "entry":
        title_out = f"Miniflux entry {verb}: {label}"
        project = feed_name or label
    elif family == "feed":
        title_out = f"Miniflux feed {verb}: {feed_name or label}"
        project = feed_name or label
    elif family in ("user",):
        title_out = f"Miniflux user {verb}: {actor or label}"
        project = actor or label
    elif event == "login-failed":
        title_out = f"Miniflux login failed: {actor or 'unknown user'}"
        project = actor or "Miniflux auth"
    elif event == "login-success":
        title_out = f"Miniflux login: {actor or 'unknown user'}"
        project = actor or "Miniflux auth"
    elif event == "password-changed":
        title_out = f"Miniflux password changed: {actor or label}"
        project = actor or "Miniflux auth"
    elif family in ("category", "integration", "api-key"):
        title_out = f"Miniflux {family} {verb}: {label}"
        project = label
    else:
        title_out = f"Miniflux {verb}: {label}"
        project = feed_name or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if ident:
        bits.append(f"id={ident}")
    if feed_name:
        bits.append(f"feed={feed_name}")
    if actor:
        bits.append(f"user={actor}")
    if url:
        bits.append(f"url={url}")
    for extra in ("message", "error", "reason", "status"):
        v = _text(payload.get(extra) or data.get(extra) or entry.get(extra) or "", 120)
        if v:
            bits.append(f"{extra}={v}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "miniflux",
        "event": event,
        "severity": severity,
        "title": title_out[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": url,
    }
