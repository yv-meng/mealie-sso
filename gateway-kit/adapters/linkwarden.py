"""Linkwarden 适配器：/api/v1/health 健康检查 + 链接/合集/标签/分享/用户/登录 webhook 事件归一化。"""

import re

name = "linkwarden"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/api/v1/health" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
    if "collection" in low:
        if any(w in low for w in ("delete", "remove")):
            return "collection-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "collection-created", "low"
        if any(w in low for w in ("update", "edit", "rename", "share")):
            return "collection-updated", "low"
        return "collection-event", "medium"
    if "tag" in low:
        if any(w in low for w in ("delete", "remove")):
            return "tag-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "tag-created", "low"
        return "tag-updated", "low"
    if "share" in low:
        if any(w in low for w in ("delete", "remove", "revoke", "expire")):
            return "share-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "share-created", "medium"
        return "share-updated", "medium"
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
    if "link" in low or "bookmark" in low or "url" in low:
        if any(w in low for w in ("fail", "error", "timeout", "unreachable")):
            return "link-failed", "high"
        if any(w in low for w in ("delete", "remove", "trash")):
            return "link-deleted", "medium"
        if any(w in low for w in ("create", "add", "new", "save")):
            return "link-created", "low"
        if any(w in low for w in ("archive",)):
            return "link-archived", "low"
        if any(w in low for w in ("favorite", "star")):
            return "link-favorited", "low"
        if any(w in low for w in ("pin",)):
            return "link-pinned", "low"
        if any(w in low for w in ("update", "edit", "change", "move")):
            return "link-updated", "low"
        return "link-event", "medium"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "linkwarden", "event": "unknown", "severity": "medium",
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
    for key in ("data", "payload", "link", "collection", "tag", "user", "bookmark"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    link = payload.get("link") if isinstance(payload.get("link"), dict) else {}
    if not link and category.lower().startswith(("link", "bookmark", "url")):
        link = data
    collection_raw = payload.get("collection") or data.get("collection")
    collection = collection_raw if isinstance(collection_raw, dict) else {}
    collection_name = _text(
        collection.get("name") or payload.get("collection_name") or payload.get("collectionName")
        or data.get("collection_name") or (str(collection_raw) if isinstance(collection_raw, str) and collection_raw else "") or "",
        100,
    )
    title = _text(
        link.get("title") or link.get("name") or data.get("title") or data.get("name")
        or payload.get("title") or payload.get("name") or "",
        140,
    )
    url = _text(link.get("url") or link.get("originalUrl") or payload.get("url") or data.get("url") or "", 200)
    ident = _text(link.get("id") or payload.get("id") or data.get("id") or "", 60)
    actor = _text(payload.get("user") or payload.get("owner") or payload.get("actor") or payload.get("username") or "", 80)
    if not actor and isinstance(payload.get("user"), dict):
        actor = _text(payload["user"].get("name") or payload["user"].get("username") or "", 80)
    tags = data.get("tags") or payload.get("tags") or []
    if isinstance(tags, list):
        tag_txt = ",".join(_text(t if isinstance(t, str) else (t.get("name") if isinstance(t, dict) else t), 30) for t in tags[:6])
    else:
        tag_txt = _text(tags, 80)
    error_txt = _text(payload.get("error") or payload.get("message") or data.get("error") or data.get("message") or "", 140)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = title or url or ident or _text(payload.get("name") or "", 80) or "item"
    if family == "link":
        title_out = f"Linkwarden link {verb}: {label}"
        project = collection_name or label
    elif family == "collection":
        title_out = f"Linkwarden collection {verb}: {label}"
        project = label
    elif family == "tag":
        title_out = f"Linkwarden tag {verb}: {label}"
        project = label
    elif family == "share":
        title_out = f"Linkwarden share {verb}: {label}"
        project = collection_name or label
    elif event == "login-failed":
        title_out = f"Linkwarden login failed: {actor or 'unknown user'}"
        project = actor or "Linkwarden auth"
    elif event == "login-success":
        title_out = f"Linkwarden login: {actor or 'unknown user'}"
        project = actor or "Linkwarden auth"
    elif family == "user":
        title_out = f"Linkwarden user {verb}: {actor or label}"
        project = actor or label
    else:
        title_out = f"Linkwarden {verb}: {label}"
        project = collection_name or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if ident:
        bits.append(f"id={ident}")
    if url:
        bits.append(f"url={url}")
    if collection_name:
        bits.append(f"collection={collection_name}")
    if tag_txt:
        bits.append(f"tags={tag_txt}")
    if actor:
        bits.append(f"user={actor}")
    if error_txt:
        bits.append(f"error={error_txt}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "linkwarden",
        "event": event,
        "severity": severity,
        "title": title_out[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": url,
    }
