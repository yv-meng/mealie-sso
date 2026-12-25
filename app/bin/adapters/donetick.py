"""Donetick 适配器：/api/health 健康检查 + 家务/列表/用户/登录 webhook 事件归一化。"""

import re

name = "donetick"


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
    if "list" in low or "household" in low or "group" in low:
        if any(w in low for w in ("delete", "remove")):
            return "list-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "list-created", "low"
        if any(w in low for w in ("update", "edit", "rename", "change")):
            return "list-updated", "low"
        return "list-event", "medium"
    if "login" in low or "auth" in low:
        if any(w in low for w in ("fail", "invalid", "denied", "lock")):
            return "login-failed", "high"
        return "login-success", "low"
    if "user" in low or "account" in low or "member" in low:
        if any(w in low for w in ("delete", "remove", "disable")):
            return "user-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "user-created", "medium"
        return "user-updated", "medium"
    if "chore" in low or "task" in low or "todo" in low:
        if any(w in low for w in ("fail", "error")):
            return "chore-error", "high"
        if any(w in low for w in ("overdue", "late", "missed", "expired")):
            return "chore-overdue", "high"
        if any(w in low for w in ("complete", "done", "finish", "complet")):
            return "chore-completed", "low"
        if any(w in low for w in ("assign",)):
            return "chore-assigned", "low"
        if any(w in low for w in ("reopen", "re-open", "undo")):
            return "chore-reopened", "medium"
        if any(w in low for w in ("delete", "remove")):
            return "chore-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "chore-created", "low"
        if any(w in low for w in ("update", "edit", "change", "reschedul")):
            return "chore-updated", "low"
        return "chore-event", "medium"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "donetick", "event": "unknown", "severity": "medium",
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
    for key in ("data", "payload", "chore", "task", "todo", "list", "user"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    chore = payload.get("chore") or payload.get("task") or {}
    chore = chore if isinstance(chore, dict) else {}
    if not chore and category.lower().startswith(("chore", "task", "todo")):
        chore = data
    list_raw = payload.get("list") or data.get("list") or data.get("household") or payload.get("household")
    list_name = _text(
        (list_raw.get("name") if isinstance(list_raw, dict) else str(list_raw or ""))
        or payload.get("list_name") or data.get("list_name") or "",
        100,
    )

    name = _text(
        chore.get("name") or chore.get("title") or data.get("name") or data.get("title")
        or payload.get("name") or payload.get("title") or "",
        140,
    )
    ident = _text(chore.get("id") or payload.get("id") or data.get("id") or "", 60)
    assignee = _text(
        chore.get("assignedTo") or chore.get("assigned_to") or chore.get("assignee")
        or payload.get("assignedTo") or data.get("assignee") or "",
        80,
    )
    if not assignee and isinstance(chore.get("assignee"), dict):
        assignee = _text(chore["assignee"].get("name") or chore["assignee"].get("username") or "", 80)
    due = _text(chore.get("dueDate") or chore.get("due_date") or chore.get("nextDueDate") or payload.get("dueDate") or data.get("dueDate") or "", 60)
    actor = _text(payload.get("user") or payload.get("actor") or payload.get("username") or data.get("user") or "", 80)
    if not actor and isinstance(payload.get("user"), dict):
        actor = _text(payload["user"].get("name") or payload["user"].get("username") or payload["user"].get("email") or "", 80)
    error_txt = _text(payload.get("error") or payload.get("message") or chore.get("error") or data.get("error") or "", 140)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = name or ident or list_name or _text(payload.get("name") or "", 80) or "item"
    if family == "chore":
        title_out = f"Donetick chore {verb}: {label}"
        project = list_name or label
    elif family == "list":
        title_out = f"Donetick list {verb}: {label}"
        project = list_name or label
    elif event == "login-failed":
        title_out = f"Donetick login failed: {actor or 'unknown user'}"
        project = actor or "Donetick auth"
    elif event == "login-success":
        title_out = f"Donetick login: {actor or 'unknown user'}"
        project = actor or "Donetick auth"
    elif family == "user":
        title_out = f"Donetick user {verb}: {actor or label}"
        project = actor or label
    else:
        title_out = f"Donetick {verb}: {label}"
        project = list_name or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if ident:
        bits.append(f"id={ident}")
    if list_name:
        bits.append(f"list={list_name}")
    if assignee:
        bits.append(f"assignee={assignee}")
    if due:
        bits.append(f"due={due}")
    if actor:
        bits.append(f"user={actor}")
    if error_txt:
        bits.append(f"error={error_txt}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "donetick",
        "event": event,
        "severity": severity,
        "title": title_out[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": "",
    }
