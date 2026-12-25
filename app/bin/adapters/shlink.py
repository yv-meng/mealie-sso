"""Shlink 适配器：/rest/health 健康检查 + 短链/访问/标签/域名/用户/登录 webhook 事件归一化。"""

import re

name = "shlink"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/rest/health" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
    if "visit" in low or "click" in low:
        return "short-url-visited", "low"
    if "tag" in low:
        if any(w in low for w in ("delete", "remove")):
            return "tag-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "tag-created", "low"
        return "tag-updated", "low"
    if "domain" in low:
        if any(w in low for w in ("delete", "remove")):
            return "domain-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "domain-created", "medium"
        return "domain-updated", "low"
    if "login" in low or "auth" in low:
        if any(w in low for w in ("fail", "invalid", "denied", "lock")):
            return "login-failed", "high"
        return "login-success", "low"
    if "api" in low and ("key" in low or "token" in low):
        if any(w in low for w in ("delete", "revoke", "remove")):
            return "api-key-deleted", "medium"
        return "api-key-created", "medium"
    if "user" in low or "account" in low:
        if any(w in low for w in ("delete", "remove", "disable")):
            return "user-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "user-created", "medium"
        return "user-updated", "medium"
    if "short" in low or "url" in low or "link" in low or "slug" in low:
        if any(w in low for w in ("fail", "error")):
            return "short-url-error", "high"
        if any(w in low for w in ("delete", "remove")):
            return "short-url-deleted", "medium"
        if any(w in low for w in ("create", "add", "new", "shorten")):
            return "short-url-created", "low"
        if any(w in low for w in ("update", "edit", "change")):
            return "short-url-updated", "low"
        return "short-url-event", "medium"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "shlink", "event": "unknown", "severity": "medium",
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
    for key in ("data", "payload", "shortUrl", "short_url", "visit", "tag", "domain", "user"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    short = payload.get("shortUrl") if isinstance(payload.get("shortUrl"), dict) else {}
    if not short and isinstance(payload.get("short_url"), dict):
        short = payload["short_url"]
    if not short and category.lower().startswith(("short", "url", "link")):
        short = data
    visit = payload.get("visit") if isinstance(payload.get("visit"), dict) else {}

    short_code = _text(
        short.get("shortCode") or short.get("short_code") or short.get("slug")
        or payload.get("shortCode") or payload.get("short_code") or payload.get("slug")
        or data.get("shortCode") or data.get("slug") or "",
        80,
    )
    long_url = _text(
        short.get("longUrl") or short.get("long_url") or payload.get("longUrl")
        or payload.get("long_url") or payload.get("url") or payload.get("target")
        or data.get("longUrl") or data.get("url") or "",
        220,
    )
    ident = _text(short.get("id") or payload.get("id") or data.get("id") or "", 60)
    visits = short.get("visits") if "visits" in short else payload.get("visits", data.get("visits"))
    if visits is None and visit:
        visits = visits
    city = _text(visit.get("city") or payload.get("city") or data.get("city") or "", 60)
    country = _text(visit.get("country") or payload.get("country") or data.get("country") or "", 60)
    referer = _text(visit.get("referer") or payload.get("referer") or data.get("referer") or "", 120)
    actor = _text(
        payload.get("user") or payload.get("actor") or payload.get("username")
        or data.get("user") or data.get("username") or "",
        80,
    )
    if not actor and isinstance(payload.get("user"), dict):
        actor = _text(payload["user"].get("username") or payload["user"].get("name") or payload["user"].get("email") or "", 80)
    name = _text(payload.get("name") or data.get("name") or data.get("tag") or data.get("domain") or "", 100)
    error_txt = _text(payload.get("error") or payload.get("message") or data.get("error") or data.get("message") or "", 140)

    event, severity = _classify(category, action, raw)
    if event.startswith("short-url-"):
        family, verb = "short-url", event[len("short-url-"):]
    else:
        family, _, verb = event.partition("-")
    label = short_code or name or long_url or ident or _text(payload.get("name") or "", 80) or "item"
    if event == "short-url-visited":
        title = f"Shlink short URL visited: {short_code or label}"
        project = short_code or label
    elif family == "short-url":
        title = f"Shlink short URL {verb}: {label}"
        project = short_code or label
    elif family == "tag":
        title = f"Shlink tag {verb}: {label}"
        project = label
    elif family == "domain":
        title = f"Shlink domain {verb}: {label}"
        project = label
    elif event == "login-failed":
        title = f"Shlink login failed: {actor or 'unknown user'}"
        project = actor or "Shlink auth"
    elif event == "login-success":
        title = f"Shlink login: {actor or 'unknown user'}"
        project = actor or "Shlink auth"
    elif family in ("user", "api-key"):
        title = f"Shlink {family} {verb}: {actor or label}"
        project = actor or label
    else:
        title = f"Shlink {verb}: {label}"
        project = short_code or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if short_code:
        bits.append(f"shortCode={short_code}")
    if long_url:
        bits.append(f"longUrl={long_url}")
    if ident:
        bits.append(f"id={ident}")
    if visits is not None:
        bits.append(f"visits={visits}")
    if city or country:
        bits.append("geo=" + "/".join(x for x in (city, country) if x))
    if referer:
        bits.append(f"referer={referer}")
    if actor:
        bits.append(f"user={actor}")
    if error_txt:
        bits.append(f"error={error_txt}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "shlink",
        "event": event,
        "severity": severity,
        "title": title[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": long_url,
    }
