"""Mealie 适配器：/api/app/about 健康检查 + 食谱/餐单/购物清单/用户/群组/登录 webhook 事件归一化。"""

import re

name = "mealie"


def health_url(upstream: str) -> str:
    base = str(upstream or "").rstrip("/")
    return f"{base}/api/app/about" if base else ""


def _text(value, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "event"


def _classify(category: str, action: str, raw: str) -> tuple[str, str]:
    low = f"{category} {action} {raw}".lower()
    cat = (category or "").lower().strip()
    act = (action or "").lower().strip()
    if "login" in low or "auth" in low or "signin" in low:
        if any(w in low for w in ("fail", "invalid", "denied", "lock", "error")):
            return "login-failed", "high"
        return "login-success", "low"
    if "backup" in low:
        if any(w in low for w in ("fail", "error")):
            return "backup-failed", "high"
        if any(w in low for w in ("delete", "remove")):
            return "backup-deleted", "medium"
        return "backup-created", "low"
    if "shopping" in low:
        if any(w in low for w in ("fail", "error")):
            return "shopping-error", "high"
        if any(w in low for w in ("delete", "remove", "clear")):
            return "shopping-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "shopping-created", "low"
        if any(w in low for w in ("update", "edit", "change", "check", "uncheck", "complete")):
            return "shopping-updated", "low"
        return "shopping-event", "medium"
    if "mealplan" in low or "meal-plan" in low or "meal_plan" in low or "meal " in low or cat in ("mealplan", "meal"):
        if any(w in low for w in ("fail", "error")):
            return "mealplan-error", "high"
        if any(w in low for w in ("delete", "remove")):
            return "mealplan-deleted", "medium"
        if any(w in low for w in ("create", "add", "new")):
            return "mealplan-created", "low"
        if any(w in low for w in ("update", "edit", "change")):
            return "mealplan-updated", "low"
        return "mealplan-event", "medium"
    if "recipe" in low:
        if any(w in low for w in ("fail", "error")):
            return "recipe-error", "high"
        if any(w in low for w in ("delete", "remove")):
            return "recipe-deleted", "medium"
        if any(w in low for w in ("import", "scrape", "export")):
            return "recipe-imported", "low"
        if any(w in low for w in ("create", "add", "new")):
            return "recipe-created", "low"
        if any(w in low for w in ("update", "edit", "change")):
            return "recipe-updated", "low"
        return "recipe-event", "medium"
    if "group" in low or "household" in low:
        if any(w in low for w in ("delete", "remove")):
            return "group-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "group-created", "medium"
        return "group-updated", "low"
    if "user" in low or "account" in low or "member" in low:
        if any(w in low for w in ("delete", "remove", "disable")):
            return "user-deleted", "high"
        if any(w in low for w in ("create", "add", "new")):
            return "user-created", "medium"
        return "user-updated", "medium"
    if "report" in low:
        if any(w in low for w in ("fail", "error")):
            return "report-failed", "high"
        return "report-created", "low"
    if "fail" in low or "error" in low:
        return "error", "high"
    return (_slug(raw or f"{cat}-{act}"), "medium")


def _dict(payload: dict, *keys):
    for key in keys:
        val = payload.get(key)
        if isinstance(val, dict):
            return val
    return {}


def parse_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {"source": "mealie", "event": "unknown", "severity": "medium",
                "title": str(payload)[:120], "body": "", "project": "", "actor": "", "url": ""}

    category = _text(payload.get("type") or payload.get("category") or payload.get("resource") or "", 60)
    action = _text(payload.get("action") or payload.get("operation") or payload.get("verb") or "", 60)
    raw_single = ""
    for key in ("event", "eventName", "eventType", "name"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            raw_single = val.strip()
            break
    raw = ".".join(x for x in (category, action) if x) if (category and action) else (raw_single or category or action or "unknown")
    if not category and raw_single:
        parts = re.split(r"[._:\s/]+", raw_single)
        category = parts[0] if parts else ""
        action = parts[1] if len(parts) > 1 else ""

    data = _dict(payload, "data", "payload") or {}
    recipe = _dict(payload, "recipe") or (_dict(data, "recipe"))
    mealplan = _dict(payload, "mealplan", "mealPlan", "meal_plan") or _dict(data, "mealplan", "mealPlan", "meal_plan")
    shopping = _dict(payload, "shoppingList", "shopping_list", "shopping") or _dict(data, "shoppingList", "shopping_list", "shopping")
    backup = _dict(payload, "backup") or _dict(data, "backup")
    if not recipe and category.lower().startswith("recipe"):
        recipe = data or payload
    if not mealplan and category.lower().startswith("meal"):
        mealplan = data or payload
    if not shopping and "shopping" in category.lower():
        shopping = data or payload
    if not data:
        data = payload

    recipe_name = _text(recipe.get("name") or recipe.get("title") or payload.get("recipe_name") or data.get("name") or "", 140)
    recipe_slug = _text(recipe.get("slug") or payload.get("slug") or recipe.get("id") or "", 80)
    meal_date = _text(mealplan.get("date") or mealplan.get("startDate") or mealplan.get("start_date") or payload.get("date") or "", 40)
    meal_type = _text(mealplan.get("entryType") or mealplan.get("entry_type") or mealplan.get("type") or "", 40)
    shopping_name = _text(shopping.get("name") or shopping.get("display") or shopping.get("id") or "", 120)
    item_text = _text(shopping.get("note") or shopping.get("display") or shopping.get("food") or "", 120)
    backup_name = _text(backup.get("name") or backup.get("filename") or backup.get("id") or "", 120)
    ident = _text(recipe.get("id") or mealplan.get("id") or shopping.get("id") or payload.get("id") or data.get("id") or "", 60)
    actor = _text(payload.get("user") or payload.get("actor") or payload.get("username") or data.get("user") or data.get("username") or "", 80)
    if not actor and isinstance(payload.get("user"), dict):
        u = payload["user"]
        actor = _text(u.get("name") or u.get("username") or u.get("email") or u.get("fullName") or "", 80)
    group = _text(payload.get("group") if isinstance(payload.get("group"), str) else "", 100)
    if isinstance(payload.get("group"), dict):
        group = _text(payload["group"].get("name") or "", 100)
    error_txt = _text(payload.get("error") or payload.get("message") or recipe.get("error") or data.get("error") or "", 140)

    event, severity = _classify(category, action, raw)
    family, _, verb = event.partition("-")
    if family == "shopping":
        family = "shopping-list"
    if family == "recipe":
        label = recipe_name or recipe_slug or ident
    elif family == "mealplan":
        label = _text(" ".join(x for x in (meal_type, meal_date) if x), 120) or ident
    elif family == "shopping-list":
        label = shopping_name or item_text or ident
    elif family == "backup":
        label = backup_name or ident
    else:
        label = actor or recipe_name or shopping_name or backup_name or ident or _text(payload.get("name") or "", 80) or "item"

    if family == "recipe":
        title_out = f"Mealie recipe {verb}: {label}"
        project = recipe_slug or label
    elif family == "mealplan":
        title_out = f"Mealie meal plan {verb}: {label}"
        project = label
    elif family == "shopping-list":
        title_out = f"Mealie shopping list {verb}: {label}"
        project = label
    elif family == "backup":
        title_out = f"Mealie backup {verb}: {label}"
        project = label
    elif event == "login-failed":
        title_out = f"Mealie login failed: {actor or 'unknown user'}"
        project = actor or "Mealie auth"
    elif event == "login-success":
        title_out = f"Mealie login: {actor or 'unknown user'}"
        project = actor or "Mealie auth"
    elif family in ("user", "group", "report"):
        title_out = f"Mealie {family} {verb}: {actor or label}"
        project = group or actor or label
    else:
        title_out = f"Mealie {verb}: {label}"
        project = group or recipe_slug or label

    bits = []
    if raw:
        bits.append(f"event={raw}")
    if ident:
        bits.append(f"id={ident}")
    if recipe_slug and recipe_slug != label:
        bits.append(f"slug={recipe_slug}")
    if meal_date:
        bits.append(f"date={meal_date}")
    if meal_type:
        bits.append(f"meal={meal_type}")
    if shopping_name and shopping_name != label:
        bits.append(f"list={shopping_name}")
    if item_text and item_text != label:
        bits.append(f"item={item_text}")
    if backup_name and backup_name != label:
        bits.append(f"backup={backup_name}")
    if group:
        bits.append(f"group={group}")
    if actor:
        bits.append(f"user={actor}")
    if error_txt:
        bits.append(f"error={error_txt}")
    body = _text(" | ".join(bits), 220)

    return {
        "source": "mealie",
        "event": event,
        "severity": severity,
        "title": title_out[:160],
        "body": body,
        "project": _text(project, 120),
        "actor": actor,
        "url": "",
    }
