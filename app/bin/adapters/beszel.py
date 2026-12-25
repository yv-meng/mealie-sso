"""Beszel 适配器：/api/health 健康检查 + 告警/系统/容器/备份/用户 webhook 事件归一化。"""

import re

name = "beszel"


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
    if "alert" in low:
        if any(w in low for w in ("resolve", "recover", "clear", "end")):
            return "alert-resolved", "low"
        if any(w in low for w in ("trigger", "fire", "raise", "active", "down", "alert")):
            return "alert-triggered", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "alert-created", "medium"
        if any(w in low for w in ("update", "edit", "change")):
            return "alert-updated", "low"
        return "alert-event", "medium"
    if "container" in low:
        if any(w in low for w in ("unhealthy", "unhealth")):
            return "container-unhealthy", "high"
        if any(w in low for w in ("die", "oom", "kill", "crash", "exit")):
            return "container-died", "high"
        if any(w in low for w in ("stop", "down")):
            return "container-stopped", "medium"
        if any(w in low for w in ("start", "run", "up", "healthy", "restart")):
            return "container-started", "low"
        return "container-event", "medium"
    if "backup" in low:
        if any(w in low for w in ("fail", "error", "abort")):
            return "backup-failed", "high"
        if any(w in low for w in ("complete", "success", "done", "finish")):
            return "backup-completed", "low"
        return "backup-event", "medium"
    if "system" in low or "host" in low or "agent" in low:
        if any(w in low for w in ("fail", "error")):
            return "system-error", "high"
        if any(w in low for w in ("down", "offline", "unreachable", "lost", "disconnect")):
            return "system-down", "high"
        if any(w in low for w in ("up", "online", "connect", "recover", "reachable")):
            return "system-up", "low"
        return "system-event", "medium"
    if "login" in low or "auth" in low:
        if any(w in low for w in ("fail", "invalid", "denied")):
            return "login-failed", "high"
        return "login-success", "low"
    if "user" in low or "account" in low:
        if any(w in low for w in ("delete", "remove", "disable")):
            return "user-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "user-created", "medium"
        return "user-updated", "medium"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "beszel", "event": "unknown", "severity": "medium",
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

    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    system = payload.get("system") if isinstance(payload.get("system"), dict) else (data.get("system") if isinstance(data.get("system"), dict) else {})
    alert_raw = payload.get("alert") or data.get("alert")
    alert = alert_raw if isinstance(alert_raw, dict) else {}
    container_raw = payload.get("container") or data.get("container")
    container = container_raw if isinstance(container_raw, dict) else {}
    user_raw = payload.get("user") or data.get("user")
    user = user_raw if isinstance(user_raw, dict) else {}

    system_name = _text(
        system.get("name") or system.get("host") or payload.get("system") or payload.get("systemName")
        or payload.get("system_name") or data.get("system_name") or data.get("name") or payload.get("host") or "",
        100,
    )
    if isinstance(alert_raw, str) and alert_raw.strip():
        alert_name = _text(alert_raw, 140)
    else:
        alert_name = _text(
            alert.get("name") or alert.get("title") or alert.get("rule")
            or payload.get("alert_name") or payload.get("alertName") or payload.get("rule") or data.get("alert_name") or "",
            140,
        )
    level = _text(payload.get("level") or payload.get("severity") or alert.get("level") or data.get("level") or "", 40)
    container_name = _text(
        container.get("name") or container.get("id") if isinstance(container, dict) else str(container_raw or "")
        or payload.get("container_name") or data.get("container_name") or "",
        100,
    )
    metric = _text(payload.get("metric") or alert.get("metric") or data.get("metric") or "", 80)
    value = _text(payload.get("value") or alert.get("value") or data.get("value") or "", 60)
    actor = _text(payload.get("user") or payload.get("actor") or user.get("email") or user.get("name") or data.get("user") or "", 80)
    url = _text(payload.get("url") or data.get("url") or "", 200)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = alert_name or container_name or system_name or _text(payload.get("message") or payload.get("error") or "", 100) or "event"
    if event == "alert-triggered":
        title = f"Beszel alert triggered: {label}"
        project = system_name or "Beszel alerts"
    elif event == "alert-resolved":
        title = f"Beszel alert resolved: {label}"
        project = system_name or "Beszel alerts"
    elif family == "alert":
        title = f"Beszel alert {verb}: {label}"
        project = system_name or "Beszel alerts"
    elif family == "container":
        title = f"Beszel container {verb}: {container_name or system_name or label}"
        project = system_name or "Beszel containers"
    elif family == "system":
        title = f"Beszel system {verb}: {system_name or label}"
        project = system_name or label
    elif family == "backup":
        title = f"Beszel backup {verb}: {label}"
        project = system_name or "Beszel backup"
    elif event == "login-failed":
        title = f"Beszel login failed: {actor or 'unknown user'}"
        project = "Beszel auth"
    elif event == "login-success":
        title = f"Beszel login: {actor or 'unknown user'}"
        project = "Beszel auth"
    else:
        title = f"Beszel {verb}: {label}"
        project = system_name or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if system_name:
        bits.append(f"system={system_name}")
    if alert_name:
        bits.append(f"alert={alert_name}")
    if level:
        bits.append(f"level={level}")
    if metric:
        bits.append(f"metric={metric}")
    if value != "":
        bits.append(f"value={value}")
    if container_name:
        bits.append(f"container={container_name}")
    if actor:
        bits.append(f"user={actor}")
    for extra in ("message", "error", "reason"):
        v = _text(payload.get(extra) or data.get(extra) or "", 120)
        if v:
            bits.append(f"{extra}={v}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "beszel",
        "event": event,
        "severity": severity,
        "title": title[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": url,
    }
