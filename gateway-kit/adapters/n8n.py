"""n8n 适配器：/healthz 健康检查 + 工作流执行事件（success/error 等）归一化。"""

import re

name = "n8n"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/healthz" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "n8n", "event": "unknown", "severity": "medium",
                "title": str(payload)[:120], "body": "", "project": "", "actor": "", "url": ""}

    workflow = payload.get("workflow") if isinstance(payload.get("workflow"), dict) else {}
    execution = payload.get("execution") if isinstance(payload.get("execution"), dict) else {}

    wf_name = _text(workflow.get("name") or payload.get("workflowName") or "", 100)
    wf_id = _text(workflow.get("id") or payload.get("workflowId") or "", 80)
    project = wf_name or wf_id
    url = _text(payload.get("url") or "", 200)

    if execution or payload.get("executionId") or payload.get("executionStatus"):
        status = _text(execution.get("status") or payload.get("executionStatus") or "finished", 40).lower()
        exec_id = _text(execution.get("id") or payload.get("executionId") or "", 80)
        mode = _text(execution.get("mode") or payload.get("mode") or "", 40)
        if status in ("error", "crashed", "failed", "failure"):
            event, severity = "execution-error", "high"
        elif status in ("success", "succeeded", "finished"):
            event, severity = "execution-success", "low"
        elif status in ("waiting", "running", "new"):
            event, severity = f"execution-{status}", "low"
        else:
            event, severity = f"execution-{status}", "medium"
        title = f"Workflow execution {status}: {wf_name or wf_id or 'n8n workflow'}"
        body = _text(
            " | ".join(v for v in (
                f"execution={exec_id}" if exec_id else "",
                f"mode={mode}" if mode else "",
                _text(payload.get("message") or execution.get("error") or "", 160),
            ) if v),
            220,
        )
        actor = _text(execution.get("startedBy") or payload.get("user") or "", 80)
    else:
        raw_event = _text(payload.get("event") or payload.get("type") or "workflow-event", 80)
        event = raw_event.strip().lower().replace(".", "-").replace("_", "-").replace(" ", "-")
        severity = "medium" if not any(w in event for w in ("delete", "disable", "error", "fail")) else "high"
        title = f"n8n {raw_event}: {wf_name or wf_id or 'workflow'}"
        body = _text(payload.get("message") or payload.get("body") or "", 220)
        actor = _text(payload.get("user") or payload.get("actor") or "", 80)

    return {
        "source": "n8n",
        "event": event,
        "severity": severity,
        "title": title[:160],
        "body": body,
        "project": project,
        "actor": actor,
        "url": url,
    }
