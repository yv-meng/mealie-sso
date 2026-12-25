# gateway-kit 契约（v1）

本文件是 gateway-kit 与所有基于它生成的应用之间的**接口契约**。任何改动如果破坏这里的约定，必须升 minor/major 并走回归测试；不允许"改完再说"。

## 1. 为什么存在

TOS 的 `.sock` 模式要求应用自己实现三件事：平台认证（Cookie + X-Csrf-Token）、审计、以及应用特定的事件语义。gateway-kit 把这三件事收敛成：

- `core.py`：稳定的运行时（socket、认证、CORS、审计、配置读写、webhook 入口）
- `adapters/<name>.py`：每个集成应用一个适配器，只负责"健康检查 URL + 事件解析（+ 可选转发）"
- `generate.py`：把 core + adapters + 应用元数据打成 Deb 包

**目标**：适配器之间零耦合，core 的变更不影响已发布应用；新增应用只写一个适配器。

## 2. 边界（能碰 / 不能碰）

能碰：

- 自己的 `data/`、`logs/`、`/var/api/<appid>.sock`
- 出站 HTTP（通知投递、上游健康探测）
- 平台提供的 `.sock` 认证头

不能碰：

- 其他应用目录、`/etc`、`/boot`、`/usr`（除 `/usr/local/<appid>`）
- `docker.sock`、特权、host network
- 其他应用的配置或进程
- 系统用户/权限（由平台创建）

## 3. 适配器接口（冻结 v1）

```python
name: str                                  # 必选，适配器名（小写）
def health_url(upstream: str) -> str       # 必选，返回探测 URL；无上游返回 ""
def parse_event(payload: dict) -> dict     # 必选，返回事件字段（见 §5）
def forward(state, event, payload) -> list # 可选，通知投递；返回投递结果列表
```

规则：

- `parse_event` 不得有副作用，不得访问网络。
- `forward` 只允许出站 HTTP/SMTP，不得修改其他应用。
- 适配器不得 import `core.py`（避免循环）；需要共享逻辑时放 `adapters/common.py` 或延迟导入同包模块。
- 新增字段只能追加，不得重命名/删除已发布字段。

## 4. Core HTTP 契约

| 方法 | 路径 | 认证 | 说明 |
|---|---|---|---|
| GET | `/`、`/<appid>/` | 无 | 返回 `{app, status, adapter}` |
| GET | `/api/health` | 必需 | 返回 `{ok, app, upstream}` |
| GET | `/api/status` | 必需 | 探测上游，返回 `{url, ok, status, ms, error?}` |
| GET | `/api/audit?limit=N` | 必需 | 最近 N 条（默认 100，上限 500） |
| GET | `/api/config` | 必需 | 当前配置 JSON |
| POST | `/api/config` | 必需 | 更新 `upstream`、`channels`、`routes`、`webhook_token`、`quiet_hours` |
| POST | `/api/webhook[/<source>]` | 可选 token | 事件入口（见 §5） |
| OPTIONS | 任意 | 无 | CORS 预检 204 |

认证：缺少 `Cookie` 或 `X-Csrf-Token` 返回 `401`（`.sock` 模式下平台已保证登录与权限）。

状态码：`200` 成功、`400` JSON 错误、`401` 未认证、`404` 未知路径、`204` 预检。

## 5. Webhook 契约

- 路径：`/api/webhook` 或 `/api/webhook/<source>`；`source` 缺省为 `generic`。
- 注入：core 在 payload 中写入 `_source`（仅当 payload 是 dict），适配器据此选择解析分支。
- 可选安全：配置了 `webhook_token` 时，请求必须带 `X-Webhook-Token`，否则 `401`。
- 处理顺序：token 校验 → `parse_event` → 审计写入（`kind=webhook`）→ `forward`（若有）→ 投递审计（`kind=delivery`）。
- 返回：`{ok: true, event, forwarded}`；`forwarded` 是投递结果数组或 `null`。

事件字段（最小集）：`source`、`event`、`severity`、`title`、`body`、`project`、`actor`、`url`、`fingerprint`、`ts`。新增字段只追加。

## 6. 配置 schema

```json
{
  "upstream": "http://127.0.0.1:3000",
  "events": [],
  "channels": [],
  "routes": [],
  "webhook_token": "",
  "quiet_hours": {"start": "23:00", "end": "07:00"},
  "dedup_seconds": 300
}
```

- 秒级字段用整数；时间用 `HH:MM`。
- `channels` 的结构由具体适配器定义（见对应应用的 CONTRACT）。
- 配置只追加字段；删除字段属于 breaking change。

## 7. 版本与兼容

- `core.py` 语义化版本：`MAJOR.MINOR`（当前 `1.0`）。破坏契约 → MAJOR。
- 适配器接口 `v1` 冻结；新增可选钩子不升 MAJOR。
- 每个应用发布时**复制**当时的 core/adapters 快照，应用版本独立（`1.0.0`）。已发布应用不随 core 自动升级。
- 升级路径：改 core → 跑全部适配器的本地 socket 测试与至少一个真实 deb S4 → 升 core MINOR → 逐个应用重新生成并升应用 PATCH。
- 禁止：在应用包里引用仓库路径（如 `../gateway-kit`），必须是复制后的快照。

## 8. 测试契约（每个应用必须通过）

本地 socket（`test_*.py`）：

1. socket 出现且权限 0660
2. 无头请求 → 401；带头 → 200
3. 配置读写
4. 适配器事件解析正确（至少 1 个真实 payload）
5. 审计包含 `kind=webhook`；有 `forward` 时包含 `kind=delivery`
6. 可选：token 拒绝/接受、去重

真实 deb S4（`test_deb_local.py`）：

1. `/tmp` 构建 deb（drvfs 权限问题）
2. dpkg 安装、用户、systemd 启动
3. socket、认证、配置、事件、ui_bundle 无占位符
4. 停止、卸载、清理

任一项失败不得提交。
