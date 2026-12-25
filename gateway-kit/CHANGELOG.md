# gateway-kit CHANGELOG

格式：`版本 (日期) — 变更类型：说明`。变更类型：breaking / feature / fix。

## 1.0 (2026-12-14)

- 初始契约版本（见 CONTRACT.md v1）。
- feature：core 支持 `/api/webhook/<source>` 子路径，注入 `_source`。
- feature：core 支持可选 `forward` 钩子，投递结果写入 `kind=delivery` 审计。
- feature：core 支持 `webhook_token` 校验（`X-Webhook-Token`）。
- feature：config 支持 `channels`、`routes`、`webhook_token`、`quiet_hours`、`dedup_seconds`。
- feature：adapters 新增 `notify`（跨应用事件归一化 + gotify/ntfy/webhook/SMTP 投递）。
- feature：adapters 新增 `outline`（/_health 健康检查 + documents/collections/comments/users webhook 事件归一化；敏感动作 high）。
- feature：adapters 新增 `n8n`（/healthz 健康检查 + workflow execution success/error 事件归一化）。
- feature：adapters 新增 `grist`（/status 健康检查 + 记录变更 add/update/remove 归一化；兼容批量行数组 payload）。
- feature：adapters 新增 `tooljet`（/api/health 健康检查 + workflow execution success/error 与应用事件归一化）。
- fix：service 模板 `ReadWritePaths` 对不存在的 `/tmp/api` 使用 `-/tmp/api`，避免 226/NAMESPACE。
- fix：generate 复制整个 adapters 包，避免注册表 import 缺文件。
- fix：generate 参数解析去掉前导 `--`（此前 `--app=` 会被当成 `--app` 键）。
- fix（2026-12-17）：generate 的 preserve 循环变量 `name` 覆盖应用名，导致后生成的 6 个应用的
  `.lang` 中 name/descript 变成 `KIT_VERSION`；变量改名 `fname` 修复（受影响应用需重新生成并升版）。
- fix（2026-12-17）：`webui.bz2` 改为 tar.bz2 归档（官方模板 `tar -cjf webui.bz2 -C webui/ .`），
  此前是单文件 bz2，平台 `tar -xjf` 无法解压。
- fix（2026-12-17）：postinst 增加 webui.bz2 解压与 systemctl enable/start；prerm 区分 remove/upgrade；
  新增 postrm（purge 清理 `/usr/local/<appid>` 与 socket）。
- fix（2026-12-17）：Deb 单包提交必须直传 `.deb` 资产（平台按文件头识别：AR 头 = 单包 `.deb`，
  gzip 头 = 双包 `.tar.gz`）；`submit_gateway_app.py` 不再把 deb 再包成 tar.gz（此前导致审核 K04）。
- feature：generate 支持 `--version=X.Y.Z` 参数（默认 1.0.0）。

## 0.x（无版本记录，2026-12-13 前）

- wekan / pocketbase 适配器与 Deb 打包的初始实现。
