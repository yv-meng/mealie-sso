"""WatchYourLAN 适配器：/api/ 健康检查 + 主机/端口/扫描/用户/登录 webhook 事件归一化。"""

import re

name = "watchyourlan"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/api/" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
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
    if "port" in low:
        if any(w in low for w in ("close", "closed", "remove", "down", "drop")):
            return "port-closed", "medium"
        if any(w in low for w in ("open", "opened", "new", "detect")):
            return "port-opened", "medium"
        return "port-event", "medium"
    if "scan" in low or "discovery" in low:
        if any(w in low for w in ("fail", "error")):
            return "scan-failed", "high"
        if any(w in low for w in ("start", "begin")):
            return "scan-started", "low"
        return "scan-completed", "low"
    if "host" in low or "device" in low or "ip" in low or "mac" in low:
        if any(w in low for w in ("fail", "error")):
            return "host-error", "high"
        if any(w in low for w in ("offline", "down", "disconnect", "lost")):
            return "host-offline", "high"
        if any(w in low for w in ("online", "up", "connect", "reachable")):
            return "host-online", "low"
        if any(w in low for w in ("discover", "new", "create", "add", "found")):
            return "host-discovered", "low"
        if any(w in low for w in ("delete", "remove")):
            return "host-deleted", "high"
        if any(w in low for w in ("update", "edit", "rename", "change")):
            return "host-updated", "low"
        return "host-event", "medium"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "watchyourlan", "event": "unknown", "severity": "medium",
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
    for key in ("data", "payload", "host", "device"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    host = payload.get("host") if isinstance(payload.get("host"), dict) else {}
    if not host and category.lower().startswith(("host", "device")):
        host = data

    host_name = _text(
        host.get("name") or host.get("hostname") or data.get("hostname") or data.get("name")
        or payload.get("hostname") or payload.get("hostname_name") or payload.get("name") or "",
        100,
    )
    ip = _text(host.get("ip") or host.get("ip_address") or data.get("ip") or data.get("ip_address")
               or payload.get("ip") or payload.get("ip_address") or "", 60)
    mac = _text(host.get("mac") or host.get("mac_address") or data.get("mac") or payload.get("mac") or "", 60)
    vendor = _text(host.get("vendor") or data.get("vendor") or payload.get("vendor") or "", 80)
    ident = _text(host.get("id") or host.get("host_id") or data.get("id") or payload.get("id") or "", 60)
    port = payload.get("port") or host.get("port") or data.get("port") or ""
    protocol = _text(payload.get("protocol") or data.get("protocol") or "", 20)
    actor = _text(payload.get("user") or payload.get("actor") or payload.get("username") or data.get("user") or "", 80)
    error_txt = _text(payload.get("error") or payload.get("message") or data.get("error") or data.get("message") or "", 140)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = host_name or ip or mac or ident or _text(payload.get("name") or "", 80) or "host"
    if family == "host":
        title_out = f"WatchYourLAN host {verb}: {label}"
        project = ip or label
    elif family == "port":
        title_out = f"WatchYourLAN port {verb}: {port} on {label}" if port != "" else f"WatchYourLAN port {verb}: {label}"
        project = ip or label
    elif family == "scan":
        title_out = f"WatchYourLAN scan {verb}: {label if label != 'host' else 'network scan'}"
        project = "network scan"
    elif event == "login-failed":
        title_out = f"WatchYourLAN login failed: {actor or 'unknown user'}"
        project = actor or "WatchYourLAN auth"
    elif event == "login-success":
        title_out = f"WatchYourLAN login: {actor or 'unknown user'}"
        project = actor or "WatchYourLAN auth"
    elif family == "user":
        title_out = f"WatchYourLAN user {verb}: {actor or label}"
        project = actor or label
    else:
        title_out = f"WatchYourLAN {verb}: {label}"
        project = ip or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if host_name:
        bits.append(f"host={host_name}")
    if ip:
        bits.append(f"ip={ip}")
    if mac:
        bits.append(f"mac={mac}")
    if vendor:
        bits.append(f"vendor={vendor}")
    if port != "":
        bits.append(f"port={port}" + (f"/{protocol}" if protocol else ""))
    if ident:
        bits.append(f"id={ident}")
    if actor:
        bits.append(f"user={actor}")
    if error_txt:
        bits.append(f"error={error_txt}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "watchyourlan",
        "event": event,
        "severity": severity,
        "title": title_out[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": "",
    }
