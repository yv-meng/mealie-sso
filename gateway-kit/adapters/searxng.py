"""SearXNG 适配器：/healthz 健康检查 + 搜索查询/引擎错误/限流/配置变更等审计事件归一化。"""

import re

name = "searxng"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/healthz" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
    if "rate" in low and ("limit" in low or "exceed" in low):
        return "rate-limit", "medium"
    if "bot" in low or "suspect" in low or "captcha" in low:
        return "bot-detected", "medium"
    if "engine" in low:
        if any(w in low for w in ("fail", "error", "timeout", "unavailable", "down")):
            return "engine-error", "high"
        return "engine-event", "medium"
    if "config" in low or "setting" in low:
        return "config-changed", "medium"
    if "admin" in low and ("login" in low or "auth" in low):
        if any(w in low for w in ("fail", "invalid", "denied")):
            return "admin-login-failed", "high"
        return "admin-login", "low"
    if "search" in low or "query" in low or cat in ("search", "query"):
        if any(w in low for w in ("fail", "error", "timeout")):
            return "search-error", "high"
        return "search-query", "low"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "searxng", "event": "unknown", "severity": "medium",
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
    for key in ("data", "payload", "search", "query", "engine"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    search = payload.get("search") if isinstance(payload.get("search"), dict) else {}
    if not search and category.lower().startswith(("search", "query")):
        search = data

    query = _text(
        search.get("query") or search.get("q") or data.get("query") or data.get("q")
        or payload.get("query") or payload.get("q") or payload.get("search_query") or "",
        140,
    )
    engines = search.get("engines") or data.get("engines") or payload.get("engines")
    if isinstance(engines, list):
        eng_txt = ",".join(_text(e if isinstance(e, str) else (e.get("name") if isinstance(e, dict) else e), 30) for e in engines[:6])
    else:
        eng_txt = _text(engines or payload.get("engine") or data.get("engine") or "", 80)
    if not eng_txt:
        eng_txt = _text(payload.get("engine") or data.get("engine") or data.get("engine_name") or "", 80)
    results = payload.get("results") if not isinstance(payload.get("results"), (dict, str)) else None
    if results is None:
        results = search.get("results") if not isinstance(search.get("results"), (dict, str)) else None
    if results is None:
        results = data.get("results") if not isinstance(data.get("results"), (dict, str)) else None
    ms = payload.get("ms") or payload.get("latency_ms") or payload.get("elapsed_ms") or search.get("ms") or ""
    client_ip = _text(payload.get("client_ip") or payload.get("ip") or data.get("client_ip") or data.get("ip") or payload.get("remote_addr") or "", 60)
    actor = _text(payload.get("user") or payload.get("username") or payload.get("actor") or data.get("user") or "", 80)
    url = _text(payload.get("url") or search.get("url") or data.get("url") or "", 200)
    category_name = _text(payload.get("category") or search.get("category") or data.get("category") or "", 60)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = query or eng_txt or _text(payload.get("message") or payload.get("error") or "", 100) or "search"
    if event == "search-query":
        title = f"SearXNG search: {label}"
        project = category_name or eng_txt or "SearXNG search"
    elif family == "engine":
        title = f"SearXNG engine {verb}: {eng_txt or label}"
        project = eng_txt or label
    elif event == "rate-limit":
        title = f"SearXNG rate limit: {client_ip or label}"
        project = client_ip or "SearXNG security"
    elif event == "bot-detected":
        title = f"SearXNG bot detected: {client_ip or label}"
        project = client_ip or "SearXNG security"
    elif family == "config":
        title = f"SearXNG config {verb}: {label}"
        project = "SearXNG settings"
    elif event == "admin-login-failed":
        title = f"SearXNG admin login failed: {actor or client_ip or 'unknown'}"
        project = "SearXNG admin"
    elif event == "admin-login":
        title = f"SearXNG admin login: {actor or 'admin'}"
        project = "SearXNG admin"
    else:
        title = f"SearXNG {verb}: {label}"
        project = category_name or eng_txt or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if eng_txt:
        bits.append(f"engines={eng_txt}")
    if results is not None:
        bits.append(f"results={results}")
    if ms != "":
        bits.append(f"ms={ms}")
    if client_ip:
        bits.append(f"ip={client_ip}")
    if actor:
        bits.append(f"user={actor}")
    for extra in ("message", "error", "reason", "reason_detail"):
        v = _text(payload.get(extra) or data.get(extra) or "", 120)
        if v:
            bits.append(f"{extra}={v}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "searxng",
        "event": event,
        "severity": severity,
        "title": title[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": url,
    }
