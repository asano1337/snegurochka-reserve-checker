#!/usr/bin/env python3
"""Collect, test and publish a small set of live VLESS Reality nodes."""
import base64
import concurrent.futures
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path

import requests

SOURCES = [
    "https://raw.githubusercontent.com/peasoft/NoMoreWalls/master/list.txt",
    "https://raw.githubusercontent.com/mahdibland/V2RayAggregator/master/sub/sub_merge.txt",
]
BLACKLIST = [x.strip().lower() for x in os.getenv("BLACKLIST", "").split(",") if x.strip()]
MAX_NODES = 300
MAX_PING_MS = 1500
CHECK_URL = "http://cp.cloudflare.com/generate_204"
XRAY = str(Path(__file__).with_name("xray"))
COUNTRIES = {
    "DE": "🇩🇪 🔄 Резерв — Германия",
    "US": "🇺🇸 🔄 Резерв — США",
    "NL": "🇳🇱 🔄 Резерв — Нидерланды",
}


def decode_source(raw: str) -> str:
    raw = raw.strip()
    compact = re.sub(r"\s+", "", raw)
    if len(compact) >= 8 and len(compact) % 4 == 0 and re.fullmatch(r"[A-Za-z0-9+/=_-]+", compact):
        try:
            decoded = base64.b64decode(compact.replace("-", "+").replace("_", "/") + "===").decode("utf-8", "ignore")
            if "vless://" in decoded:
                return decoded
        except Exception:
            pass
    return raw


def extract(raw: str) -> list[str]:
    return re.findall(r"vless://[^\s\"'<>]+", decode_source(raw), flags=re.I)


def parse(link: str):
    u = urllib.parse.urlsplit(link.rstrip(",.;)]}"))
    if u.scheme.lower() != "vless" or not u.hostname or not u.port:
        return None
    q = urllib.parse.parse_qs(u.query)
    if q.get("security", [""])[0].lower() != "reality":
        return None
    return u, q


def host_port(link: str):
    p = parse(link)
    return f"{p[0].hostname.lower()}:{p[0].port}" if p else None


def country(link: str) -> str | None:
    try:
        label = urllib.parse.unquote(urllib.parse.urlsplit(link).fragment).lower()
    except Exception:
        label = ""
    if "🇩🇪" in label or re.search(r"(^|[^a-z])(de|germany|deutschland|berlin|frankfurt)([^a-z]|$)", label) or "германи" in label:
        return "DE"
    if "🇺🇸" in label or re.search(r"(^|[^a-z])(us|usa|united states|america|new york|los angeles)([^a-z]|$)", label) or "сша" in label:
        return "US"
    if "🇳🇱" in label or re.search(r"(^|[^a-z])(nl|netherlands|holland|amsterdam)([^a-z]|$)", label) or "нидерланд" in label or "голланд" in label:
        return "NL"
    return None


def xray_config(link: str, port: int) -> dict:
    u, q = parse(link)
    get = lambda key, default="": q.get(key, [default])[0]
    network = get("type", "tcp")
    stream = {"network": network, "security": "reality", "realitySettings": {
        "serverName": get("sni", get("host", u.hostname)),
        "publicKey": get("pbk"), "shortId": get("sid"), "fingerprint": get("fp", "chrome"),
    }}
    if network == "ws":
        stream["wsSettings"] = {"path": get("path", "/"), "headers": {"Host": get("host", u.hostname)}}
    elif network == "grpc":
        stream["grpcSettings"] = {"serviceName": get("serviceName")}
    user = {"id": urllib.parse.unquote(u.username or ""), "encryption": "none"}
    if get("flow"):
        user["flow"] = get("flow")
    return {"log": {"loglevel": "none"}, "inbounds": [{"listen": "127.0.0.1", "port": port, "protocol": "socks", "settings": {"udp": True}}], "outbounds": [{"protocol": "vless", "settings": {"vnext": [{"address": u.hostname, "port": u.port, "users": [user]}]}, "streamSettings": stream}, {"protocol": "freedom", "tag": "direct"}]}


def check_one(item):
    link, index = item
    port = 21000 + (index % 20000)
    with tempfile.TemporaryDirectory() as td:
        cfg = Path(td) / "config.json"
        cfg.write_text(__import__("json").dumps(xray_config(link, port)), encoding="utf-8")
        try:
            proc = subprocess.Popen([XRAY, "run", "-c", str(cfg)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.18)
            started = time.perf_counter()
            r = requests.get(CHECK_URL, proxies={"http": f"socks5h://127.0.0.1:{port}", "https": f"socks5h://127.0.0.1:{port}"}, timeout=3)
            ping = round((time.perf_counter() - started) * 1000)
            return (link, ping) if r.status_code == 204 and ping <= MAX_PING_MS else None
        except Exception:
            return None
        finally:
            try: proc.kill(); proc.wait(timeout=1)
            except Exception: pass


def main():
    links = []
    for source in SOURCES:
        try:
            r = requests.get(source, timeout=4, headers={"User-Agent": "SnegurochkaReserveChecker/1.0"})
            if r.ok: links.extend(extract(r.text))
        except requests.RequestException:
            continue
    unique = []
    seen = set()
    for link in links:
        hp = host_port(link)
        if hp and hp not in seen and not any(b in link.lower() for b in BLACKLIST) and country(link):
            seen.add(hp); unique.append(link)
    unique = unique[:MAX_NODES]
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
        live = [x for x in pool.map(check_one, [(x, i) for i, x in enumerate(unique)]) if x]
    best = {}
    for link, ping in sorted(live, key=lambda x: x[1]):
        cc = country(link)
        if cc and cc not in best:
            u = urllib.parse.urlsplit(link)._replace(fragment=urllib.parse.quote(COUNTRIES[cc], safe=""))
            best[cc] = (u.geturl(), ping)
    Path("live_nodes.txt").write_text("\n".join(v[0] for v in best.values()) + ("\n" if best else ""), encoding="utf-8")
    print("tested", len(unique), "live", len(live), "selected", {k: v[1] for k, v in best.items()})


if __name__ == "__main__":
    main()
