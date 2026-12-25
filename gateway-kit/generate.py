"""生成 gateway-kit 应用包（Deb 单包），当前用于 wekan-sso 试点。

用法：python3 generate.py --app wekan-sso --name "Wekan SSO Gateway" --adapter wekan --upstream http://127.0.0.1:3000
"""

import io
import json
import shutil
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path("/mnt/c/Users/wzn18/Documents/默认项目")
KIT = ROOT / "gateway-kit"
LANGS = (
    "zh-cn", "zh-hk", "en-us", "fr-fr", "de-de", "it-it", "es-es",
    "hu-hu", "ja-jp", "ko-kr", "pl-pl", "ru-ru", "tr-tr", "pt-pt",
    "cs-cz", "da-dk", "nl-nl", "nb-no", "sv-se", "el-gr",
    "ro-ro", "th-th", "vi-vn", "id-id", "ar-sa", "he-il",
)

SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2563eb"/><stop offset="1" stop-color="#0ea5e9"/></linearGradient></defs>
  <path d="M32 4 8 13v17c0 15 10.5 25.5 24 30 13.5-4.5 24-15 24-30V13L32 4z" fill="url(#g)"/>
  <rect x="18" y="20" width="28" height="6" rx="3" fill="#e0f2fe"/>
  <rect x="18" y="30" width="20" height="6" rx="3" fill="#e0f2fe" opacity="0.8"/>
  <rect x="18" y="40" width="24" height="6" rx="3" fill="#e0f2fe" opacity="0.6"/>
</svg>
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> int:
    args = {}
    for arg in sys.argv[1:]:
        if "=" in arg:
            key, value = arg.split("=", 1)
            args[key.lstrip("-")] = value
    app_id = args.get("app", "wekan-sso")
    name = args.get("name", "Wekan SSO Gateway")
    adapter = args.get("adapter", "wekan")
    upstream = args.get("upstream", "http://127.0.0.1:3000")
    repo = args.get("repo", "https://github.com/yv-meng/wekan-sso")
    version = args.get("version", "1.0.0")
    app_dir = ROOT / "tos-apps" / app_id
    preserve = {}
    for fname in ("CHANGELOG.md", "CONTRACT.md", "KIT_VERSION"):
        path = app_dir / fname
        if path.is_file():
            preserve[fname] = path.read_text(encoding="utf-8")
    if app_dir.exists():
        shutil.rmtree(app_dir)
    (app_dir / "bin" / "adapters").mkdir(parents=True)

    description = (
        f"{name}: TOS 认证网关与访问审计入口，集成 {adapter} 的健康检查与 webhook 事件，"
        "在 TOS 桌面内以 iframe 打开，支持应用事件通知与审计追踪。"
    )
    description_en = (
        f"{name}: TOS-authenticated gateway and access audit portal for {adapter}. "
        "Health checks and webhook events, opened as an iframe inside the TOS desktop."
    )
    if adapter == "notify":
        description = (
            f"{name}: 跨应用 webhook 事件归一化、通道路由、去重与投递审计入口，"
            "在 TOS 桌面内配置通知通道并查看事件流。"
        )
        description_en = (
            f"{name}: cross-app webhook normalization, channel routing, deduplication and delivery audit. "
            "Configure notification channels and inspect the event stream inside the TOS desktop."
        )
    if adapter == "nextcloud":
        description = (
            f"{name}: Nextcloud 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把文件/分享/用户/登录事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Nextcloud. "
            "Normalizes file, sharing, user and login events for Notify Hub."
        )
    if adapter == "immich":
        description = (
            f"{name}: Immich 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把资产/分享/相册/用户/备份事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Immich. "
            "Normalizes asset, sharing, album, user and backup events for Notify Hub."
        )
    if adapter == "paperless":
        description = (
            f"{name}: Paperless-ngx 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把文档/标签/通信方/任务/分享/邮件事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Paperless-ngx. "
            "Normalizes document, tag, correspondent, task, share and mail events for Notify Hub."
        )
    if adapter == "miniflux":
        description = (
            f"{name}: Miniflux 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把条目/订阅源/用户/登录/分类/集成事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Miniflux. "
            "Normalizes entry, feed, user, login, category and integration events for Notify Hub."
        )
    if adapter == "searxng":
        description = (
            f"{name}: SearXNG 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把搜索查询/引擎错误/限流/配置变更事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for SearXNG. "
            "Normalizes search query, engine error, rate-limit and config-change events for Notify Hub."
        )
    if adapter == "beszel":
        description = (
            f"{name}: Beszel 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把告警/系统/容器/备份事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Beszel. "
            "Normalizes alert, system, container and backup events for Notify Hub."
        )
    if adapter == "linkwarden":
        description = (
            f"{name}: Linkwarden 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把链接/合集/标签/分享/用户事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Linkwarden. "
            "Normalizes link, collection, tag, share and user events for Notify Hub."
        )
    if adapter == "wallabag":
        description = (
            f"{name}: Wallabag 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把条目/标签/用户/登录事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Wallabag. "
            "Normalizes entry, tag, user and login events for Notify Hub."
        )
    if adapter == "watchyourlan":
        description = (
            f"{name}: WatchYourLAN 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把主机上线/离线/发现/端口/扫描事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for WatchYourLAN. "
            "Normalizes host online/offline/discovery, port and scan events for Notify Hub."
        )
    if adapter == "shlink":
        description = (
            f"{name}: Shlink 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把短链/访问/标签/域名/用户事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Shlink. "
            "Normalizes short URL, visit, tag, domain and user events for Notify Hub."
        )
    if adapter == "homarr":
        description = (
            f"{name}: Homarr 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把看板/应用/集成/用户/系统事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Homarr. "
            "Normalizes board, app, integration, user and system events for Notify Hub."
        )
    if adapter == "donetick":
        description = (
            f"{name}: Donetick 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把家务/列表/用户/登录事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Donetick. "
            "Normalizes chore, list, user and login events for Notify Hub."
        )
    if adapter == "librechat":
        description = (
            f"{name}: LibreChat 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把消息/会话/用户/登录/agent 事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for LibreChat. "
            "Normalizes message, conversation, user, login and agent events for Notify Hub."
        )
    if adapter == "mealie":
        description = (
            f"{name}: Mealie 的 TOS 认证网关、访问审计与 webhook 事件入口；"
            "把食谱/餐单/购物清单/用户/群组/登录事件归一化并转发 Notify Hub。"
        )
        description_en = (
            f"{name}: TOS-authenticated gateway, access audit and webhook event bridge for Mealie. "
            "Normalizes recipe, meal plan, shopping list, user, group and login events for Notify Hub."
        )

    conf = {
        "id": app_id,
        "icon": f"/images/icons/{app_id}.svg",
        "publisher": "Awa",
        "exec": True,
        "type": "iframe",
        "path": f"/{app_id}/",
        "resize": True,
        "maxmin": True,
        "width": 1180,
        "height": 680,
        "help": repo,
        "version": version,
        "beta": False,
        "low_version": "7.0",
        "category": ["Utilities"],
        "relation": [],
        "platform": "x86_64",
        "official": repo,
        "application_type": "deb",
        "system_id": app_id,
        "package": app_id,
        "user": app_id,
        "allow_open_in_mobile": False,
    }
    write(app_dir / "config.ini", json.dumps(conf, ensure_ascii=False, indent=2) + "\n")
    write(
        app_dir / f"{app_id}.lang",
        "\n".join(
            f'[{lang}]\nname = "{name}"\nauth = "Awa"\ndescript = "{description if lang.startswith(("zh", "ja", "ko")) else description_en}"\nrelease_note = ""\nimportant = "安装后需在配置页填写上游地址；webhook 地址为 /v2/proxy/{app_id}/api/webhook Privacy Policy: https://github.com/yv-meng/tos-privacy"\n'
            for lang in LANGS
        ),
    )
    icon_svg = SVG
    try:
        sys.path.insert(0, str(ROOT / "s1" / "prod22_umbrel"))
        from icon_factory import unique_icon_svg  # 每个 app 唯一图标，禁止共享占位 SVG
        icon_svg = unique_icon_svg(app_id)
    except Exception:
        pass
    write(app_dir / f"{app_id}.svg", icon_svg)
    write(app_dir / "images" / "icons" / f"{app_id}.svg", icon_svg)

    write(
        app_dir / "DEBIAN" / "control",
        f"""Package: {app_id}
Version: {version}
Section: utils
Priority: optional
Architecture: amd64
Depends: python3 (>= 3.8), systemd
Maintainer: Awa <wangzining074@gmail.com>
Description: {name} for TOS
 TOS-authenticated gateway with access audit and webhook event capture for {adapter}.
""",
    )
    write(
        app_dir / "DEBIAN" / "postinst",
        f"""#!/bin/sh
set -e
APP_ID={app_id}
APP_DIR=/usr/local/$APP_ID
# D18: platform clean install does not provision the service group/user; create them here
if ! getent group {app_id} >/dev/null 2>&1; then
  groupadd --system {app_id} 2>/dev/null || true
fi
if ! id -u {app_id} >/dev/null 2>&1; then
  useradd --system --gid {app_id} --home-dir /usr/local/{app_id} --shell /usr/sbin/nologin {app_id} 2>/dev/null || true
fi
mkdir -p "$APP_DIR/data" "$APP_DIR/logs" /var/api 2>/dev/null || true
chown -R $APP_ID:$APP_ID "$APP_DIR" /var/api 2>/dev/null || true
chmod 750 "$APP_DIR/data" "$APP_DIR/logs" 2>/dev/null || true
if [ -f "$APP_DIR/webui.bz2" ]; then
  (cd "$APP_DIR" && tar -xjf webui.bz2 2>/dev/null) || true
fi
case "$1" in
  configure)
    if command -v systemctl >/dev/null 2>&1; then
      systemctl daemon-reload 2>/dev/null || true
      systemctl enable "$APP_ID.service" 2>/dev/null || true
      systemctl start "$APP_ID.service" 2>/dev/null || true
    fi
    ;;
  *) ;;
esac
exit 0
""",
    )
    write(
        app_dir / "DEBIAN" / "prerm",
        f"""#!/bin/sh
set -e
APP_ID={app_id}
case "$1" in
  remove|deconfigure)
    pkill -u "$APP_ID" 2>/dev/null || true
    sleep 1
    if command -v systemctl >/dev/null 2>&1; then
      systemctl stop "$APP_ID.service" 2>/dev/null || true
      systemctl disable "$APP_ID.service" 2>/dev/null || true
    fi
    ;;
  upgrade|failed-upgrade)
    ;;
  *) ;;
esac
exit 0
""",
    )
    write(
        app_dir / "DEBIAN" / "postrm",
        f"""#!/bin/sh
set -e
APP_ID={app_id}
if [ "$1" = "purge" ]; then
  rm -rf "/usr/local/$APP_ID" 2>/dev/null || true
  rm -f "/var/api/$APP_ID.sock" 2>/dev/null || true
fi
if command -v systemctl >/dev/null 2>&1; then
  systemctl daemon-reload 2>/dev/null || true
fi
exit 0
""",
    )
    write(
        app_dir / "init.d" / f"{app_id}.service",
        f"""[Unit]
Description={name}
After=network.target

[Service]
Type=simple
User={app_id}
Group={app_id}
ExecStart=/usr/local/{app_id}/bin/{app_id}
Environment=DATA_DIR=/usr/local/{app_id}/data
MemoryMax=256M
CPUQuota=50%
LimitNOFILE=65536
LimitNPROC=128
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/usr/local/{app_id}/data /usr/local/{app_id}/logs /var/api -/tmp/api
PrivateDevices=true

[Install]
WantedBy=multi-user.target
""",
    )
    write(
        app_dir / "bin" / app_id,
        f"""#!/bin/sh
exec /usr/bin/python3 /usr/local/{app_id}/bin/gateway_server.py --app {app_id} --adapter {adapter}
""",
    )
    shutil.copy2(KIT / "gateway_server.py", app_dir / "bin" / "gateway_server.py")
    shutil.copy2(KIT / "core.py", app_dir / "bin" / "core.py")
    # 复制整个适配器包：注册表会 import 所有适配器，缺文件会导致启动失败
    for source in (KIT / "adapters").glob("*.py"):
        shutil.copy2(source, app_dir / "bin" / "adapters" / source.name)

    webui = (KIT / "webui" / "index.html").read_text(encoding="utf-8")
    webui = webui.replace("__APP_ID__", app_id).replace("__APP_NAME__", name).replace("__UPSTREAM__", upstream).replace("__ADAPTER__", adapter)
    write(app_dir / "webui" / "index.html", webui)
    # 平台要求 webui.bz2 是 tar.bz2 归档（postinst 用 tar -xjf 解压），不能是单文件 bz2
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as archive:
        archive.add(app_dir / "webui", arcname=".")
    (app_dir / "webui.bz2").write_bytes(buf.getvalue())

    write(
        app_dir / "README.md",
        f"""# {name}

TOS 7 Deb 应用（iframe / .sock）：{adapter} 的 TOS 认证网关、访问审计与 webhook 事件入口。

## 集成点

- 健康检查：`GET /api/status` 探测上游（默认 `{upstream}`）
- 事件入口：`POST /v2/proxy/{app_id}/api/webhook`（配置到 {adapter} 的 outgoing webhook）
- 审计：`GET /api/audit`，记录访问与 webhook 事件（JSONL，2MB 轮转）
- 认证：平台 `Cookie` + `X-Csrf-Token`（缺失返回 401）

## 构建与提交

```bash
python3 tos-apps/gateway-kit/generate.py --app={app_id}
# 产物：tos-apps/{app_id}/（4 文件 + DEBIAN + bin + webui.bz2）
```

## 权限与运行时清单

| 权限/路径 | 用途 |
|---|---|
| Unix socket `/var/api/{app_id}.sock` | 平台代理 |
| `/usr/local/{app_id}/data` | 配置与审计日志 |
| User `{app_id}` | 隔离运行 |
| Shared Folder: None | 不使用共享文件夹 |
""",
    )
    print("generated", app_dir)
    for fname, text in preserve.items():
        write(app_dir / fname, text)
    if "KIT_VERSION" not in preserve:
        core_version = (KIT / "VERSION").read_text(encoding="utf-8").strip() if (KIT / "VERSION").is_file() else "unknown"
        write(app_dir / "KIT_VERSION", f"core={core_version}\nadapter={adapter}\ngenerated={time.strftime('%Y-%m-%d')}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
