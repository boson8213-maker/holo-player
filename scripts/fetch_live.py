#!/usr/bin/env python3
"""多頻道版：更新 live.json（直播中/預約）、streams.json（歷史直播）、state.json（快取）。
頻道清單放在 channels.json：字串（@handle 或 UC 頻道 ID），或 {"handle": "@xxx", "name": "顯示名稱"}。
環境變數：MODE（full 完整更新｜auto 只在有直播事件時輕量更新）、YT_API_KEY（必填）、CHANNELS（逗號分隔，覆蓋 channels.json）、ONLY_LIVE（預設 1）。
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

KEY = os.environ.get("YT_API_KEY", "")
ONLY_LIVE = os.environ.get("ONLY_LIVE", "1") != "0"
TZ = ZoneInfo("Asia/Taipei")
API = "https://www.googleapis.com/youtube/v3/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda n: os.path.join(ROOT, n)


def api(path, **p):
    p["key"] = KEY
    try:
        with urllib.request.urlopen(API + path + "?" + urllib.parse.urlencode(p), timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:  # 不印出 URL，避免金鑰出現在 log
        sys.exit(f"YouTube API 錯誤 {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")


def read(name, default):
    try:
        with open(P(name), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write(name, text):
    try:
        with open(P(name), encoding="utf-8") as f:
            if f.read() == text:
                return
    except FileNotFoundError:
        pass
    with open(P(name), "w", encoding="utf-8") as f:
        f.write(text)


def load_channels():
    env = os.environ.get("CHANNELS", "").strip()
    raw = [x.strip() for x in env.split(",") if x.strip()] if env else read("channels.json", [])
    out = []
    for x in raw:
        h, n = (x, None) if isinstance(x, str) else (x.get("handle"), x.get("name"))
        if h:
            out.append((h if h.startswith(("@", "UC")) else "@" + h, n))
    return out


def resolve(h, state):
    c = state["channels"].get(h)
    if c:
        return c
    p = {"part": "snippet,contentDetails"}
    if re.fullmatch(r"UC[\w-]{22}", h):
        p["id"] = h
    else:
        p["forHandle"] = h
    j = api("channels", **p)  # 每個頻道只查一次，結果存進 state.json
    if not j.get("items"):
        print("找不到頻道，略過：" + h, file=sys.stderr)
        return None
    it = j["items"][0]
    c = {"name": it["snippet"]["title"], "uploads": it["contentDetails"]["relatedPlaylists"]["uploads"], "boot": False}
    state["channels"][h] = c
    return c


def list_ids(up, everything):
    ids, tok = [], None
    while True:
        p = dict(part="contentDetails", maxResults=50, playlistId=up)
        if tok:
            p["pageToken"] = tok
        j = api("playlistItems", **p)
        ids += [i["contentDetails"]["videoId"] for i in j.get("items", [])]
        tok = j.get("nextPageToken")
        if not everything or not tok:
            return ids


def iso_sec(d):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    return int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0) if m else 0


def ymd(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ).strftime("%Y%m%d")


def details(ids):
    out = []
    for i in range(0, len(ids), 50):
        j = api("videos", part="snippet,contentDetails,liveStreamingDetails", id=",".join(ids[i:i + 50]))
        for x in j.get("items", []):
            L, sn = x.get("liveStreamingDetails"), x["snippet"]
            out.append({
                "id": x["id"], "title": sn["title"], "status": sn["liveBroadcastContent"], "live": bool(L),
                "start": (L and (L.get("actualStartTime") or L.get("scheduledStartTime"))) or sn["publishedAt"],
                "duration_sec": iso_sec(x["contentDetails"]["duration"]),
            })
    return out


def due(pend, now):
    """有直播進行中，或有預約開台時間落在「前 10 分鐘到後 6 小時」內，就需要查詢。"""
    if pend.get("live"):
        return True
    for v in pend.get("upcoming", []):
        t = datetime.fromisoformat(v["start"].replace("Z", "+00:00"))
        if -600 <= (now - t).total_seconds() <= 6 * 3600:   # 預定時間前 10 分鐘到後 6 小時（容許晚開台）
            return True
    return False


def main():
    if not KEY:
        sys.exit("缺少 YT_API_KEY")
    full = os.environ.get("MODE", "full") == "full"
    pend = read("live.json", {"live": [], "upcoming": []})
    if not full and not due(pend, datetime.now(TZ)):
        print("沒有需要查詢的直播，略過")   # 不打 API、不寫檔
        return
    state = read("state.json", {})
    state.setdefault("channels", {})
    seen = set(state.get("seen", []))   # 已確認結束／非直播的影片，之後不再查詢
    m = {v["id"]: v for v in read("streams.json", [])}

    owner = {}                          # 影片 ID -> 頻道名稱
    if full:
        for h, override in load_channels():
            c = resolve(h, state)
            if not c:
                continue
            if override:
                c["name"] = override
            for i in list_ids(c["uploads"], everything=not c.get("boot")):  # 新頻道第一次抓全部，之後只看最新 50 支
                if i not in seen:
                    owner[i] = c["name"]
            c["boot"] = True
    else:                               # 輕量模式：只查 live.json 裡已知的直播／預約（共 1 單位）
        for v in pend.get("live", []) + pend.get("upcoming", []):
            owner[v["id"]] = v["ch"]

    ids = list(owner)
    vs = details(ids) if ids else []
    seen |= set(ids) - {v["id"] for v in vs}   # 已刪除／私人的影片
    live, upcoming = [], []
    for v in vs:
        row = {"id": v["id"], "ch": owner[v["id"]], "title": v["title"], "status": v["status"], "start": v["start"]}
        if v["status"] == "live":
            live.append(row)
        elif v["status"] == "upcoming":
            if datetime.fromisoformat(v["start"].replace("Z", "+00:00")) > datetime.now(TZ) - timedelta(hours=12):
                upcoming.append(row)   # 預約時間已過 12 小時的（沒開成的空殼預約）不收
        else:
            seen.add(v["id"])
            if v["live"] or not ONLY_LIVE:
                m[v["id"]] = {"id": v["id"], "ch": owner[v["id"]], "title": v["title"],
                              "upload_date": ymd(v["start"]), "duration_sec": v["duration_sec"]}
    live.sort(key=lambda v: v["start"], reverse=True)
    upcoming.sort(key=lambda v: v["start"])
    hist = sorted(m.values(), key=lambda v: (v.get("upload_date", ""), v["id"]), reverse=True)

    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    write("streams.json", "[\n" + ",\n".join(dump(v) for v in hist) + "\n]\n")
    write("live.json", json.dumps({"live": live, "upcoming": upcoming}, ensure_ascii=False, indent=1) + "\n")  # 不放時間戳，沒變化就不產生 commit
    state["seen"] = sorted(seen)
    write("state.json", dump(state) + "\n")
    print(f"查詢 {len(ids)} 支；直播中 {len(live)}、預約 {len(upcoming)}、歷史 {len(hist)}")


if __name__ == "__main__":
    main()
