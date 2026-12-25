"""ToolJet 适配器：/api/health 健康检查 + 工作流执行/应用事件归一化。"""

import re

name = "tooljet"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/api/health" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


STATUS_MAP = {
    "error": ("execution-error", "high"), "failed": ("execution-error", "high"),
    "failure": ("execution-error", "high"), "crashed": ("execution-error", "high"),
    "success": ("execution-success", "low"), "succeeded": ("execution-success", "low"),
    "completed": ("execution-success", "low"), "running": ("execution-running", "low"),
    "queued": ("execution-queued", "low"),
}


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "tooljet", "event": "unknown", "severity": "medium",
                "title": str(payload)[:120], "body": "", "project": "", "actor": "", "url": ""}

    workflow = payload.get("workflow") if isinstance(payload.get("workflow"), dict) else {}
    execution = payload.get("execution") if isinstance(payload.get("execution"), dict) else (
        payload.get("run") if isinstance(payload.get("run"), dict) else {})
    label = _text(
        payload.get("workflowName") or workflow.get("name") or payload.get("appName")
        or payload.get("app") or payload.get("workflowId") or workflow.get("id") or "", 100)
    project = _text(payload.get("workflowId") or workflow.get("id") or payload.get("appId") or label, 100)
    actor = _text(execution.get("triggeredBy") or payload.get("user") or payload.get("actor") or "", 80)

    status = _text(execution.get("status") if execution else payload.get("status"), 40).lower()
    if status:
        event, severity = STATUS_MAP.get(status, (f"execution-{status.replace('.', '-')}", "medium"))
        run_id = _text(execution.get("id") or payload.get("runId") or payload.get("executionId") or "", 80)
        trigger = _text(execution.get("trigger") or execution.get("mode") or payload.get("trigger") or "", 40)
        error = _text(execution.get("error") or payload.get("error") or payload.get("message") or "", 160)
        body = _text(" | ".join(v for v in (
            f"run={run_id}" if run_id else "", f"trigger={trigger}" if trigger else "", error) if v), 220)
        title = f"ToolJet workflow execution {status}: {label or 'workflow'}"
    else:
        raw = _text(payload.get("event") or payload.get("type") or "tooljet-event", 60)
        event = raw.strip().lower().replace(".", "-").replace("_", "-").replace(" ", "-")
        severity = "high" if any(w in event for w in ("delete", "error", "fail", "unpublish")) else "medium"
        title = f"ToolJet {raw}: {label or project or 'workspace'}"
        body = _text(payload.get("message") or payload.get("body") or payload.get("description") or "", 220)

    return {
        "source": "tooljet",
        "event": event,
        "severity": severity,
        "title": title[:160],
        "body": body,
        "project": project,
        "actor": actor,
        "url": _text(payload.get("url"), 200),
    }
