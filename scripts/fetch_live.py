#!/usr/bin/env python3
"""多頻道版：更新 live.json（直播中/預約）、streams.json（歷史直播）、news.json（動態新聞）、state.json（快取）。
頻道清單放在 channels.json：字串（@handle 或 UC 頻道 ID），或 {"handle": "@xxx", "name": "顯示名稱"}。
環境變數：MODE（full 完整更新｜auto 只在有直播事件時輕量更新）、YT_API_KEY（必填）、CHANNELS（逗號分隔，覆蓋 channels.json）、ONLY_LIVE（預設 1）。

streams.json 每支影片可有：
  summary  內容摘要，新影片會先留空字串，之後手動（或請人）填；腳本不會覆蓋已存在的內容。
  music    true＝音樂（歌枠／翻唱／MV 等）。新影片依「YouTube 分類是音樂」或標題關鍵字自動判斷；手動改成 true/false 會被保留。
members.json 是頻道名稱與頭像網址（完整更新時產生），網頁用來顯示頻道頭像。
news.json 由腳本自動新增（預約、開播、結束存檔、新投稿），最新的在最前面，最多保留 NEWS_MAX 則；手動加的項目也會保留。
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
NEWS_MAX = 50
# 與網頁 index.html 裡的 MUSIC_RE 保持一致
MUSIC_RE = re.compile(r"歌|ライブ|MV|cover|original|オリジナル|カラオケ|karaoke|music|弾き語り|sing", re.I)


def is_music(title, category=None):
    return category == "10" or bool(MUSIC_RE.search(title or ""))   # 分類 10 = YouTube 的「音樂」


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
    if c and "avatar" in c:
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
    th = it["snippet"].get("thumbnails", {})
    av = (th.get("medium") or th.get("default") or {}).get("url", "")   # 頻道頭像，順便存起來（同一次查詢，不多花配額）
    c = {"name": it["snippet"]["title"], "uploads": it["contentDetails"]["relatedPlaylists"]["uploads"],
         "boot": bool(c and c.get("boot")), "avatar": av}   # 舊的快取沒有頭像時重查一次，但保留 boot 狀態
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


def parse_t(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def ymd(iso):
    return parse_t(iso).astimezone(TZ).strftime("%Y%m%d")


def fmt_when(iso):
    return parse_t(iso).astimezone(TZ).strftime("%m/%d %H:%M")


def fmt_dur(s):
    h, m, x = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{x:02d}" if h else f"{m}:{x:02d}"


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
                "cat": sn.get("categoryId"),
            })
    return out


def due(pend, now):
    """有直播進行中，或有預約開台時間落在「前 10 分鐘到後 6 小時」內，就需要查詢。"""
    if pend.get("live"):
        return True
    for v in pend.get("upcoming", []):
        t = parse_t(v["start"])
        if -600 <= (now - t).total_seconds() <= 6 * 3600:   # 預定時間前 10 分鐘到後 6 小時（容許晚開台）
            return True
    return False


def news_item(kind, v, ch, now):
    t = v["title"]
    head = {"upcoming": "預約新直播", "live": "開播", "ended": "直播結束，存檔上架", "upload": "新影片上架"}[kind]
    text = {
        "upcoming": f"預計 {fmt_when(v['start'])} 開始：「{t}」",
        "live": f"直播開始：「{t}」",
        "ended": f"「{t}」已結束，存檔長度 {fmt_dur(v['duration_sec'])}",
        "upload": f"「{t}」",
    }[kind]
    return {"date": now.strftime("%m/%d %H:%M"), "ch": ch, "title": head, "text": text, "id": v["id"], "type": kind}


def main():
    if not KEY:
        sys.exit("缺少 YT_API_KEY")
    full = os.environ.get("MODE", "full") == "full"
    now = datetime.now(TZ)
    pend = read("live.json", {"live": [], "upcoming": []})
    if not full and not due(pend, now):
        print("沒有需要查詢的直播，略過")   # 不打 API、不寫檔
        return
    state = read("state.json", {})
    state.setdefault("channels", {})
    seen = set(state.get("seen", []))   # 已確認結束／非直播的影片，之後不再查詢
    m = {v["id"]: v for v in read("streams.json", [])}
    prev_ids = set(m)                   # 更新前已有的歷史影片
    old_live = {v["id"] for v in pend.get("live", [])}
    old_up = {v["id"] for v in pend.get("upcoming", [])}
    tracked = old_live | old_up         # 上次就在追蹤的直播／預約
    fresh = not prev_ids and not tracked   # 第一次執行：不產生新聞，避免一次洗版
    events = []                         # (種類, 影片, 頻道)

    owner = {}                          # 影片 ID -> 頻道名稱
    members = []                        # 頻道名稱＋頭像，給網頁用
    if full:
        for h, override in load_channels():
            c = resolve(h, state)
            if not c:
                continue
            if override:
                c["name"] = override
            members.append({"name": c["name"], "avatar": c.get("avatar", "")})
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
            if v["id"] not in old_live:
                events.append(("live", v, owner[v["id"]]))
        elif v["status"] == "upcoming":
            if parse_t(v["start"]) > now - timedelta(hours=12):
                upcoming.append(row)   # 預約時間已過 12 小時的（沒開成的空殼預約）不收
                if v["id"] not in tracked and v["id"] not in prev_ids:
                    events.append(("upcoming", v, owner[v["id"]]))
        else:
            seen.add(v["id"])
            if v["live"] or not ONLY_LIVE:
                if v["id"] in tracked:
                    events.append(("ended", v, owner[v["id"]]))
                elif not v["live"] and v["id"] not in prev_ids and parse_t(v["start"]) > now - timedelta(hours=48):
                    events.append(("upload", v, owner[v["id"]]))
                new = {"id": v["id"], "ch": owner[v["id"]], "title": v["title"],
                       "upload_date": ymd(v["start"]), "duration_sec": v["duration_sec"], "summary": ""}
                if is_music(v["title"], v["cat"]):
                    new["music"] = True
                merged = {**m.get(v["id"], {}), **new}
                for k in ("summary", "music"):          # 手動填的摘要／音樂標記不被覆蓋
                    if k in m.get(v["id"], {}):
                        merged[k] = m[v["id"]][k]
                m[v["id"]] = merged
    for x in m.values():                # 舊資料補上音樂標記（只補沒有 music 欄位的；手動寫 false 的不動）
        if "music" not in x and is_music(x.get("title")):
            x["music"] = True
    live.sort(key=lambda v: v["start"], reverse=True)
    upcoming.sort(key=lambda v: v["start"])
    hist = sorted(m.values(), key=lambda v: (v.get("upload_date", ""), v["id"]), reverse=True)

    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    write("streams.json", "[\n" + ",\n".join(dump(v) for v in hist) + "\n]\n")
    write("live.json", json.dumps({"live": live, "upcoming": upcoming}, ensure_ascii=False, indent=1) + "\n")  # 不放時間戳，沒變化就不產生 commit

    news = read("news.json", [])
    if not isinstance(news, list):
        news = []
    if events and not fresh:
        have = {(n.get("type"), n.get("id")) for n in news if isinstance(n, dict)}
        add = [news_item(k, v, ch, now) for k, v, ch in events if (k, v["id"]) not in have]
        if add:
            order = {"ended": 0, "live": 1, "upcoming": 2, "upload": 3}   # 同一輪裡：結束 > 開播 > 預約
            add.sort(key=lambda n: order[n["type"]])
            news = (add + news)[:NEWS_MAX]
            write("news.json", json.dumps(news, ensure_ascii=False, indent=1) + "\n")

    if members:
        write("members.json", json.dumps(members, ensure_ascii=False, indent=1) + "\n")

    state["seen"] = sorted(seen)
    write("state.json", dump(state) + "\n")
    print(f"查詢 {len(ids)} 支；直播中 {len(live)}、預約 {len(upcoming)}、歷史 {len(hist)}、新聞 +{len(events) if not fresh else 0}")


if __name__ == "__main__":
    main()
