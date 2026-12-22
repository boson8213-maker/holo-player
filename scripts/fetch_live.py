#!/usr/bin/env python3
"""多頻道版：更新 live.json（直播中/預約）、streams.json（歷史直播）、news.json（動態新聞）、state.json（快取）。
頻道清單放在 channels.json：字串（@handle 或 UC 頻道 ID），或 {"handle": "@xxx", "name": "顯示名稱"}。
環境變數：MODE（full 完整更新｜auto 只在有直播事件時輕量更新）、YT_API_KEY（必填）、CHANNELS（逗號分隔，覆蓋 channels.json）、ONLY_LIVE（預設 1）、
HOLODEX_KEY（選填，聯動偵測用；沒設就略過）、HOLODEX_PAGES（每頻道每次完整更新往回補幾頁舊影片，每頁 50 支，預設 6）、
CHAT_MAX（每次完整更新最多抓幾支存檔的成員留言，預設 100；需要 HOLODEX_KEY）。

streams.json 每支影片可有：
  summary  內容摘要，新影片會先留空字串，之後手動（或請人）填；腳本不會覆蓋已存在的內容。
  music    true＝音樂（歌枠／翻唱／MV 等）。新影片依「YouTube 分類是音樂」或標題關鍵字自動判斷；手動改成 true/false 會被保留。
  collab   true＝聯動（Holodex 偵測到簡介提到其他成員頻道）；partners 是對方的頻道名稱清單。非聯動就不寫這兩個欄位。
members.json 是頻道名稱與頭像網址（完整更新時產生），網頁用來顯示頻道頭像。
ptt/<影片ID>.json 是該場直播對應的那一串（依開台日期與日間/晚間）的 PTT 推文，含帳號 ID 與實際時間。直播中與 24 小時內即將開始的場次每次執行都更新；結束存檔則只在完整更新時補最終版（一次最多 3 天份）。
news.json 由腳本自動新增（預約、開播、結束存檔、新投稿），最新的在最前面，最多保留 NEWS_MAX 則；手動加的項目也會保留。
"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from html import unescape
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

KEY = os.environ.get("YT_API_KEY", "")
ONLY_LIVE = os.environ.get("ONLY_LIVE", "1") != "0"
TZ = ZoneInfo("Asia/Taipei")
API = "https://www.googleapis.com/youtube/v3/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda n: os.path.join(ROOT, n)
NEWS_MAX = 50
# PTT 推文：C_Chat 每天的「Hololive 日間／晚間直播單 (民國日期)」串，只留與該影片同一段時間的推文
PTT_BOARD = "C_Chat"
PTT_TITLE = re.compile(r"Hololive.*直播單.*\((\d{7})\)")   # 例：[討論] [Vtub] Hololive 晚間直播單 (1151221)
PTT_DAY_FROM, PTT_NIGHT_FROM = 5, 18   # 開台時間 05:00–17:59 歸日間串，18:00 起歸晚間串；00:00–04:59 先找前一天的晚間串
PTT_MAX_DAYS = 3        # 每次完整更新最多抓幾天份的串，歷史資料分批慢慢補，不一次打太多請求
PTT_VER = 4           # 推文檔格式版本；變動時會把已處理的影片重抓一遍（每輪仍受 PTT_MAX_DAYS 限制）
PTT_UA = "Mozilla/5.0 (compatible; holo-stream-hub; personal use)"
HDX_KEY = os.environ.get("HOLODEX_KEY", "")
HDX_API = "https://holodex.net/api/v2/videos"
HDX_PAGE = 50
HDX_ROOT = "https://holodex.net/api/v2"
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL") or "gemini-3.7-flash"
SUMMARY_MAX = int(os.environ.get("SUMMARY_MAX") or "2")
SUMMARY_HOURS = float(os.environ.get("SUMMARY_HOURS") or "4")
CHAT_MAX = int(os.environ.get("CHAT_MAX", "100"))
HDX_PAGES = int(os.environ.get("HOLODEX_PAGES", "6"))
jdump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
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


def ptt_get(url):
    time.sleep(1.2)   # 放慢，對站方客氣一點
    req = urllib.request.Request(url, headers={"User-Agent": PTT_UA, "Cookie": "over18=1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def ptt_pushes(page, day):
    """解析文章頁的推文 -> [(時間, 推/噓/→, 內文, 帳號 ID)]。不保留 IP。"""
    out = []
    for blk in re.findall(r'<div class="push">(.*?)</div>', page, re.S):
        tag = re.search(r'push-tag">([^<]*)<', blk)
        uid = re.search(r'push-userid">([^<]*)<', blk)
        con = re.search(r'push-content">(.*?)</span>', blk, re.S)
        dt = re.search(r'push-ipdatetime">[^<]*?(\d\d)/(\d\d)\s+(\d\d):(\d\d)', blk)
        if not (tag and con and dt):
            continue
        text = unescape(re.sub(r"<[^>]+>", "", con[1])).lstrip(":").strip()
        if not text:
            continue
        mo, dd, hh, mi = map(int, dt.groups())
        try:   # 推文只有月/日，年份跟著串的日期走（跨年的 1 月推文算隔年）
            t = datetime(day.year + (1 if mo < day.month else 0), mo, dd, hh, mi, tzinfo=TZ)
        except ValueError:
            continue
        out.append((t, tag[1].strip() or "→", text[:200], unescape(uid[1]).strip() if uid else ""))
    return out


def ptt_threads(day, cache):
    """某一天的直播單串（日間、晚間）-> [(網址, 推文清單, "日間"/"晚間"/None)]；同一輪內同一天只抓一次。"""
    if day in cache:
        return cache[day]
    key = f"{day.year - 1911}{day.month:02d}{day.day:02d}"
    page = ptt_get(f"https://www.ptt.cc/bbs/{PTT_BOARD}/search?q={key}")
    if 'id="main-container"' not in page:
        raise RuntimeError("PTT 回應異常（可能被擋）")   # 不當成「沒有串」，下次再試
    out = []
    for href, title in re.findall(r'<div class="title">\s*<a href="([^"]+)">([^<]+)</a>', page):
        t = PTT_TITLE.search(unescape(title))
        if t and t[1] == key:
            url = "https://www.ptt.cc" + href
            k = re.search(r"日間|晚間", unescape(title))
            out.append((url, ptt_pushes(ptt_get(url), day), k[0] if k else None))
    cache[day] = out
    return out


def ptt_cands(start):
    """這場直播該對應哪一串 -> [(串日期, 日間/晚間)]，依優先順序；只會用第一個真的存在的。"""
    l = start.astimezone(TZ)
    d, h = l.date(), l.hour
    if PTT_DAY_FROM <= h < PTT_NIGHT_FROM:
        return [(d, "日間")]
    if h >= PTT_NIGHT_FROM:
        return [(d, "晚間")]
    return [(d - timedelta(days=1), "晚間"), (d, "晚間")]   # 凌晨開台：通常算前一天的晚間串


def ptt_latest(now):
    """即將開始的場次，對應的串還沒開時的備案：最新的一串（今天晚間→今天日間→昨天晚間→昨天日間，第一個存在的）。"""
    d = now.astimezone(TZ).date()
    return [(x, k) for x in (d, d - timedelta(days=1)) for k in ("晚間", "日間")]


def ptt_collect(start, limit_sec, cands, cache):
    """只取與這場直播對應的那一串（標題日期＋日間/晚間；標題沒寫日間/晚間的串兩邊都算）。
    開台前的推文全留，到 limit_sec 秒為止 -> ([[秒數, 推噓, 內文, ID, 時間], ...], 串網址清單)"""
    th = []
    for day, kind in cands:
        th = [(u, p) for u, p, k in ptt_threads(day, cache) if k in (kind, None)]
        if th:
            break
    picked, src = [], []
    for url, pushes in th:
        got = [(int((t - start).total_seconds()), g, s, u, t.strftime("%m/%d %H:%M")) for t, g, s, u in pushes
               if (t - start).total_seconds() <= limit_sec]
        if got:
            picked += got
            src.append(url)
    picked.sort(key=lambda p: p[0])   # 先用真實時間排序，開台前的推文順序才不會亂
    return [[max(0, p[0]), *p[1:]] for p in picked], src   # 開台前的推文秒數記為 0


def update_ptt_live(live, now):
    """直播中與即將開始的場次：每次執行都重抓一次，覆蓋 ptt/<影片ID>.json（結束後由 update_ptt 補上最終版）。
    即將開始的場次：limit_sec 為負數＝只收「現在 +5 分鐘」以前的推文，開台前的推文秒數都記為 0。"""
    if not live:
        return
    os.makedirs(P("ptt"), exist_ok=True)
    cache = {}
    for v in live:
        start = parse_t(v["start"])
        try:
            lim = (now - start).total_seconds() + 300
            out, src = ptt_collect(start, lim, ptt_cands(start), cache)
            if not out and v.get("status") == "upcoming":   # 這場對應的串還沒開：先顯示最新的一串，之後對應的串開了會自動換過去
                out, src = ptt_collect(start, lim, ptt_latest(now), cache)
        except Exception as e:
            print("PTT（直播中）暫停：", type(e).__name__, e, file=sys.stderr)
            return
        if out:
            write(f"ptt/{v['id']}.json", jdump({"src": src, "p": out}) + "\n")
    print(f"PTT（直播中／即將開始）：檢查 {len(live)} 場")


def update_ptt(m, state, now):
    """為已結束超過 3 小時的存檔，產生 ptt/<影片ID>.json：{"src":[串網址], "p":[[影片秒數, 推噓箭頭, 內文, 帳號ID, "月/日 時:分"], ...]}"""
    if state.get("ptt_ver") != PTT_VER:   # 格式更新：已處理清單作廢，重新慢慢補
        state["ptt"] = {}
        state["ptt_ver"] = PTT_VER
    done = state.setdefault("ptt", {})
    todo = sorted((x for x in m.values() if x.get("start") and x["id"] not in done
                   and parse_t(x["start"]) + timedelta(seconds=x.get("duration_sec", 0)) < now - timedelta(hours=3)),
                  key=lambda x: x["start"], reverse=True)
    cache, n = {}, 0
    os.makedirs(P("ptt"), exist_ok=True)
    for x in todo:
        start = parse_t(x["start"])
        span = x.get("duration_sec", 0)
        cands = ptt_cands(start)
        if len(set(cache) | {d for d, _ in cands}) > PTT_MAX_DAYS:
            continue                    # 這輪額度用完，留給下一輪
        try:
            picked, src = ptt_collect(start, span + 300, cands, cache)   # 開台前全留、到結束後 5 分鐘為止
        except Exception as e:
            print("PTT 暫停：", type(e).__name__, e, file=sys.stderr)
            break
        if picked:
            write(f"ptt/{x['id']}.json", jdump({"src": src, "p": picked}) + "\n")
        done[x["id"]] = len(picked)
        n += 1
    print(f"PTT：處理 {n} 支")


def hdx_page(chid, offset):
    """Holodex：某頻道的影片（新→舊）一頁，附 mentions（簡介提到的頻道）。"""
    time.sleep(0.4)
    q = urllib.parse.urlencode({"channel_id": chid, "include": "mentions", "limit": HDX_PAGE, "offset": offset,
                                "sort": "available_at", "order": "desc"})
    req = urllib.request.Request(HDX_API + "?" + q, headers={"X-APIKEY": HDX_KEY, "User-Agent": PTT_UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.load(r)
    return j if isinstance(j, list) else j.get("items", [])


def apply_collab(m, chid, vids):
    """把 Holodex 的 mentions 寫進影片（streams.json 的存檔，以及 live.json 的直播中／預約）：有提到其他 vtuber 頻道＝聯動。回傳有更新的支數。"""
    n = 0
    for v in vids:
        x = m.get(v.get("id"))
        if not x:
            continue
        ps = []
        for c in v.get("mentions") or []:
            if c.get("id") != chid and c.get("type") != "subber" and c.get("name") and c["name"] not in ps:
                ps.append(c["name"])
        if ps:
            if not x.get("collab") or x.get("partners") != ps:
                x["collab"], x["partners"] = True, ps
                n += 1
        elif x.pop("collab", None) is not None:
            x.pop("partners", None)
            n += 1
    return n


def update_collab(m, state, chids):   # m：影片 ID -> 影片（存檔與直播／預約都放進來）
    """每個頻道每次：先刷新最新一頁（新影片、剛改過的簡介），再從上次的進度往回補 HDX_PAGES 頁舊影片。
    進度存在 state["hdx"][頻道ID]（-1＝已補完）。Holodex 出錯只略過，不影響其他更新。"""
    if not HDX_KEY:
        print("Holodex：沒有 HOLODEX_KEY，略過聯動偵測")
        return
    cur = state.setdefault("hdx", {})
    n = pages = 0
    for chid in chids.values():
        off = cur.get(chid, HDX_PAGE)
        try:
            vids = hdx_page(chid, 0); pages += 1
            n += apply_collab(m, chid, vids)
            if len(vids) < HDX_PAGE:
                off = -1
            for _ in range(HDX_PAGES):
                if off < 0:
                    break
                vids = hdx_page(chid, off); pages += 1
                n += apply_collab(m, chid, vids)
                off = off + HDX_PAGE if len(vids) >= HDX_PAGE else -1
            cur[chid] = off
        except urllib.error.HTTPError as e:
            print(f"Holodex 錯誤 {e.code}，這個頻道略過", file=sys.stderr)
            if e.code in (401, 403):   # 金鑰有問題：不用繼續打
                break
        except Exception as e:
            print("Holodex 略過：", type(e).__name__, e, file=sys.stderr)
    print(f"Holodex：查 {pages} 頁，聯動標記更新 {n} 支")


def hdx_get(path, **q):
    time.sleep(0.6)
    req = urllib.request.Request(HDX_ROOT + path + "?" + urllib.parse.urlencode(q),
                                 headers={"X-APIKEY": HDX_KEY, "User-Agent": PTT_UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def holo_ids(state, now):
    """Hololive 成員的頻道 ID 名單，一天更新一次，存在 state["holo"]。"""
    today = now.strftime("%Y%m%d")
    c = state.get("holo") or {}
    if c.get("date") != today:
        ids, offset = [], 0
        while True:
            page = hdx_get("/channels", type="vtuber", org="Hololive", limit=100, offset=offset)
            ids += [x["id"] for x in page]
            if len(page) < 100:
                break
            offset += 100
        c = state["holo"] = {"date": today, "ids": sorted(ids)}
    return set(c["ids"])


def update_chat(m, state, chids, now):
    """存檔的成員留言（Holodex）：chat/<影片ID>.json = [[影片秒數, 名稱, 內文, 是否頻道主 0/1], ...]
    負的秒數是開台前待機室的留言。新的存檔優先，一次最多 CHAT_MAX 支；結束不到 48 小時的下次會再抓一次。"""
    if not HDX_KEY:
        return
    done = state.setdefault("chat", {})
    ended = lambda x: parse_t(x["start"]) + timedelta(seconds=x.get("duration_sec", 0))
    todo = sorted((x for x in m.values() if x.get("start") and x["id"] not in done
                   and x.get("ch") in chids and ended(x) < now - timedelta(hours=3)),
                  key=lambda x: x["start"], reverse=True)[:CHAT_MAX]
    if not todo:
        return
    holo = holo_ids(state, now)
    os.makedirs(P("chat"), exist_ok=True)
    n = 0
    for x in todo:
        owner = chids[x["ch"]]
        try:
            msgs = hdx_get(f"/videos/{x['id']}/chats", lang="en", verified=1, vtuber=1, moderator=0, limit=100000)
        except urllib.error.HTTPError as e:
            print(f"成員留言：Holodex 錯誤 {e.code}（{x['id']}）", file=sys.stderr)
            if e.code in (401, 403, 429):
                break
            continue
        except Exception as e:
            print("成員留言略過：", type(e).__name__, e, file=sys.stderr)
            continue
        rows = sorted(([int(float(c["video_offset"])), c.get("name", ""), c.get("message", ""),
                        int(c.get("channel_id") == owner)]
                       for c in msgs
                       if (c.get("channel_id") in holo or c.get("channel_id") == owner)
                       and not c.get("is_tl") and c.get("video_offset") is not None),
                      key=lambda r: r[0])
        if rows:
            write(f"chat/{x['id']}.json", jdump(rows) + "\n")
            n += 1
        if ended(x) < now - timedelta(hours=48):
            done[x["id"]] = len(rows)
    print(f"成員留言：查 {len(todo)} 支，{n} 支有留言")


def update_summary(m, state, now):
    """用 Gemini 看 YouTube 影片，替沒有 summary 的直播存檔寫摘要（新的優先；含歌回／MV；長片降低取樣率）。"""
    if not GEMINI_KEY:
        return
    if not (GEMINI_KEY.isascii() and GEMINI_KEY.strip().isprintable() and " " not in GEMINI_KEY.strip()):
        print("摘要：GEMINI_API_KEY 內容不是有效的金鑰（含中文或空白），請重新貼上", file=sys.stderr)
        return
    fail = state.setdefault("summary_fail", {})   # 影片 ID -> 失敗次數，滿 3 次就不再試
    todo = sorted((x for x in m.values() if x.get("start") and not x.get("summary") and x.get("duration_sec", 0) > 0 and fail.get(x["id"], 0) < 3
                   and parse_t(x["start"]) + timedelta(seconds=x["duration_sec"]) < now - timedelta(hours=3)),
                  key=lambda x: x["start"], reverse=True)
    used = n = tried = 0
    for x in todo:
        if tried >= SUMMARY_MAX:
            break
        if used and used + x["duration_sec"] > SUMMARY_HOURS * 3600:   # 每輪影片總時數上限（超長片單獨跑一輪）
            continue
        used += x["duration_sec"]
        tried += 1
        video = {"file_data": {"file_uri": "https://www.youtube.com/watch?v=" + x["id"]}}
        if x["duration_sec"] > 2 * 3600:   # 長片每 10 秒取一格畫面，避免超出單次上限
            video["video_metadata"] = {"fps": 0.1}
        body = {"contents": [{"parts": [
                    video,
                    {"text": "請用繁體中文寫這場直播的內容摘要，2 到 3 句、120 字以內。只寫影片中確實出現的內容，直接輸出摘要。標題：" + x["title"]}]}],
                "generationConfig": {"mediaResolution": "MEDIA_RESOLUTION_LOW"}}   # 低解析度比較省 token
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_KEY.strip()})
        try:
            for wait in (30, 90, None):   # 503 忙線：等一下再試，共 3 次
                try:
                    with urllib.request.urlopen(req, timeout=600) as r:
                        j = json.load(r)
                    break
                except urllib.error.HTTPError as e:
                    if e.code != 503 or wait is None:
                        raise
                    time.sleep(wait)
            text = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"] if not p.get("thought")).strip()
            if not text:
                raise ValueError("空白回應")
        except urllib.error.HTTPError as e:
            print(f"摘要：Gemini 錯誤 {e.code}（{x['id']}）{e.read().decode('utf-8', 'replace')[:200]}", file=sys.stderr)
            if e.code != 400:          # 額度、金鑰、模型名稱、伺服器問題：下次再試
                break
            fail[x["id"]] = fail.get(x["id"], 0) + 1
            continue
        except Exception as e:
            print("摘要略過：", type(e).__name__, e, file=sys.stderr)
            fail[x["id"]] = fail.get(x["id"], 0) + 1
            continue
        x["summary"] = text
        n += 1
    print(f"摘要：新增 {n} live:
        return
    os.makedirs(P("ptt"), exist_ok=True)
    cache = {}
    for v in live:
        start = parse_t(v["start"])
        try:
            lim = (now - start).total_seconds() + 300
            out, src = ptt_collect(start, lim, ptt_cands(start), cache)
            if not out and v.get("status") == "upcoming":   # 這場對應的串還沒開：先顯示最新的一串，之後對應的串開了會自動換過去
                out, src = ptt_collect(start, lim, ptt_latest(now), cache)
        except Exception as e:
            print("PTT（直播中）暫停：", type(e).__name__, e, file=sys.stderr)
            return
        if out:
            write(f"ptt/{v['id']}.json", jdump({"src": src, "p": out}) + "\n")
    print(f"PTT（直播中／即將開始）：檢查 {len(live)} 場")


def update_ptt(m, state, now):
    """為已結束超過 3 小時的存檔，產生 ptt/<影片ID>.json：{"src":[串網址], "p":[[影片秒數, 推噓箭頭, 內文, 帳號ID, "月/日 時:分"], ...]}"""
    if state.get("ptt_ver") != PTT_VER:   # 格式更新：已處理清單作廢，重新慢慢補
        state["ptt"] = {}
        state["ptt_ver"] = PTT_VER
    done = state.setdefault("ptt", {})
    todo = sorted((x for x in m.values() if x.get("start") and x["id"] not in done
                   and parse_t(x["start"]) + timedelta(seconds=x.get("duration_sec", 0)) < now - timedelta(hours=3)),
                  key=lambda x: x["start"], reverse=True)
    cache, n = {}, 0
    os.makedirs(P("ptt"), exist_ok=True)
    for x in todo:
        start = parse_t(x["start"])
        span = x.get("duration_sec", 0)
        cands = ptt_cands(start)
        if len(set(cache) | {d for d, _ in cands}) > PTT_MAX_DAYS:
            continue                    # 這輪額度用完，留給下一輪
        try:
            picked, src = ptt_collect(start, span + 300, cands, cache)   # 開台前全留、到結束後 5 分鐘為止
        except Exception as e:
            print("PTT 暫停：", type(e).__name__, e, file=sys.stderr)
            break
        if picked:
            write(f"ptt/{x['id']}.json", jdump({"src": src, "p": picked}) + "\n")
        done[x["id"]] = len(picked)
        n += 1
    print(f"PTT：處理 {n} 支")


def hdx_page(chid, offset):
    """Holodex：某頻道的影片（新→舊）一頁，附 mentions（簡介提到的頻道）。"""
    time.sleep(0.4)
    q = urllib.parse.urlencode({"channel_id": chid, "include": "mentions", "limit": HDX_PAGE, "offset": offset,
                                "sort": "available_at", "order": "desc"})
    req = urllib.request.Request(HDX_API + "?" + q, headers={"X-APIKEY": HDX_KEY, "User-Agent": PTT_UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.load(r)
    return j if isinstance(j, list) else j.get("items", [])


def apply_collab(m, chid, vids):
    """把 Holodex 的 mentions 寫進影片（streams.json 的存檔，以及 live.json 的直播中／預約）：有提到其他 vtuber 頻道＝聯動。回傳有更新的支數。"""
    n = 0
    for v in vids:
        x = m.get(v.get("id"))
        if not x:
            continue
        ps = []
        for c in v.get("mentions") or []:
            if c.get("id") != chid and c.get("type") != "subber" and c.get("name") and c["name"] not in ps:
                ps.append(c["name"])
        if ps:
            if not x.get("collab") or x.get("partners") != ps:
                x["collab"], x["partners"] = True, ps
                n += 1
        elif x.pop("collab", None) is not None:
            x.pop("partners", None)
            n += 1
    return n


def update_collab(m, state, chids):   # m：影片 ID -> 影片（存檔與直播／預約都放進來）
    """每個頻道每次：先刷新最新一頁（新影片、剛改過的簡介），再從上次的進度往回補 HDX_PAGES 頁舊影片。
    進度存在 state["hdx"][頻道ID]（-1＝已補完）。Holodex 出錯只略過，不影響其他更新。"""
    if not HDX_KEY:
        print("Holodex：沒有 HOLODEX_KEY，略過聯動偵測")
        return
    cur = state.setdefault("hdx", {})
    n = pages = 0
    for chid in chids.values():
        off = cur.get(chid, HDX_PAGE)
        try:
            vids = hdx_page(chid, 0); pages += 1
            n += apply_collab(m, chid, vids)
            if len(vids) < HDX_PAGE:
                off = -1
            for _ in range(HDX_PAGES):
                if off < 0:
                    break
                vids = hdx_page(chid, off); pages += 1
                n += apply_collab(m, chid, vids)
                off = off + HDX_PAGE if len(vids) >= HDX_PAGE else -1
            cur[chid] = off
        except urllib.error.HTTPError as e:
            print(f"Holodex 錯誤 {e.code}，這個頻道略過", file=sys.stderr)
            if e.code in (401, 403):   # 金鑰有問題：不用繼續打
                break
        except Exception as e:
            print("Holodex 略過：", type(e).__name__, e, file=sys.stderr)
    print(f"Holodex：查 {pages} 頁，聯動標記更新 {n} 支")


def hdx_get(path, **q):
    time.sleep(0.6)
    req = urllib.request.Request(HDX_ROOT + path + "?" + urllib.parse.urlencode(q),
                                 headers={"X-APIKEY": HDX_KEY, "User-Agent": PTT_UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def holo_ids(state, now):
    """Hololive 成員的頻道 ID 名單，一天更新一次，存在 state["holo"]。"""
    today = now.strftime("%Y%m%d")
    c = state.get("holo") or {}
    if c.get("date") != today:
        ids, offset = [], 0
        while True:
            page = hdx_get("/channels", type="vtuber", org="Hololive", limit=100, offset=offset)
            ids += [x["id"] for x in page]
            if len(page) < 100:
                break
            offset += 100
        c = state["holo"] = {"date": today, "ids": sorted(ids)}
    return set(c["ids"])


def update_chat(m, state, chids, now):
    """存檔的成員留言（Holodex）：chat/<影片ID>.json = [[影片秒數, 名稱, 內文, 是否頻道主 0/1], ...]
    負的秒數是開台前待機室的留言。新的存檔優先，一次最多 CHAT_MAX 支；結束不到 48 小時的下次會再抓一次。"""
    if not HDX_KEY:
        return
    done = state.setdefault("chat", {})
    ended = lambda x: parse_t(x["start"]) + timedelta(seconds=x.get("duration_sec", 0))
    todo = sorted((x for x in m.values() if x.get("start") and x["id"] not in done
                   and x.get("ch") in chids and ended(x) < now - timedelta(hours=3)),
                  key=lambda x: x["start"], reverse=True)[:CHAT_MAX]
    if not todo:
        return
    holo = holo_ids(state, now)
    os.makedirs(P("chat"), exist_ok=True)
    n = 0
    for x in todo:
        owner = chids[x["ch"]]
        try:
            msgs = hdx_get(f"/videos/{x['id']}/chats", lang="en", verified=1, vtuber=1, moderator=0, limit=100000)
        except urllib.error.HTTPError as e:
            print(f"成員留言：Holodex 錯誤 {e.code}（{x['id']}）", file=sys.stderr)
            if e.code in (401, 403, 429):
                break
            continue
        except Exception as e:
            print("成員留言略過：", type(e).__name__, e, file=sys.stderr)
            continue
        rows = sorted(([int(float(c["video_offset"])), c.get("name", ""), c.get("message", ""),
                        int(c.get("channel_id") == owner)]
                       for c in msgs
                       if (c.get("channel_id") in holo or c.get("channel_id") == owner)
                       and not c.get("is_tl") and c.get("video_offset") is not None),
                      key=lambda r: r[0])
        if rows:
            write(f"chat/{x['id']}.json", jdump(rows) + "\n")
            n += 1
        if ended(x) < now - timedelta(hours=48):
            done[x["id"]] = len(rows)
    print(f"成員留言：查 {len(todo)} 支，{n} 支有留言")


def update_summary(m, state, now):
    """用 Gemini 看 YouTube 影片，替沒有 summary 的直播存檔寫摘要（新的優先；含歌回／MV；長片降低取樣率）。"""
    if not GEMINI_KEY:
        return
    fail = state.setdefault("summary_fail", {})   # 影片 ID -> 失敗次數，滿 3 次就不再試
    todo = sorted((x for x in m.values() if x.get("start") and not x.get("summary") and x.get("duration_sec", 0) > 0 and fail.get(x["id"], 0) < 3
                   and parse_t(x["start"]) + timedelta(seconds=x["duration_sec"]) < now - timedelta(hours=3)),
                  key=lambda x: x["start"], reverse=True)
    used = n = tried = 0
    for x in todo:
        if tried >= SUMMARY_MAX:
            break
        if used and used + x["duration_sec"] > SUMMARY_HOURS * 3600:   # 每輪影片總時數上限（超長片單獨跑一輪）
            continue
        used += x["duration_sec"]
        tried += 1
        video = {"file_data": {"file_uri": "https://www.youtube.com/watch?v=" + x["id"]}}
        if x["duration_sec"] > 2 * 3600:   # 長片每 10 秒取一格畫面，避免超出單次上限
            video["video_metadata"] = {"fps": 0.1}
        body = {"contents": [{"parts": [
                    video,
                    {"text": "請用繁體中文寫這場直播的內容摘要，2 到 3 句、120 字以內。只寫影片中確實出現的內容，直接輸出摘要。標題：" + x["title"]}]}],
                "generationConfig": {"mediaResolution": "MEDIA_RESOLUTION_LOW"}}   # 低解析度比較省 token
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_KEY})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                j = json.load(r)
            text = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"] if not p.get("thought")).strip()
            if not text:
                raise ValueError("空白回應")
        except urllib.error.HTTPError as e:
            print(f"摘要：Gemini 錯誤 {e.code}（{x['id']}）{e.read().decode('utf-8', 'replace')[:200]}", file=sys.stderr)
            if e.code != 400:          # 額度、金鑰、模型名稱、伺服器問題：下次再試
                break
            fail[x["id"]] = fail.get(x["id"], 0) + 1
            continue
        except Exception as e:
            print("摘要略過：", type(e).__name__, e, file=sys.stderr)
            fail[x["id"]] = fail.get(x["id"], 0) + 1
            continue
        x["summary"] = text
        n += 1
    print(f"摘要：新增 {n} 支")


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
        # 還沒到開台前 10 分鐘：不打 YouTube API，但 24 小時內即將開始的場次仍然更新 PTT 推文（只打 PTT）
        soon = [v for v in pend.get("upcoming", []) if now - timedelta(hours=12) < parse_t(v["start"]) < now + timedelta(hours=24)]
        if soon:
            try:
                update_ptt_live(soon, now)
            except Exception as e:
                print("PTT（即將開始）略過：", type(e).__name__, e, file=sys.stderr)
        else:
            print("沒有需要查詢的直播，略過")   # 不打 API、不寫檔
        return
    state = read("state.json", {})
    state.setdefault("channels", {})
    seen = set(state.get("seen", []))   # 已確認結束／非直播的影片，之後不再查詢
    m = {v["id"]: v for v in read("streams.json", [])}
    prev_ids = set(m)                   # 更新前已有的歷史影片
    old_live = {v["id"] for v in pend.get("live", [])}
    old_up = {v["id"] for v in pend.get("upcoming", [])}
    old_rows = {v["id"]: v for v in pend.get("live", []) + pend.get("upcoming", [])}   # 輕量模式重建列時，沿用上次的聯動標記
    tracked = old_live | old_up         # 上次就在追蹤的直播／預約
    fresh = not prev_ids and not tracked   # 第一次執行：不產生新聞，避免一次洗版
    events = []                         # (種類, 影片, 頻道)

    owner = {}                          # 影片 ID -> 頻道名稱
    chids = {}                          # 頻道名稱 -> UC 頻道 ID（給 Holodex 用）
    members = []                        # 頻道名稱＋頭像，給網頁用
    if full:
        for h, override in load_channels():
            c = resolve(h, state)
            if not c:
                continue
            if override:
                c["name"] = override
            members.append({"name": c["name"], "avatar": c.get("avatar", "")})
            chids[c["name"]] = "UC" + c["uploads"][2:]   # 上傳清單 ID 就是頻道 ID 把 UC 換成 UU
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
        if old_rows.get(v["id"], {}).get("collab"):
            row["collab"], row["partners"] = True, old_rows[v["id"]].get("partners", [])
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
                       "upload_date": ymd(v["start"]), "duration_sec": v["duration_sec"], "start": v["start"], "summary": ""}
                if is_music(v["title"], v["cat"]):
                    new["music"] = True
                merged = {**m.get(v["id"], {}), **new}
                for k in ("summary", "music"):          # 手動填的摘要／音樂標記不被覆蓋
                    if k in m.get(v["id"], {}):
                        merged[k] = m[v["id"]][k]
                m[v["id"]] = merged
    miss = [i for i, x in m.items() if "start" not in x][:200] if full else []   # 舊資料補上開台時間（PTT 對時用）
    for d in (details(miss) if miss else []):
        if d["status"] == "none":
            m[d["id"]]["start"] = d["start"]
    for x in m.values():                # 舊資料補上音樂標記（只補沒有 music 欄位的；手動寫 false 的不動）
        if "music" not in x and is_music(x.get("title")):
            x["music"] = True
    if full:
        try:                            # 聯動偵測失敗不該讓整個更新失敗
            update_collab({**m, **{r["id"]: r for r in live + upcoming}}, state, chids)
        except Exception as e:
            print("聯動偵測略過：", type(e).__name__, e, file=sys.stderr)
        try:
            update_chat(m, state, chids, now)
        except Exception as e:
            print("成員留言略過：", type(e).__name__, e, file=sys.stderr)
        try:
            update_summary(m, state, now)
        except Exception as e:
            print("摘要略過：", type(e).__name__, e, file=sys.stderr)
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

    try:                                 # 直播中＋24 小時內即將開始：不分完整／輕量模式，每次都更新推文（串還沒開就什麼都不寫）
        soon = [v for v in upcoming if parse_t(v["start"]) - now < timedelta(hours=24)]
        update_ptt_live(live + soon, now)
    except Exception as e:
        print("PTT（直播中）略過：", type(e).__name__, e, file=sys.stderr)
    if full:
        try:
            update_ptt(m, state, now)
        except Exception as e:           # PTT 失敗不該讓整個更新失敗
            print("PTT 略過：", type(e).__name__, e, file=sys.stderr)

    state["seen"] = sorted(seen)
    write("state.json", dump(state) + "\n")
    print(f"查詢 {len(ids)} 支；直播中 {len(live)}、預約 {len(upcoming)}、歷史 {len(hist)}、新聞 +{len(events) if not fresh else 0}")


if __name__ == "__main__":
    main()
