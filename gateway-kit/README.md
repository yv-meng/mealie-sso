# gateway-kit

TOS 7 应用网关组件：把 `.sock` 认证、访问审计、健康检查与 webhook 事件接入封装成可复用的 Deb 应用模板。

## 组件结构

```
gateway-kit/
├── core.py            # 共享核心：Unix socket HTTP 服务、Cookie + X-Csrf-Token 认证、CORS、审计、健康探测
├── gateway_server.py  # 运行时入口（Deb 的 bin/<appid> 调用）
├── adapters/          # 应用适配器（每个集成应用一个）
│   ├── __init__.py    # 注册表（import 全部适配器，勿只复制单个文件）
│   ├── wekan.py       # Wekan：/api/info 健康检查 + webhook 事件归一化
│   └── pocketbase.py  # PocketBase：/api/health 健康检查 + record 事件归一化
├── generate.py        # 生成完整 Deb 应用包（config.ini/lang/svg/DEBIAN/bin/init.d/webui）
├── webui/index.html   # 通用管理页模板（占位符替换）
└── test_gateway.sh    # 本地 socket 冒烟测试（health/config/status/webhook/audit）
```

## 生成新集成应用

**必须通过 .sh 脚本调用**：PowerShell 会剥掉引号并把 `--name="A B"` 拆成多个 argv，导致 name/adapter 被截断。

```bash
# s1/prod22_umbrel/generate_pocketbase.sh 的内容
python3 gateway-kit/generate.py \
  --app=pocketbase-sso \
  --name='PocketBase SSO Gateway' \
  --adapter=pocketbase \
  --upstream=http://127.0.0.1:8090 \
  --repo=https://github.com/yv-meng/wekan-sso
```

生成到 `tos-apps/<app_id>/`：4 个元数据文件 + DEBIAN + bin（含 core 与全部适配器）+ init.d + webui.bz2。

## 新增适配器

1. 在 `adapters/` 新建 `<name>.py`，实现：
   - `name`：适配器名
   - `health_url(upstream) -> str`：健康检查 URL
   - `parse_event(payload) -> dict`：把上游 webhook 载荷归一化为 `{event, ...}`
2. 在 `adapters/__init__.py` 的 `ADAPTERS` 注册。
3. 用 `generate.py --adapter=<name>` 生成应用（生成器会复制整个 adapters 包）。

## 提交（Deb 应用）

```bash
# 1) S3 静态校验
python3 s3/validate.py --apps reports/<app>-work/apps \
  --s2-result reports/<app>-work/s2_result.json \
  --output-json reports/<app>-work/s3_result.json \
  --output-md reports/<app>-work/s3_report.md

# 2) 真实 S4（必须；submit 会拒绝合成/缺失的 s4_result.json）
wsl -u root python3 s1/prod22_umbrel/test_deb_local.py <app_id> reports/<app>-work

# 3) 打包 + tar.gz 上传 + S6 提交
bash s1/prod22_umbrel/run_pocketbase_submit.sh   # 换成对应 app 的包装脚本
```

## 真实 S4 覆盖的检查

`test_deb_local.py` 依次执行并记录真实输出：

| 检查 | 内容 |
|---|---|
| build | 在 `/tmp` 构建 deb（`/mnt/c` 是 drvfs，目录权限 777，dpkg-deb 拒绝） |
| install | `dpkg -i` |
| start | 注册并启动 systemd unit |
| socket_ready | `/var/api/<appid>.sock` 出现 |
| auth_401 / auth_200 | 无 Cookie/X-Csrf-Token 返回 401；带头返回 200 |
| config_write | 写入 upstream |
| upstream_probe | 本地 HTTP 服务探测（wekan `/api/info`、pocketbase `/api/health`） |
| webhook | 事件归一化（wekan `cardmoved`、pocketbase `record-create`） |
| audit | 审计条目落盘并包含 webhook 事件 |
| ui_bundle | webui.bz2 可解压、无占位符残留 |
| stop / uninstall / cleanup | 停止、卸载、用户与目录清理 |

## 平台注意事项（实测）

- **Deb 应用提交格式**：平台实际要求 `tar.gz`（内含 `<appid>_x86_64.deb` + config.ini + lang + svg），纯 `.deb` 会在 required-files 检查失败。
- Deb 包内需要三处图标：包根、`usr/local/<appid>/<appid>.svg`、`usr/local/<appid>/images/icons/<appid>.svg`。
- systemd unit 的 `ReadWritePaths` 对不存在路径会启动失败（226/NAMESPACE），非必需路径用 `-/tmp/api` 形式。
- `/var/api` 需对应用用户可写；本地测试按 `s4/deb.py` 的 vm scaffolding 处理（`chown <user> /var/api`）。
- S6 的 `preflight.asset_check` 用 `auto`，并确保 `GITHUB_TOKEN` 已导出。
- 应用 ID 不能以保留前缀 `tos` 开头。

## 原创奖励申请注意

- 同一网关组件套多个应用时，审核可能认定为"重复包装"；每个集成版需要有应用特定的适配器与事件语义，并在申请表 B.3/B.5 写清差异。
- 建议节奏：先提交 1-2 个集成版观察 Tier 判定，再决定是否扩大。
- 申请材料：`reports/<app>-original-reward-form.md` + 公开源码仓库 + release + 提交编号，邮件发 `developer@terra-master.com`，主题 `Original Application Reward Request - <应用名>`。
