"""Grist 适配器：/status 健康检查 + 文档记录变更事件（add/update/remove）归一化。"""

import re

name = "grist"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/status" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


ACTIONS = {"add": ("record-add", "low"), "update": ("record-update", "low"),
           "remove": ("record-remove", "high"), "delete": ("record-remove", "high")}


def parse_event(payload: dict) -> dict:
    # Grist webhook 实际投递体为批量行记录数组（batch.map(e => e.payload)）
    if isinstance(payload, list):
        rows = [p for p in payload if isinstance(p, dict)]
        if not rows:
            return {"source": "grist", "event": "unknown", "severity": "medium",
                    "title": "Grist webhook (empty batch)", "body": "", "project": "", "actor": "", "url": ""}
        first = rows[0]
        row_id = _text(first.get("id") or first.get("rowId") or "", 40)
        fields = [k for k in list(first.keys())[:6] if k != "id"]
        body = _text("; ".join(f"{k}={_text(first.get(k), 60)}" for k in fields), 220)
        title = f"Grist records changed: table {_text(first.get('tableId') or '', 40) or 'row'} x{len(rows)}" + (f" (#{row_id})" if row_id else "")
        return {"source": "grist", "event": "record-update", "severity": "low", "title": title[:160],
                "body": body, "project": _text(first.get("tableId") or "", 80), "actor": "", "url": ""}

    if not isinstance(payload, dict):
        return {"source": "grist", "event": "unknown", "severity": "medium",
                "title": str(payload)[:120], "body": "", "project": "", "actor": "", "url": ""}

    raw = _text(payload.get("eventType") or payload.get("event") or payload.get("type") or "update", 40).lower()
    event, severity = ACTIONS.get(raw, (f"grist-{raw.replace('.', '-')}", "medium"))
    table = _text(payload.get("tableId") or payload.get("table") or "", 80)
    inner = payload.get("payload") if isinstance(payload.get("payload"), dict) else {}
    row_id = _text(payload.get("rowId") or inner.get("id") or payload.get("id") or "", 40)
    fields = payload.get("fields") if isinstance(payload.get("fields"), dict) else (
        inner.get("fields") if isinstance(inner.get("fields"), dict) else {})
    body = _text("; ".join(f"{k}={_text(v, 60)}" for k, v in list(fields.items())[:6]), 220)
    title = f"Grist {raw}" + (f": {table}" if table else "") + (f" #{row_id}" if row_id else "")
    actor = _text(payload.get("user") or payload.get("actor") or payload.get("userId") or "", 80)
    return {
        "source": "grist",
        "event": event,
        "severity": severity,
        "title": title[:160],
        "body": body,
        "project": table,
        "actor": actor,
        "url": _text(payload.get("url"), 200),
    }
