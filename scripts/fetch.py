#!/usr/bin/env python3
"""Terminus X 数据管道（2026-12-25 实测接口）。

- 口岸轮候：香港入境事务处官方 JSON，每次运行抓 -> data/port.json
- 澳门线路/站点索引：DSAT getRouteAndCompanyList + getRouteData，
  仅 SLOT=0 时抓（约每 15 分钟一次足够，线路一天变不了几次）
  -> data/macau-routes.json
- 澳门实时 ETA 不进静态管道：collection/info 是按站查询，
  全城 600 站逐站抓不现实；App 按需直查（见 README）。
"""
import hashlib
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
PORT_URL = "https://secure1.info.gov.hk/immd/mobileapps/2bb9ae17/data/CPQueueTimeR.json"
DSAT = "https://bis.dsat.gov.mo"


def http_json(url, data=None, headers=None):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def dsat_token(raw_body: str) -> str:
    """官方 getUrlHeader：MD5(body) 固定位置插入澳门时间 YYYYMMDDHHmm。"""
    chars = list(hashlib.md5(raw_body.encode()).hexdigest())
    now = datetime.now(timezone(timedelta(hours=8)))  # Asia/Macau
    t = now.strftime("%Y%m%d%H%M")
    chars[24:24] = t[8:]
    chars[12:12] = t[4:8]
    chars[4:4] = t[:4]
    return "".join(chars)


def dsat_form(path: str, raw_body: str):
    return http_json(
        DSAT + path,
        data=raw_body.encode(),
        headers={
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "token": dsat_token(raw_body),
        },
    )


def fetch_port():
    data = http_json(PORT_URL)
    return {"fetched_at": int(time.time()), "queues": data}


def fetch_dir_stops(name, direction):
    body = f"routeName={name}&dir={direction}&lang=zh_cn&device=web"
    for attempt in range(3):
        try:
            j = dsat_form("/macauweb/getRouteData.html", body)
            break
        except Exception:
            if attempt == 2:
                return None, None
            time.sleep(2 * (attempt + 1))
    if str(j.get("header")) != "000":
        return None, None
    d = j["data"]
    stops = [
        {"staCode": s["staCode"], "staName": s["staName"],
         "laneName": s.get("laneName", "")}
        for s in d.get("routeInfo", [])
    ]
    return d.get("routeCode"), stops


def fetch_route_stations(route):
    name = route["routeName"]
    code, stops0 = fetch_dir_stops(name, "0")
    if not stops0:
        return None
    dirs = [{"dir": "0", "to": stops0[-1]["staName"], "stops": stops0}]
    # 双向线才有 dir=1；循环/单向线官方回 header 003，自动跳过
    _, stops1 = fetch_dir_stops(name, "1")
    if stops1:
        dirs.append({"dir": "1", "to": stops1[-1]["staName"], "stops": stops1})
    return {
        "routeName": name,
        "routeCode": code or name.rjust(5, "0"),
        "direction": "0",
        "color": route.get("color", ""),
        "stops": stops0,
        "dirs": dirs,
    }


def fetch_macau_routes():
    for attempt in range(3):
        try:
            j = dsat_form("/macauweb/getRouteAndCompanyList.html",
                          "lang=zh_cn&device=web")
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))
    if str(j.get("header")) != "000":
        raise RuntimeError(f"route list header={j.get('header')}")
    # routeList 的 direction 2 实测 getRouteData 必须传 dir=0 才返回全线站序
    routes = [{**r, "direction": "0"} for r in j["data"]["routeList"]]
    with ThreadPoolExecutor(max_workers=3) as ex:
        results = [r for r in ex.map(fetch_route_stations, routes) if r]
    return {"fetched_at": int(time.time()), "routes": results}


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def main():
    os.makedirs("data", exist_ok=True)
    write_json("data/port.json", fetch_port())
    print("port ok")
    routes_fresh = False
    if os.path.exists("data/macau-routes.json"):
        try:
            with open("data/macau-routes.json", encoding="utf-8") as f:
                old = json.load(f)
                routes_fresh = (time.time() - old["fetched_at"] < 6 * 3600
                                and all("dirs" in r for r in old["routes"]))
        except Exception:
            pass
    if os.environ.get("SLOT", "0") == "0" and not routes_fresh:
        try:
            routes = fetch_macau_routes()
            if len(routes["routes"]) >= 80:
                write_json("data/macau-routes.json", routes)
            print("macau routes ok:", len(routes["routes"]))
        except Exception as e:
            print("macau routes failed, keep old file:", e)


if __name__ == "__main__":
    main()
