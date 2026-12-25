# Mealie Recipe Hub

TOS 7 Deb 应用（iframe / .sock）：mealie 的 TOS 认证网关、访问审计与 webhook 事件入口。

## 集成点

- 健康检查：`GET /api/status` 探测上游（默认 `http://127.0.0.1:9925`）
- 事件入口：`POST /v2/proxy/mealie-sso/api/webhook`（配置到 mealie 的 outgoing webhook）
- 审计：`GET /api/audit`，记录访问与 webhook 事件（JSONL，2MB 轮转）
- 认证：平台 `Cookie` + `X-Csrf-Token`（缺失返回 401）

## 构建与提交

```bash
python3 tos-apps/gateway-kit/generate.py --app=mealie-sso
# 产物：tos-apps/mealie-sso/（4 文件 + DEBIAN + bin + webui.bz2）
```

## 权限与运行时清单

| 权限/路径 | 用途 |
|---|---|
| Unix socket `/var/api/mealie-sso.sock` | 平台代理 |
| `/usr/local/mealie-sso/data` | 配置与审计日志 |
| User `mealie-sso` | 隔离运行 |
| Shared Folder: None | 不使用共享文件夹 |
