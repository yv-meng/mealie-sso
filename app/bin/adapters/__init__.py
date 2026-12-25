"""适配器注册表：每个应用一个适配器，负责健康检查 URL 与 webhook 事件解析。"""

from . import beszel, changedetection, donetick, gitea, grist, homarr, immich, librechat, linkwarden, mealie, miniflux, n8n, nextcloud, notify, outline, paperless, pocketbase, searxng, shlink, tooljet, uptime_kuma, vaultwarden, wallabag, watchyourlan, wekan

ADAPTERS = {
    "beszel": beszel,
    "changedetection": changedetection,
    "donetick": donetick,
    "gitea": gitea,
    "grist": grist,
    "homarr": homarr,
    "immich": immich,
    "librechat": librechat,
    "linkwarden": linkwarden,
    "mealie": mealie,
    "miniflux": miniflux,
    "n8n": n8n,
    "nextcloud": nextcloud,
    "paperless": paperless,
    "searxng": searxng,
    "shlink": shlink,
    "tooljet": tooljet,
    "wallabag": wallabag,
    "watchyourlan": watchyourlan,
    "notify": notify,
    "outline": outline,
    "pocketbase": pocketbase,
    "uptime-kuma": uptime_kuma,
    "vaultwarden": vaultwarden,
    "wekan": wekan,
}

DEFAULT_ADAPTER = wekan


def load_adapter(name: str):
    return ADAPTERS.get(str(name or "").strip().lower(), DEFAULT_ADAPTER)
