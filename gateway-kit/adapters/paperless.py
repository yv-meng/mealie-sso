"""Paperless-ngx 适配器：/api/health/ 健康检查 + 文档/标签/通信方/任务/分享/邮件 webhook 事件归一化。"""

import re

name = "paperless"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/api/health/" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
    if "fail" in low or "error" in low:
        if "mail" in low or "email" in low:
            return "mail-failed", "high"
        if "task" in low or "consume" in low:
            return "task-failed", "high"
        return "task-failed", "high"
    if "tag" in low:
        if any(w in low for w in ("delete", "remove")):
            return "tag-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "tag-created", "low"
        return "tag-updated", "low"
    if "correspondent" in low:
        if any(w in low for w in ("delete", "remove")):
            return "correspondent-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "correspondent-created", "medium"
        return "correspondent-updated", "low"
    if "document type" in low or "document_type" in low or "documenttype" in low:
        if any(w in low for w in ("delete", "remove")):
            return "document-type-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "document-type-created", "low"
        return "document-type-updated", "low"
    if "storage path" in low or "storage_path" in low or "storagepath" in low:
        return "storage-path-updated", "low"
    if "mail" in low or "email" in low or "imap" in low:
        if any(w in low for w in ("fail", "error")):
            return "mail-failed", "high"
        return "mail-processed", "low"
    if "share" in low:
        if any(w in low for w in ("delete", "remove", "revoke", "expire")):
            return "share-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "share-created", "medium"
        return "share-updated", "medium"
    if "user" in low or "account" in low or "login" in low:
        if "login" in low:
            return ("login-failed", "high") if any(w in low for w in ("fail", "invalid", "denied")) else ("login-success", "low")
        if any(w in low for w in ("delete", "remove", "disable")):
            return "user-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "user-created", "medium"
        return "user-updated", "medium"
    if "document" in low or "doc" in low:
        if any(w in low for w in ("delete", "trash", "remove")):
            return "document-deleted", "high"
        if "consume" in low or "import" in low:
            return "document-consumed", "low"
        if any(w in low for w in ("upload", "added", "create", "new")):
            return "document-added", "low"
        if any(w in low for w in ("update", "edit", "change", "rename", "tag")):
            return "document-updated", "low"
        if any(w in low for w in ("share", "link")):
            return "document-shared", "medium"
        if any(w in low for w in ("download", "view", "read")):
            return "document-accessed", "low"
        return "document-event", "medium"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "paperless", "event": "unknown", "severity": "medium",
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

    doc = {}
    for key in ("document", "data", "payload", "doc"):
        val = payload.get(key)
        if isinstance(val, dict):
            doc = val
            break
    if not doc:
        doc = payload

    title = _text(
        doc.get("title") or doc.get("documentTitle") or doc.get("name")
        or payload.get("title") or payload.get("documentTitle") or payload.get("name") or "",
        140,
    )
    filename = _text(doc.get("original_filename") or doc.get("originalFileName") or doc.get("filename") or payload.get("filename") or "", 120)
    ident = _text(doc.get("id") or payload.get("id") or payload.get("documentId") or payload.get("document_id") or "", 60)
    owner = _text(
        payload.get("owner") or payload.get("user") or payload.get("actor") or payload.get("username")
        or doc.get("owner") or doc.get("user") or "",
        80,
    )
    correspondent = _text(payload.get("correspondent") or doc.get("correspondent") or doc.get("correspondent_name") or "", 100)
    tags = doc.get("tags") or payload.get("tags") or []
    if isinstance(tags, list):
        tag_txt = ",".join(_text(t if isinstance(t, str) else (t.get("name") if isinstance(t, dict) else t), 30) for t in tags[:6])
    else:
        tag_txt = _text(tags, 80)
    url = _text(payload.get("url") or doc.get("url") or "", 200)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    label = title or filename or ident or "document"
    if family == "document":
        title_out = f"Paperless document {verb}: {label}"
        project = correspondent or label
    elif family == "task":
        title_out = f"Paperless task {verb}: {label if label != 'document' else 'consume task'}"
        project = label if label != "document" else "Paperless tasks"
    elif family in ("tag", "correspondent", "user"):
        title_out = f"Paperless {family} {verb}: {label}"
        project = label
    elif family == "document-type":
        title_out = f"Paperless document type {verb}: {label}"
        project = label
    elif family == "mail":
        title_out = f"Paperless mail {verb}: {label}"
        project = label
    elif family == "share":
        title_out = f"Paperless share {verb}: {label}"
        project = label
    elif event == "login-failed":
        title_out = f"Paperless login failed: {owner or 'unknown user'}"
        project = owner or "Paperless auth"
    elif event == "login-success":
        title_out = f"Paperless login: {owner or 'unknown user'}"
        project = owner or "Paperless auth"
    else:
        title_out = f"Paperless {verb}: {label}"
        project = label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if ident:
        bits.append(f"id={ident}")
    if filename and filename != title:
        bits.append(f"file={filename}")
    if owner:
        bits.append(f"owner={owner}")
    if correspondent:
        bits.append(f"correspondent={correspondent}")
    if tag_txt:
        bits.append(f"tags={tag_txt}")
    for extra in ("message", "error", "reason"):
        v = _text(payload.get(extra) or doc.get(extra) or "", 120)
        if v:
            bits.append(f"{extra}={v}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "paperless",
        "event": event,
        "severity": severity,
        "title": title_out[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": owner,
        "url": url,
    }
