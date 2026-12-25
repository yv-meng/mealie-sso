"""Homarr 适配器：/api/health 健康检查 + 看板/应用/集成/用户/登录/系统 webhook 事件归一化。"""

import re

name = "homarr"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/api/health" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
    if "board" in low:
        if any(w in low for w in ("delete", "remove")):
            return "board-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "board-created", "low"
        if any(w in low for w in ("update", "edit", "rename", "change")):
            return "board-updated", "low"
        return "board-event", "medium"
    if "integration" in low or "connector" in low:
        if any(w in low for w in ("delete", "remove")):
            return "integration-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "integration-created", "low"
        if any(w in low for w in ("update", "edit", "change")):
            return "integration-updated", "low"
        return "integration-event", "medium"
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
    if "system" in low or "service" in low or "health" in low:
        if any(w in low for w in ("fail", "error", "down", "offline", "unreachable")):
            return "system-down", "high"
        if any(w in low for w in ("up", "ok", "healthy", "online", "recover")):
            return "system-up", "low"
        return "system-event", "medium"
    if "app" in low or "tile" in low or "widget" in low or "bookmark" in low:
        if any(w in low for w in ("fail", "error")):
            return "app-error", "high"
        if any(w in low for w in ("delete", "remove")):
            return "app-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "app-created", "low"
        if any(w in low for w in ("update", "edit", "modify", "move", "change")):
            return "app-updated", "low"
        return "app-event", "medium"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "homarr", "event": "unknown", "severity": "medium",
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
    for key in ("data", "payload", "app", "board", "integration", "user"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    app = payload.get("app") if isinstance(payload.get("app"), dict) else {}
    board_raw = payload.get("board") or data.get("board")
    board = board_raw if isinstance(board_raw, dict) else {}
    integration = payload.get("integration") if isinstance(payload.get("integration"), dict) else {}
    if not app and category.lower().startswith(("app", "tile", "widget", "bookmark")):
        app = data

    app_name = _text(app.get("name") or app.get("title") or data.get("app_name") or payload.get("app_name") or "", 100)
    app_url = _text(app.get("url") or app.get("href") or data.get("url") or payload.get("url") or "", 200)
    app_id = _text(app.get("id") or payload.get("id") or data.get("id") or "", 60)
    board_name = _text(
        board.get("name") or board.get("title")
        or (str(board_raw) if isinstance(board_raw, str) and board_raw else "")
        or payload.get("board_name") or data.get("board_name") or "",
        100,
    )
    integration_name = _text(integration.get("name") or payload.get("integration_name") or data.get("name") or "", 100)
    actor = _text(payload.get("user") or payload.get("actor") or payload.get("username") or payload.get("owner") or "", 80)
    if not actor and isinstance(payload.get("user"), dict):
        actor = _text(payload["user"].get("name") or payload["user"].get("username") or payload["user"].get("email") or "", 80)
    error_txt = _text(payload.get("error") or payload.get("message") or data.get("error") or data.get("message") or "", 140)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = app_name or board_name or integration_name or app_id or _text(payload.get("name") or "", 80) or "item"
    if family == "app":
        title_out = f"Homarr app {verb}: {label}"
        project = board_name or label
    elif family == "board":
        title_out = f"Homarr board {verb}: {label}"
        project = label
    elif family == "integration":
        title_out = f"Homarr integration {verb}: {label}"
        project = label
    elif event == "login-failed":
        title_out = f"Homarr login failed: {actor or 'unknown user'}"
        project = actor or "Homarr auth"
    elif event == "login-success":
        title_out = f"Homarr login: {actor or 'unknown user'}"
        project = actor or "Homarr auth"
    elif family == "user":
        title_out = f"Homarr user {verb}: {actor or label}"
        project = actor or label
    elif family == "system":
        title_out = f"Homarr system {verb}: {label}"
        project = board_name or label
    else:
        title_out = f"Homarr {verb}: {label}"
        project = board_name or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if app_id:
        bits.append(f"id={app_id}")
    if board_name:
        bits.append(f"board={board_name}")
    if app_url:
        bits.append(f"url={app_url}")
    if integration_name and integration_name != label:
        bits.append(f"integration={integration_name}")
    if actor:
        bits.append(f"user={actor}")
    if error_txt:
        bits.append(f"error={error_txt}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "homarr",
        "event": event,
        "severity": severity,
        "title": title_out[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": app_url,
    }
