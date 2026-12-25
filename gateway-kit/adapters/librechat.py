"""LibreChat 适配器：/api/health 健康检查 + 消息/会话/用户/登录/agent webhook 事件归一化。"""

import re

name = "librechat"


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
    if "conversation" in low or "thread" in low or "chat" in low:
        if any(w in low for w in ("delete", "remove", "archive")):
            return "conversation-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "conversation-created", "low"
        if any(w in low for w in ("update", "edit", "rename", "change")):
            return "conversation-updated", "low"
        return "conversation-event", "medium"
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
    if "agent" in low or "tool" in low or "assistant" in low:
        if any(w in low for w in ("fail", "error")):
            return "agent-error", "high"
        if any(w in low for w in ("delete", "remove")):
            return "agent-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "agent-created", "low"
        return "agent-updated", "low"
    if "message" in low or "chat" in low or "prompt" in low or "completion" in low:
        if any(w in low for w in ("fail", "error", "timeout", "reject")):
            return "message-error", "high"
        if any(w in low for w in ("delete", "remove", "purge")):
            return "message-deleted", "medium"
        if any(w in low for w in ("create", "add", "new", "send", "complete")):
            return "message-created", "low"
        if any(w in low for w in ("update", "edit", "change")):
            return "message-updated", "low"
        return "message-event", "medium"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "librechat", "event": "unknown", "severity": "medium",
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
    for key in ("data", "payload", "message", "conversation", "agent", "user"):
        val = payload.get(key)
        if isinstance(val, dict):
            data = val
            break
    if not data:
        data = payload
    msg = payload.get("message") if isinstance(payload.get("message"), dict) else {}
    if not msg and category.lower().startswith(("message", "prompt", "completion")):
        msg = data
    conv = payload.get("conversation") if isinstance(payload.get("conversation"), dict) else {}
    conv_raw = payload.get("conversation") or data.get("conversation")
    conv_title = _text(
        conv.get("title") or conv.get("name")
        or (str(conv_raw) if isinstance(conv_raw, str) and conv_raw else "")
        or payload.get("conversation_title") or data.get("conversation_title") or "",
        120,
    )
    conv_id = _text(
        msg.get("conversationId") or msg.get("conversation_id") or conv.get("id") or conv.get("conversationId")
        or payload.get("conversationId") or payload.get("conversation_id") or data.get("conversationId") or "",
        80,
    )
    text = _text(msg.get("text") or msg.get("content") or msg.get("title") or data.get("text") or data.get("content") or data.get("title") or payload.get("text") or payload.get("message_text") or "", 140)
    ident = _text(msg.get("id") or payload.get("id") or data.get("id") or "", 60)
    model = _text(payload.get("model") or msg.get("model") or data.get("model") or "", 80)
    actor = _text(
        payload.get("user") or payload.get("actor") or payload.get("username") or payload.get("owner")
        or msg.get("user") or data.get("user") or data.get("username") or "",
        80,
    )
    if not actor and isinstance(payload.get("user"), dict):
        actor = _text(payload["user"].get("name") or payload["user"].get("username") or payload["user"].get("email") or "", 80)
    agent_raw = payload.get("agent")
    if isinstance(agent_raw, dict):
        agent_name = _text(agent_raw.get("name") or "", 80)
    elif isinstance(agent_raw, str) and agent_raw:
        agent_name = _text(agent_raw, 80)
    else:
        agent_name = _text(data.get("name") if category.lower().startswith("agent") else (data.get("agent") or data.get("agent_name") or ""), 80)
    error_txt = _text(payload.get("error") or payload.get("message") or data.get("error") or "", 140)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = conv_title or text or agent_name or ident or _text(payload.get("name") or "", 80) or "item"
    if family == "message":
        title_out = f"LibreChat message {verb}: {label}"
        project = conv_title or model or label
    elif family == "conversation":
        title_out = f"LibreChat conversation {verb}: {label}"
        project = label
    elif family == "agent":
        title_out = f"LibreChat agent {verb}: {label}"
        project = agent_name or label
    elif event == "login-failed":
        title_out = f"LibreChat login failed: {actor or 'unknown user'}"
        project = actor or "LibreChat auth"
    elif event == "login-success":
        title_out = f"LibreChat login: {actor or 'unknown user'}"
        project = actor or "LibreChat auth"
    elif family == "user":
        title_out = f"LibreChat user {verb}: {actor or label}"
        project = actor or label
    else:
        title_out = f"LibreChat {verb}: {label}"
        project = conv_title or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if ident:
        bits.append(f"id={ident}")
    if conv_id:
        bits.append(f"conversation={conv_id}")
    if conv_title:
        bits.append(f"title={conv_title}")
    if model:
        bits.append(f"model={model}")
    if text and text != label:
        bits.append(f"text={text}")
    if actor:
        bits.append(f"user={actor}")
    if error_txt:
        bits.append(f"error={error_txt}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "librechat",
        "event": event,
        "severity": severity,
        "title": title_out[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": "",
    }
