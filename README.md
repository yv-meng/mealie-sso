# Mealie Recipe Hub (mealie-sso)

TOS 7 Deb application (iframe / `.sock`): a TOS-authenticated gateway, access-audit portal and
webhook event bridge for Mealie.

## Integration points

- **TOS authentication**: platform `Cookie` + `X-Csrf-Token` headers required (HTTP 401 otherwise).
- **Upstream health probe**: `GET /api/status` probes the configured upstream Mealie
  `/api/app/about` endpoint (default `http://127.0.0.1:9925`).
- **Webhook bridge**: `POST /v2/proxy/mealie-sso/api/webhook` normalizes Mealie event payloads
  (`type`/`action` or `event` strings; `recipe`/`mealplan`/`shoppingList`/`backup`/`group`/`user`/`data` blocks):
  - recipes: `recipe-created`/`recipe-updated`/`recipe-imported` (low), `recipe-deleted`/`recipe-event` (medium), `recipe-error` (high)
  - meal plans: `mealplan-created`/`mealplan-updated` (low), `mealplan-deleted`/`mealplan-event` (medium), `mealplan-error` (high)
  - shopping lists: `shopping-created`/`shopping-updated` (low), `shopping-deleted`/`shopping-event` (medium), `shopping-error` (high)
  - backups: `backup-created` (low), `backup-deleted` (medium), `backup-failed` (high)
  - users / groups / auth: `user-created`/`user-updated`/`group-created` (medium), `user-deleted`/`group-deleted`/`login-failed` (high), `login-success` (low)
- **Audit**: `GET /api/audit` records access and normalized webhook events (JSONL, 2 MB rotation).

## Build / test

```bash
python3 gateway-kit/generate.py --app=mealie-sso --name="Mealie Recipe Hub" \
  --adapter=mealie --upstream=http://127.0.0.1:9925 \
  --repo=https://github.com/yv-meng/mealie-sso --version=1.0.0
python3 test_deb_local.py mealie-sso <work_dir>
```

## Runtime permissions

| Permission / path | Purpose |
|---|---|
| Unix socket `/var/api/mealie-sso.sock` | TOS platform proxy |
| `/usr/local/mealie-sso/data`, `logs` | config + audit logs |
| system user/group `mealie-sso` (created by postinst) | isolated runtime |
| Shared Folder: None | no shared folders used |
