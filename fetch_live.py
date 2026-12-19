#!/usr/bin/env python3
"""用 YouTube Data API 更新 live.json（直播中/預約）與 streams.json（歷史直播）。
環境變數：YT_API_KEY（必填）、CHANNEL（預設 @suzunatsuzuri；填 UC 開頭的頻道 ID 可省 1 單位）、
ONLY_LIVE（預設 1；設 0 則歷史清單包含非直播影片）。
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

KEY = os.environ.get("YT_API_KEY", "")
CHANNEL = os.environ.get("CHANNEL", "@suzunatsuzuri")
ONLY_LIVE = os.environ.get("ONLY_LIVE", "1") != "0"
TZ = ZoneInfo("Asia/Taipei")
API = "https://www.googleapis.com/youtube/v3/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STREAMS = os.path.join(ROOT, "streams.json")
LIVE = os.path.join(ROOT, "live.json")


def api(path, **p):
    p["key"] = KEY
    url = API + path + "?" + urllib.parse.urlencode(p)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:  # 不印出 URL，避免金鑰外洩到 log
        sys.exit(f"YouTube API 錯誤 {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")


def uploads_id():
    if re.fullmatch(r"UC[\w-]{22}", CHANNEL):
        return "UU" + CHANNEL[2:]
    h = CHANNEL if CHANNEL.startswith("@") else "@" + CHANNEL
    j = api("channels", part="contentDetails", forHandle=h)
    if not j.get("items"):
        sys.exit("找不到頻道：" + CHANNEL)
    return j["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]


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


def read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write(path, text):
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return
    except FileNotFoundError:
        pass
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    if not KEY:
        sys.exit("缺少 YT_API_KEY")
    old = read(STREAMS, [])
    up = uploads_id()
    vs = details(list_ids(up, everything=not old))  # 第一次抓全部，之後只看最新 50 支

    pick = lambda v: {"id": v["id"], "title": v["title"], "status": v["status"], "start": v["start"]}
    live = sorted((pick(v) for v in vs if v["status"] == "live"), key=lambda v: v["start"], reverse=True)
    upcoming = sorted((pick(v) for v in vs if v["status"] == "upcoming"), key=lambda v: v["start"])

    m = {v["id"]: v for v in old}
    for v in vs:
        if v["status"] == "none" and (v["live"] or not ONLY_LIVE):
            m[v["id"]] = {"id": v["id"], "title": v["title"], "upload_date": ymd(v["start"]), "duration_sec": v["duration_sec"]}
    hist = sorted(m.values(), key=lambda v: (v.get("upload_date", ""), v["id"]), reverse=True)

    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    write(STREAMS, "[\n" + ",\n".join(dump(v) for v in hist) + "\n]\n")
    write(LIVE, json.dumps({"live": live, "upcoming": upcoming}, ensure_ascii=False, indent=1) + "\n")  # 不放時間戳，沒變化就不會產生 commit
    print(f"直播中 {len(live)}、預約 {len(upcoming)}、歷史 {len(hist)}")


if __name__ == "__main__":
    main()
