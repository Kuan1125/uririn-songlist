"""
從 config.json 指定的 YouTube 頻道抓取直播紀錄與歌單時間軸，更新 streams.json / songs.json。

兩種抓法，自動選擇：
  * 沒有金鑰（預設）：用 yt-dlp，不用申請任何東西。先執行一次  pip install -U yt-dlp
  * 有金鑰：設定環境變數 YT_API_KEY，或在專案資料夾放一個 api_key.txt，就會改用 YouTube Data API（比較快）

用法：
  python scripts/update_from_youtube.py                    # 只處理新直播
  python scripts/update_from_youtube.py --refresh VIDEO_ID # 重抓某一場的歌單
  python scripts/update_from_youtube.py --full             # 重抓全部（手動歌曲會保留）
  python scripts/update_from_youtube.py --use-ytdlp        # 有金鑰也強制用 yt-dlp
  python scripts/update_from_youtube.py --dry-run          # 只看結果，不寫入

規則：
  * 已存在的直播不會被覆蓋，所以你手動修改過的 songs.json 內容會保留。
  * 歌曲加上 "manual": true 的，即使 --refresh / --full 也不會被刪除。
  * 歌單來源：先看影片說明欄，時間軸行數不足再看熱門留言（挑時間軸最多的一則）。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
API = "https://www.googleapis.com/youtube/v3/"

# 每個來源都回傳同樣格式的影片紀錄：
#   {"id", "title", "description", "start": datetime(UTC), "duration": 秒數或 None,
#    "kind": "stream" | "video" | "pending"}
#   kind = pending 代表預定中或直播中，這次先跳過


def _utc(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


# ---------------------------------------------------------------- 來源一：YouTube Data API


class ApiSource:
    name = "YouTube API"

    def __init__(self, key):
        self.key = key
        self.calls = 0
        self.done_scans = set()
        self.members_only = []

    def get(self, endpoint, **params):
        params["key"] = self.key
        url = API + endpoint + "?" + urllib.parse.urlencode(params)
        self.calls += 1
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if endpoint == "commentThreads" and e.code in (403, 404):
                return {"items": []}  # 留言關閉或不可讀
            raise SystemExit(f"YouTube API 錯誤 {e.code} ({endpoint})：{body[:400]}")

    def channel(self, ch):
        if ch.get("id"):
            res = self.get("channels", part="snippet,contentDetails", id=ch["id"])
        else:
            res = self.get("channels", part="snippet,contentDetails", forHandle=_handle(ch))
        items = res.get("items") or []
        if not items:
            raise SystemExit(f"找不到頻道：{ch}")
        it = items[0]
        return it["snippet"]["title"], it["contentDetails"]["relatedPlaylists"]["uploads"]

    def list_ids(self, ch, skip, since, include_videos, video_filter=None, vod=False, scanned=(), latest=60):
        """回傳 (頻道名, 待處理 ids, 不用處理的 ids)。上傳清單掃過一次後，之後只看到沒有新影片的那頁為止。"""
        title, playlist = self.channel(ch)
        ids, token, quick = [], None, playlist in scanned
        while True:
            p = dict(part="contentDetails", playlistId=playlist, maxResults=50)
            if token:
                p["pageToken"] = token
            res = self.get("playlistItems", **p)
            new_here = 0
            for it in res.get("items", []):
                vid = it["contentDetails"]["videoId"]
                pub = it["contentDetails"].get("videoPublishedAt", "")
                if since and pub and pub[:10] < since:
                    self.done_scans.add(playlist)
                    return title, ids, []
                if vid not in skip:
                    ids.append(vid)
                    new_here += 1
            token = res.get("nextPageToken")
            if not token:
                self.done_scans.add(playlist)
                return title, ids, []
            if quick and new_here == 0:
                return title, ids, []

    def records(self, ids, since):
        for i in range(0, len(ids), 50):
            res = self.get("videos", part="snippet,liveStreamingDetails,contentDetails", id=",".join(ids[i : i + 50]))
            for v in res.get("items", []):
                sn, live = v["snippet"], v.get("liveStreamingDetails") or {}
                if sn.get("liveBroadcastContent", "none") != "none":
                    kind = "pending"
                else:
                    kind = "stream" if live.get("actualStartTime") else "video"
                yield {
                    "id": v["id"],
                    "title": sn["title"],
                    "description": sn.get("description", ""),
                    "start": _utc(live.get("actualStartTime") or sn["publishedAt"]),
                    "duration": iso_duration(v.get("contentDetails", {}).get("duration", "")),
                    "channel": sn.get("channelTitle", ""),
                    "channelId": sn.get("channelId", ""),
                    "kind": kind,
                }

    def search(self, query, n):
        """搜尋影片（新到舊），回傳 [{id, title, channel, channelId, duration}]。每次搜尋花 100 單位額度。"""
        res = self.get("search", part="snippet", q=query, type="video", order="date", maxResults=max(1, min(n, 50)))
        return [{"id": it["id"]["videoId"], "title": it["snippet"]["title"], "channel": it["snippet"]["channelTitle"],
                 "channelId": it["snippet"]["channelId"], "duration": None}
                for it in res.get("items", []) if it.get("id", {}).get("videoId")]

    def comments(self, vid, n):
        res = self.get("commentThreads", part="snippet", videoId=vid, order="relevance",
                       maxResults=max(1, min(n, 100)), textFormat="plainText")
        return [it["snippet"]["topLevelComment"]["snippet"].get("textOriginal", "")
                for it in res.get("items", [])]


def iso_duration(s):
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", s or "")
    if not m or not any(m.groups()):
        return None
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + se


def _handle(ch):
    h = (ch.get("handle") or "").strip()
    if not h:
        raise SystemExit("config.json 的 channels 每一項都要有 handle 或 id")
    return h if h.startswith("@") else "@" + h


# ---------------------------------------------------------------- 來源二：yt-dlp（不用金鑰）


class YtDlpError(Exception):
    pass


def find_ytdlp_exe():
    """找獨立執行檔版的 yt-dlp：專案資料夾、scripts 資料夾、或系統 PATH。"""
    names = ["yt-dlp.exe", "yt-dlp", "yt-dlp_x86.exe", "yt-dlp_macos"]
    for folder in (ROOT, ROOT / "scripts", Path.home() / "Downloads"):
        for n in names:
            f = folder / n
            if f.is_file():
                return str(f)
    for n in ("yt-dlp", "yt-dlp.exe"):
        found = shutil.which(n)
        if found:
            return found
    return None


class YtDlpSource:
    name = "yt-dlp"

    def __init__(self, cfg):
        self.yt_dlp = self.exe = None
        try:
            import yt_dlp
            self.yt_dlp = yt_dlp
            self.Err = yt_dlp.utils.DownloadError
            how = "Python 套件"
        except ImportError:
            self.exe = find_ytdlp_exe()
            if not self.exe:
                py = sys.executable
                raise SystemExit(
                    "找不到 yt-dlp。\n"
                    f"目前用的 Python 是：{py}\n"
                    "請在終端機執行下面這行（整行複製，包含引號），裝到這個 Python 裡：\n"
                    f'  "{py}" -m pip install -U yt-dlp\n'
                    "或者：把下載好的 yt-dlp.exe（Mac 是 yt-dlp）放進這個專案資料夾。\n"
                    "也可以改用 YouTube API 金鑰（放 api_key.txt）。"
                )
            self.Err = YtDlpError
            how = f"執行檔 {self.exe}"
        print(f"yt-dlp 來源：{how}")
        self.calls = 0
        self.delay = float(cfg.get("requestDelay", 1.0))
        self.base = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "ignore_no_formats_error": True,  # 只要資料，不需要影片格式
            "noprogress": True,
        }
        self.browser = (cfg.get("cookiesFromBrowser") or "").strip()
        if self.browser:  # 會限直播需要登入：讀取瀏覽器的 YouTube 登入狀態
            self.base["cookiesfrombrowser"] = (self.browser,)
        self.flat_titles = {}
        self.done_scans = set()
        self.members_only = []

    def _info(self, url, **extra):
        self.calls += 1
        if self.yt_dlp:
            with self.yt_dlp.YoutubeDL({**self.base, **extra}) as ydl:
                return ydl.extract_info(url, download=False)
        # 執行檔模式：yt-dlp -J 會把資料以 JSON 印出來
        cmd = [self.exe, "-J", "--skip-download", "--ignore-no-formats-error", "--no-warnings", "--no-progress"]
        if extra.get("extract_flat"):
            cmd.append("--flat-playlist")
        if extra.get("playlistend"):
            cmd += ["--playlist-end", str(extra["playlistend"])]
        if extra.get("getcomments"):
            yt_args = extra["extractor_args"]["youtube"]
            cmd += ["--write-comments", "--extractor-args",
                    "youtube:max_comments=" + ",".join(yt_args["max_comments"]) + ";comment_sort=top"]
        if self.browser:
            cmd += ["--cookies-from-browser", self.browser]
        r = subprocess.run(cmd + [url], capture_output=True)
        out = r.stdout.decode("utf-8", "replace").strip()
        if r.returncode != 0 or not out:
            raise YtDlpError(r.stderr.decode("utf-8", "replace").strip()[-500:] or f"yt-dlp 結束代碼 {r.returncode}")
        return json.loads(out.splitlines()[-1] if not out.startswith("{") else out)

    def list_ids(self, ch, skip, since, include_videos, video_filter=None, vod=False, scanned=(), latest=60):
        """streams 分頁全部；videos 分頁只收 include_videos 或標題符合 video_filter（翻唱）的。
        vod=True（Twitch VOD 存檔頻道）：只看 videos 分頁，全部當直播候選。
        分頁完整掃過一次後（記在 scanned），之後只看最新 latest 部。"""
        root = (f"https://www.youtube.com/channel/{ch['id']}" if ch.get("id")
                else f"https://www.youtube.com/{_handle(ch)}")
        title, ids, rejected = "", [], []
        self.stream_tab = set()
        tabs = ["videos"] if vod else ["streams"] + (["videos"] if include_videos or video_filter else [])
        for tab in tabs:
            key = f"{ch.get('id') or _handle(ch)}/{tab}"
            extra = {"playlistend": latest} if key in scanned and latest else {}
            try:
                info = self._info(f"{root}/{tab}", extract_flat="in_playlist", **extra)
                if not extra:
                    self.done_scans.add(key)
            except self.Err as e:
                print(f"  （{tab} 分頁讀取失敗：{str(e)[:120]}）")
                continue
            title = title or info.get("channel") or info.get("uploader") or info.get("title", "")
            for e in info.get("entries") or []:
                vid = e.get("id")
                if not vid or vid in skip or vid in ids:
                    continue
                if tab == "videos" and not vod and not include_videos and not (video_filter and video_filter(e.get("title", ""))):
                    rejected.append(vid)  # 一般影片，記下來之後就不用再看
                    continue
                ids.append(vid)
                self.flat_titles[vid] = e.get("title", "")
                if tab == "streams" or vod:
                    self.stream_tab.add(vid)
        return title, ids, rejected

    def records(self, ids, since):
        too_old = False
        for n, vid in enumerate(ids, 1):
            if too_old and vid in self.stream_tab:
                continue
            if n > 1 and self.delay:
                time.sleep(self.delay)
            if n % 10 == 0:
                print(f"  …已讀取 {n}/{len(ids)}", flush=True)
            try:
                info = self._info(f"https://www.youtube.com/watch?v={vid}")
            except self.Err as e:
                msg = str(e)
                is_member = bool(re.search(r"member|join this channel|會員", msg, re.I))
                if is_member:
                    self.members_only.append(vid)
                why = "會員限定（之後不再重試，除非設定 cookiesFromBrowser）" if is_member else msg[:100]
                print(f"  略過 {vid}「{self.flat_titles.get(vid, '')[:30]}」：{why}")
                continue
            status = info.get("live_status") or "not_live"
            ts = info.get("release_timestamp") or info.get("timestamp")
            avail = info.get("availability") or ""
            stub = (str(info.get("title") or "").startswith("youtube video #")
                    or (not ts and not info.get("upload_date") and not info.get("channel_id")))
            if stub or avail in ("private", "needs_auth", "subscriber_only", "premium_only"):
                if avail in ("subscriber_only", "needs_auth"):
                    self.members_only.append(vid)
                why = {"private": "私人影片", "subscriber_only": "會員限定", "needs_auth": "需要登入"}.get(avail, "讀不到（可能已刪除或設為私人）")
                print(f"  略過 {vid}「{self.flat_titles.get(vid, '')[:30]}」：{why}")
                continue
            if ts:
                start = datetime.fromtimestamp(ts, tz=timezone.utc)
            elif info.get("upload_date"):
                start = datetime.strptime(info["upload_date"], "%Y%m%d").replace(tzinfo=timezone.utc)
            else:
                start = datetime.now(timezone.utc)
            if since and start.strftime("%Y-%m-%d") < since:
                if not too_old:
                    print(f"  已到 sinceDate（{since}），更早的直播不抓。")
                too_old = True
                continue
            yield {
                "id": vid,
                "title": info.get("title") or self.flat_titles.get(vid, ""),
                "description": info.get("description") or "",
                "start": start,
                "duration": info.get("duration"),
                "channel": info.get("channel") or info.get("uploader") or "",
                "channelId": info.get("channel_id") or "",
                "kind": ("pending" if status in ("is_live", "is_upcoming")
                         else "stream" if status in ("was_live", "post_live") else "video"),
            }

    def search(self, query, n):
        """搜尋影片（新到舊），回傳 [{id, title, channel, channelId, duration}]。"""
        url = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": query, "sp": "CAI="})
        try:
            info = self._info(url, extract_flat="in_playlist", playlistend=int(n))
        except Exception as e:  # 搜尋失敗不影響其他更新
            print(f"  （搜尋「{query}」失敗，這次先略過：{str(e)[:120]}）")
            return []
        return [{"id": e.get("id"), "title": e.get("title") or "", "channel": e.get("channel") or e.get("uploader") or "",
                 "channelId": e.get("channel_id") or "", "duration": e.get("duration")}
                for e in info.get("entries") or [] if e.get("id")]

    def comments(self, vid, n):
        try:
            info = self._info(
                f"https://www.youtube.com/watch?v={vid}",
                getcomments=True,
                extractor_args={"youtube": {"max_comments": [str(n), str(n), "0", "0"],
                                            "comment_sort": ["top"]}},
            )
        except self.Err:
            return []
        return [c.get("text", "") for c in info.get("comments") or [] if c.get("parent", "root") == "root"]


# ---------------------------------------------------------------- 時間軸解析

TS_RE = re.compile(
    r"^\s*(?:[#\d]{1,3}[.)、:]\s+)?[\[(（【]?"
    r"(?P<ts>(?:\d{1,2}[:：])?\d{1,2}[:：]\d{2})"
    r"[\])）】]?\s*(?P<rest>.*)$"
)
SEP_RE = re.compile(r"\s+[/／]\s*|\s*[/／]\s+|\s+[-–—]\s+|\s+by\s+|\s*[｜|]\s*", re.I)
LEAD_RE = re.compile(r"^[\s\-–—~～:：|｜.・•▶►♪♫🎵🎶🎤]+")
SKIP_WORDS = re.compile(
    r"^(開台|開場|開始|待機|オープニング|opening|op|start|雜談|雑談|freetalk|talk|ending|ed|"
    r"エンディング|結尾|收尾|休息|break|end|おわり|終わり|告知|お知らせ|スパチャ|superchat|"
    r"sc|感謝|お礼|乾杯|閒聊|聊天|自我介紹|自己紹介|tuning|調音|試音|mic ?check)\b",
    re.I,
)


def ts_to_seconds(ts):
    parts = [int(x) for x in re.split(r"[:：]", ts)]
    s = 0
    for p in parts:
        s = s * 60 + p
    return s


def parse_timestamps(text):
    """回傳 [(秒數, 曲名, 歌手, 原始行)]，略過「開台」「雜談」等非歌曲行。"""
    rows = []
    for line in (text or "").splitlines():
        m = TS_RE.match(line)
        if not m:
            continue
        rest = LEAD_RE.sub("", m.group("rest")).strip()
        rest = re.sub(r"^\d{1,3}[.)、]\s*", "", rest)  # 去掉曲序編號
        rest = re.sub(r"\s+\d{1,2}[:：]\d{2}(?:[:：]\d{2})?\s*$", "", rest)  # 去掉結束時間
        if not rest or SKIP_WORDS.match(rest):
            continue
        name, artist = split_name_artist(rest)
        if not name:
            continue
        rows.append((ts_to_seconds(m.group("ts")), name, artist, line.strip()))
    return rows


def split_name_artist(s):
    s = s.strip()
    parts = SEP_RE.split(s, maxsplit=1)
    if len(parts) == 2:
        name, artist = parts[0].strip(), parts[1].strip()
    else:
        # 曲名「歌手」或 曲名(歌手)
        m = re.match(r"^(.+?)\s*[「『(（](.+?)[」』)）]\s*$", s)
        name, artist = (m.group(1), m.group(2)) if m else (s, "")
    name = name.strip(" 　「」『』\"'")
    artist = artist.strip(" 　「」『』\"'")
    return name, artist


def guess_lang(name, artist=""):
    text = name + " " + artist
    if re.search(r"[぀-ヿ]", text):
        return "日文"
    if re.search(r"[가-힯]", text):
        return "韓文"
    if re.search(r"[一-鿿]", name):
        return "中文"
    if re.search(r"[A-Za-z]", name):
        return "英文"
    return "其他"


def catalog_id(name, artist):
    key = unicodedata.normalize("NFKC", name).lower()
    key = re.sub(r"[\s\W_]+", "", key)
    return key or name


# ---------------------------------------------------------------- 主流程


load_json = common.load_json
save_json = common.save_json


# Windows 的 Python 常常沒有時區資料（tzdata），這些常用時區直接用固定時差
_FIXED_TZ = {"Asia/Taipei": 8, "Asia/Hong_Kong": 8, "Asia/Shanghai": 8, "Asia/Singapore": 8,
             "Asia/Kuala_Lumpur": 8, "Asia/Manila": 8, "Asia/Tokyo": 9, "Asia/Seoul": 9, "UTC": 0}
_tz_cache = {}


def get_tz(name):
    if name not in _tz_cache:
        tzobj = None
        if ZoneInfo:
            try:
                tzobj = ZoneInfo(name)
            except Exception:
                tzobj = None
        if tzobj is None:
            hours = _FIXED_TZ.get(name)
            if hours is None:
                print(f"（找不到時區 {name}，改用 UTC+8。可以執行 pip install tzdata 解決）")
                hours = 8
            tzobj = timezone(timedelta(hours=hours))
        _tz_cache[name] = tzobj
    return _tz_cache[name]


def to_local(dt, tz):
    if isinstance(dt, str):
        dt = _utc(dt)
    return dt.astimezone(get_tz(tz or "Asia/Taipei"))


DATE_RE = re.compile(r"(20\d\d)\s*[./\-年]\s*(\d{1,2})\s*[./\-月]\s*(\d{1,2})")
MD_RE = re.compile(r"(?<![\d/.:])(\d{1,2})\s*(?:/|月)\s*(\d{1,2})(?:\s*日)?(?![\d/.:])")


def date_in_text(text, upload):
    """在標題或說明欄找直播日期，有找到就用它。
    認得 2025/11/03、2025-11-03、2025.11.03、2025年11月3日；沒寫年份的 11/3、11月3日 也可以（年份從上傳日推）。
    要在上傳日之前 120 天內才算，避免把「下次直播 12/25」之類的未來日期當成直播日。"""
    text = text or ""

    def ok(y, m, d):
        try:
            dt = upload.replace(year=int(y), month=int(m), day=int(d))
        except ValueError:
            return None
        return dt if 0 <= (upload.date() - dt.date()).days <= 120 else None

    for y, m, d in DATE_RE.findall(text):
        dt = ok(y, m, d)
        if dt:
            return dt
    for m, d in MD_RE.findall(text):
        for y in (upload.year, upload.year - 1):  # 12 月的直播在 1 月才上傳
            dt = ok(y, m, d)
            if dt:
                return dt
    return None


def detect_tags(title, desc, rules):
    hay = title.lower()
    return [tag for tag, kws in rules.items() if any(k.lower() in hay for k in kws)]


def pick_setlist(desc, comments, min_lines):
    best, src = parse_timestamps(desc), "description"
    if len(best) >= min_lines:
        return best, src
    for c in comments:
        rows = parse_timestamps(c)
        if len(rows) > len(best):
            best, src = rows, "comment"
    return (best, src) if len(best) >= min_lines else ([], "")


# ---------------------------------------------------------------- 精華片段

INLINE_TS = re.compile(r"(?<![\d:：])((?:\d{1,2}[:：])?\d{1,2}[:：]\d{2})(?![\d:：])")
TRIM_RE = re.compile(r"^[\s\-–—~～:：|｜.・•▶►\[\]()（）【】]+|[\s\-–—~～:：|｜\[\]()（）【】]+$")


def _clean_label(s):
    s = TRIM_RE.sub("", INLINE_TS.sub(" ", s)).strip()
    return re.sub(r"\s{2,}", " ", s)


def parse_moments(text, inline=True):
    """從一段文字找出 (秒數, 說明)。inline=True 時，句子中間的時間點也算（留言常這樣寫）。"""
    lines = [l for l in (text or "").splitlines() if l.strip()]
    plain = [l.strip() for l in lines if not INLINE_TS.search(l)]
    out = []
    for line in lines:
        if inline:
            found = INLINE_TS.findall(line)
        else:
            m = TS_RE.match(line)
            found = [m.group("ts")] if m else []
        if not found:
            continue
        label = _clean_label(line)
        if not label and plain:  # 只有時間沒有說明 → 用同一則留言的其他文字
            label = _clean_label(" ".join(plain))
        for ts in found:
            sec = ts_to_seconds(ts)
            if sec < 24 * 3600:
                out.append((sec, (label or "（沒有說明）")[:80]))
    return out


def pick_moments(desc, comments, min_desc_lines, limit=80):
    rows = parse_moments(desc, inline=False)
    if len(rows) >= min_desc_lines:
        return rows[:limit], "description"
    merged = []
    for c in comments:
        merged += parse_moments(c)
    merged.sort()
    kept = []
    for sec, label in merged:  # 5 秒內的重複時間點只留第一個
        if kept and sec - kept[-1][0] < 5:
            continue
        kept.append((sec, label))
    return kept[:limit], "comment" if kept else ""


# ---------------------------------------------------------------- 翻唱 / 原創

ORIGINAL_WORDS = ("原創", "original", "オリジナル", "原唱")


def kw_match(title, words):
    t = title.lower()
    return any(w.lower() in t for w in words)


def cover_name(title):
    """從影片標題猜曲名：拿掉【】[]括號與 cover / 翻唱 等字，取 / 前面那段。"""
    t = re.sub(r"[【\[［(（「『].*?[】\]］)）」』]", " ", title)
    t = re.sub(r"(?i)\s(ft|feat)\.?\s?.*$", " ", t)  # 「ft.幽李鈴」「feat. 某某」之後都不是曲名
    t = re.sub(r"(?i)\b(cover(ed)? by|covered|cover|mv|full ver\.?|short ver\.?)\b|翻唱|歌ってみた|原創|オリジナル曲?", " ", t)
    t = re.split(r"\s*[／｜|]\s*|\s+/\s*|\s*/\s+|\s+-\s+", t.strip())[0]
    t = re.sub(r"\s{2,}", " ", t).strip(" -_/／|｜#")
    return t or title


def read_key():
    key = os.environ.get("YT_API_KEY", "").strip()
    f = ROOT / "api_key.txt"
    if not key and f.exists():
        key = f.read_text("utf-8").strip()
    return key


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="重新處理所有影片")
    ap.add_argument("--refresh", nargs="*", default=[], help="重新抓取指定影片 ID 的歌單")
    ap.add_argument("--use-ytdlp", action="store_true", help="有金鑰也改用 yt-dlp")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--queue-only", action="store_true", help="只處理已確認的合作影片（網頁的「立即抓取」用）")
    args = ap.parse_args()

    cfg = load_json(ROOT / "config.json", {})
    tz = cfg.get("timezone", "Asia/Taipei")
    tag_rules = cfg.get("streamTags", {})
    song_tags = set(cfg.get("songStreamTags", []))
    min_lines = int(cfg.get("minTimestampLines", 3))
    n_comments = int(cfg.get("commentsToScan", 20))
    n_hl_comments = int(cfg.get("highlightCommentsToScan", 50))
    hl_tags = set(cfg.get("highlightStreamTags", []))  # 空 = 歌回以外的直播都抓
    since = cfg.get("sinceDate") or None

    key = "" if args.use_ytdlp else read_key()
    src_api = ApiSource(key) if key else YtDlpSource(cfg)
    print(f"使用 {src_api.name} 抓取資料")

    DATA = common.data_dir(ROOT)
    common.migrate_old_layout(ROOT)
    if not args.dry_run:
        b = common.backup(ROOT)
        if b:
            print(f"已備份目前的資料到 {b.relative_to(ROOT)}")
    sdata = load_json(DATA / "streams.json", {"streams": {}, "streamYears": []})
    gdata = load_json(DATA / "songs.json", {"songs": {}})
    streams = {k: v for k, v in sdata.get("streams", {}).items() if not v.get("sample")}
    songs = [dict(s, lang=lang) for lang, lst in gdata.get("songs", {}).items()
             for s in lst if not s.get("sample")]

    hdata = load_json(DATA / "highlights.json", {"highlights": []})
    highlights = [h for h in hdata.get("highlights", []) if not h.get("sample")]

    cdata = load_json(DATA / "covers.json", {"covers": []})
    covers = {c["id"]: c for c in cdata.get("covers", []) if not c.get("sample")}
    # 掃描紀錄：看過但不需要的影片、會限影片、已經完整掃過的分頁
    state = load_json(DATA / "scan_state.json", {})
    seen = set(state.get("seen", [])) | set(cdata.get("seen", []))
    members_only = set(state.get("membersOnly", []))
    scanned = set(state.get("scanned", []))
    deleted = set(state.get("deleted", []))  # 在網頁上刪掉的歌曲 / 片段，不再自動加回
    retry_members = bool((cfg.get("cookiesFromBrowser") or "").strip())
    latest = int(cfg.get("scanLatest", 60))
    min_vod = int(cfg.get("minVodMinutes", 20)) * 60
    fetch_covers = cfg.get("fetchCovers", True)
    cover_kw = cfg.get("coverKeywords", ["cover", "翻唱", "歌ってみた", "原創", "original", "オリジナル", "MV"])
    max_cover = int(cfg.get("maxCoverMinutes", 15)) * 60
    video_filter = (lambda t: kw_match(t, cover_kw)) if fetch_covers else None

    refresh = set(args.refresh)
    new_count = song_count = hl_count = cover_count = 0

    # 合作影片：別人頻道上有她的翻唱或直播
    collabs = load_json(DATA / "collabs.json", {})
    for k in ("queue", "pending", "rejected", "done", "failed"):
        collabs.setdefault(k, [])

    # 之前版本把讀不到的影片存成「youtube video #ID」的空殼，這裡清掉
    stubs = {k for k, v in streams.items() if str(v.get("title", "")).startswith("youtube video #")}
    stubs |= {k for k, c in covers.items() if str(c.get("title", "")).startswith("youtube video #")}
    if stubs:
        for k in stubs:
            was_collab = streams.get(k, covers.get(k, {})).get("collab")
            streams.pop(k, None)
            covers.pop(k, None)
            if was_collab:
                collabs["done"] = [x for x in collabs["done"] if x != k]
                if k not in collabs["failed"]:
                    collabs["failed"].append(k)
            else:
                seen.add(k)
        songs = [x for x in songs if x.get("streamId") not in stubs]
        highlights = [h for h in highlights if h.get("streamId") not in stubs]
        print(f"已移除 {len(stubs)} 筆讀不到的影片（私人或已刪除）")
    own_ids = set(state.get("ownChannelIds", [])) | {c["id"] for c in cfg.get("channels", []) if c.get("id")}
    own_names = {c.get("name", "") for c in cfg.get("channels", [])} - {""}

    def known(vid):
        return (vid in streams or vid in covers or vid in collabs["done"] or vid in collabs["rejected"]
                or any(q["id"] == vid for q in collabs["queue"]) or any(p["id"] == vid for p in collabs["pending"]))

    def process_timeline(vid, rec):
        """抓歌單（歌回）或精華片段（其他直播）。"""
        nonlocal songs, highlights, song_count, hl_count
        streams[vid]["parsed"] = True
        stags = set(streams[vid]["tags"])
        desc = rec["description"]
        if song_tags and not (song_tags & stags):
            # ---- 不是歌回：抓精華片段
            if hl_tags and not (hl_tags & stags):
                return
            comments = []
            if len(parse_moments(desc, inline=False)) < min_lines and n_hl_comments > 0:
                comments = src_api.comments(vid, n_hl_comments)
            rows, src = pick_moments(desc, comments, min_lines)
            if not rows:
                return
            highlights = [h for h in highlights if h.get("streamId") != vid or h.get("manual")]
            manual = {h.get("timeSeconds") for h in highlights if h.get("streamId") == vid}
            for i, (sec, text) in enumerate(rows, 1):
                if sec in manual or f"{vid}-h{i:02d}" in deleted:
                    continue
                highlights.append({"id": f"{vid}-h{i:02d}", "streamId": vid, "timeSeconds": sec, "text": text, "source": src})
                hl_count += 1
            print(f"    ✦ 精華片段 {len(rows)} 個（來源：{'說明欄' if src == 'description' else '留言'}）")
            return

        comments = []
        if len(parse_timestamps(desc)) < min_lines and n_comments > 0:
            comments = src_api.comments(vid, n_comments)
        rows, src = pick_setlist(desc, comments, min_lines)
        if not rows:
            print("    （找不到時間軸，歌單留空）")
            return
        songs = [x for x in songs if x.get("streamId") != vid or x.get("manual")]
        manual = {x.get("timeSeconds") for x in songs if x.get("streamId") == vid}
        used = {x["id"] for x in songs}
        for i, (sec, name, artist, _raw) in enumerate(sorted(rows), 1):
            sid = f"{vid}-{i:02d}"
            if sec in manual or sid in deleted:
                continue
            songs.append({
                "id": sid + ("a" if sid in used else ""), "streamId": vid, "timeSeconds": sec,
                "name": name, "artist": artist, "lang": guess_lang(name, artist), "tags": [],
                "url": f"https://www.youtube.com/watch?v={vid}&t={sec}s", "note": "",
                "catalogId": catalog_id(name, artist), "source": src,
            })
            song_count += 1
        print(f"    ✓ 歌單 {len(rows)} 首（來源：{'說明欄' if src == 'description' else '留言'}）")

    try:
        for ch_cfg in ([] if args.queue_only else cfg.get("channels", [])):
            vod = bool(ch_cfg.get("vod"))
            ch_covers = ch_cfg.get("fetchCovers", fetch_covers and not vod)
            skip = set() if args.full else (
                {k for k in streams if k not in refresh} | seen | set(covers)
                | (set() if retry_members else members_only)) - refresh
            title, ids, rejected = src_api.list_ids(
                ch_cfg, skip, since, cfg.get("includeNormalVideos"),
                video_filter if ch_covers else None, vod=vod,
                scanned=set() if args.full else scanned, latest=latest)
            seen.update(rejected)
            label = ch_cfg.get("name") or title
            first = ch_cfg is cfg.get("channels", [None])[0]
            # --refresh 指定的影片只在它原本所屬的頻道處理；還沒抓過的影片交給第一個頻道；合作直播另外處理
            ids += [r for r in refresh if r not in ids and (
                streams[r].get("channel") == label and not streams[r].get("collab") if r in streams else first)]
            # 以前抓過、但還沒找過時間軸的直播 → 補抓一次
            has_songs = {x.get("streamId") for x in songs}
            backfill = [k for k, v in streams.items()
                        if not v.get("parsed") and k not in ids and k not in has_songs and not v.get("collab")
                        and (v.get("channel") == label or (not v.get("channel") and "youtube.com" in v.get("url", "")))]
            ids += backfill
            extra = f"（其中 {len(backfill)} 場是補抓精華片段）" if backfill else ""
            print(f"▶ 頻道：{title or label}　待處理影片：{len(ids)}{extra}")

            for rec in src_api.records(ids, since):
                vid = rec["id"]
                if rec["kind"] == "pending":
                    continue  # 預定中或直播中，下次再抓
                if rec.get("channelId"):
                    own_ids.add(rec["channelId"])
                when = to_local(rec["start"], tz)
                dur = rec.get("duration")
                if vod and rec["kind"] == "video":
                    if dur and dur < min_vod:  # VOD 頻道裡的短片 / 精華剪輯，不是完整直播
                        seen.add(vid)
                        continue
                    rec["kind"] = "stream"
                    found = date_in_text(rec["title"] + "\n" + rec["description"], when)
                    if found:
                        when = found
                if (ch_covers and kw_match(rec["title"], cover_kw) and dur and dur <= max_cover
                        and not (song_tags & set(detect_tags(rec["title"], "", tag_rules)))):
                    old_c = covers.get(vid, {})
                    covers[vid] = {
                        "id": vid,
                        "name": old_c.get("name") if old_c.get("manual") else cover_name(rec["title"]),
                        "title": rec["title"],
                        "date": when.strftime("%Y-%m-%d"),
                        "year": when.year,
                        "url": f"https://www.youtube.com/watch?v={vid}",
                        "kind": old_c.get("kind") or ("原創" if kw_match(rec["title"], ORIGINAL_WORDS) else "翻唱"),
                        "duration": dur,
                        "channel": label,
                        **{k: old_c[k] for k in ("manual", "artist", "imported") if old_c.get(k)},
                    }
                    streams.pop(vid, None)
                    if not old_c:
                        cover_count += 1
                        print(f"  ♪ {covers[vid]['kind']} {covers[vid]['date']} {rec['title'][:50]}")
                    continue
                if rec["kind"] == "video" and not cfg.get("includeNormalVideos"):
                    seen.add(vid)
                    continue
                tags = detect_tags(rec["title"], rec["description"], tag_rules)
                tags += [t for t in ch_cfg.get("extraTags", []) if t not in tags]
                if rec["kind"] == "video":
                    tags.append("影片")
                old = streams.get(vid, {})
                if old.get("dateManual"):
                    when = when.replace(year=int(old["date"][:4]), month=int(old["date"][5:7]), day=int(old["date"][8:10]))
                streams[vid] = {
                    "id": vid,
                    "year": when.year,
                    "date": when.strftime("%Y-%m-%d"),
                    "title": rec["title"],
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "tags": old.get("tags") if old.get("tagsManual") else tags,
                    "guests": old.get("guests", []),
                    "channel": label,
                    **{k: old[k] for k in ("tagsManual", "dateManual", "imported") if old.get(k)},
                }
                if not old:
                    new_count += 1
                    print(f"  + {streams[vid]['date']} {rec['title'][:50]}")
                process_timeline(vid, rec)

        # ---- 附帶的合作影片清單（assets/collab_seed.json）排進佇列
        # 放在掃完她自己的頻道之後：她自己頻道的影片已經在資料裡，會自動跳過，不會被當成別人家
        if not args.queue_only:
            seeded = set(collabs.get("seeded", []))
            for item in load_json(ROOT / "assets" / "collab_seed.json", {}).get("videos", []):
                if item["id"] in seeded:
                    continue
                seeded.add(item["id"])
                if not known(item["id"]):
                    collabs["queue"].append({"id": item["id"], "type": item["type"], "note": item.get("note", ""), "source": "seed"})
            collabs["seeded"] = sorted(seeded)

        # ---- 處理已確認的合作影片（佇列）
        queue = collabs["queue"] + [{"id": r, "type": "stream"} for r in refresh if streams.get(r, {}).get("collab")]
        queue = [q for q in queue if args.full or q["id"] in refresh or not (q["id"] in streams or q["id"] in covers)]
        for q in collabs["queue"]:
            if q["id"] in streams or q["id"] in covers:
                if q["id"] not in collabs["done"]:
                    collabs["done"].append(q["id"])
        if queue:
            print(f"▶ 合作影片：{len(queue)} 部")
            want = {q["id"]: q["type"] for q in queue}
            got = set()
            for rec in src_api.records(list(want), None):
                vid = rec["id"]
                got.add(vid)
                if rec["kind"] == "pending":
                    continue  # 還沒播完，下次再抓
                when = to_local(rec["start"], tz)
                own = rec.get("channelId") in own_ids
                host = rec.get("channel") or ""
                if want[vid] == "cover":
                    old_c = covers.get(vid, {})
                    covers[vid] = {
                        "id": vid, "name": old_c.get("name") if old_c.get("manual") else cover_name(rec["title"]),
                        "title": rec["title"], "date": when.strftime("%Y-%m-%d"), "year": when.year,
                        "url": f"https://www.youtube.com/watch?v={vid}",
                        "kind": old_c.get("kind") or ("原創" if kw_match(rec["title"], ORIGINAL_WORDS) else "翻唱" if own else "合作"),
                        "duration": rec.get("duration"), "channel": host,
                        **({} if own else {"collab": True}),
                        **{k: old_c[k] for k in ("manual", "artist") if old_c.get(k)},
                    }
                    if not old_c:
                        cover_count += 1
                    print(f"  ♪ {covers[vid]['kind']} {covers[vid]['date']} {rec['title'][:40]}（{host}）")
                else:
                    old = streams.get(vid, {})
                    tags = detect_tags(rec["title"], rec["description"], tag_rules)
                    if not own and "別人家" not in tags:
                        tags.append("別人家")
                    if old.get("dateManual"):
                        when = when.replace(year=int(old["date"][:4]), month=int(old["date"][5:7]), day=int(old["date"][8:10]))
                    streams[vid] = {
                        "id": vid, "year": when.year, "date": when.strftime("%Y-%m-%d"), "title": rec["title"],
                        "url": f"https://www.youtube.com/watch?v={vid}",
                        "tags": old.get("tags") if old.get("tagsManual") else tags,
                        "guests": old.get("guests", []),
                        "channel": host if own else cfg.get("collabChannelLabel", "其他頻道"),
                        **({} if own else {"collab": True, "host": host}),
                        **{k: old[k] for k in ("tagsManual", "dateManual") if old.get(k)},
                    }
                    if not old:
                        new_count += 1
                    print(f"  + {streams[vid]['date']} {rec['title'][:40]}（{host}）")
                    process_timeline(vid, rec)
                if vid not in collabs["done"]:
                    collabs["done"].append(vid)
            for q in queue:  # 讀不到的影片（刪除、私人、會限）
                if q["id"] not in got and q["id"] not in collabs["failed"]:
                    collabs["failed"].append(q["id"])
                    print(f"  （讀不到 {q['id']}，可能已刪除或設為私人）")
            done = set(collabs["done"]) | set(collabs["failed"])
            collabs["queue"] = [q for q in collabs["queue"] if q["id"] not in done]

        # ---- 搜尋她的名字，找別人頻道上的新影片 → 待確認
        if cfg.get("discoverCollabs", True) and not args.queue_only:
          try:
              names = cfg.get("nameKeywords", ["幽李鈴", "幽李铃", "Uririn", "Yuuririn", "u00"])
              clip_words = cfg.get("clipKeywords", ["精華", "精华", "剪輯", "剪辑", "切片", "切り抜き", "clip", "reaction", "反應", "懶人包", "中字", "翻譯"])
              found = 0
              for q in cfg.get("collabSearch", ["幽李鈴"]):
                  for r in src_api.search(q, int(cfg.get("collabSearchLimit", 30))):
                      vid = r["id"]
                      if (known(vid) or vid in seen or r["channelId"] in own_ids or r["channel"] in own_names
                              or not kw_match(r["title"], names) or kw_match(r["title"], clip_words)):
                          continue
                      dur = r.get("duration")
                      suggest = "stream" if dur and dur >= min_vod else "cover" if kw_match(r["title"], cover_kw) else ""
                      collabs["pending"].append({"id": vid, "title": r["title"], "channel": r["channel"], "duration": dur,
                                                 "suggest": suggest, "found": datetime.now().strftime("%Y-%m-%d")})
                      found += 1
              if found:
                  print(f"🔍 在別人的頻道找到 {found} 部可能有她的影片，請在網頁的編輯模式確認（翻唱・原創或直播紀錄分頁）")
          except Exception as e:  # 搜尋出問題不影響其他更新
            print(f"  （搜尋合作影片時發生問題，這次先略過：{str(e)[:120]}）")

    except KeyboardInterrupt:
        print("\n已中斷，先儲存目前抓到的部分。")
    except Exception:
        import traceback
        traceback.print_exc()
        print("\n[!] 發生錯誤，先儲存目前抓到的部分。請把上面的訊息截圖，到 GitHub 的 Issues 回報。")

    by_lang = {}
    for s in songs:
        lang = s.pop("lang", None) or guess_lang(s.get("name", ""), s.get("artist", ""))
        by_lang.setdefault(lang, []).append(s)
    years = sorted({s["year"] for s in streams.values()}, reverse=True)

    highlights.sort(key=lambda h: (streams.get(h["streamId"], {}).get("date", ""), h["streamId"], -h["timeSeconds"]), reverse=True)
    print(f"完成：新增直播 {new_count} 場、翻唱/原創/合作 {cover_count} 首，寫入歌曲 {song_count} 首、精華片段 {hl_count} 個"
          f"（{src_api.name} 請求 {src_api.calls} 次）")
    if args.dry_run:
        print("（--dry-run：沒有寫入檔案）")
        return
    save_json(DATA / "streams.json", {"streamYears": years, "streams": streams})
    save_json(DATA / "songs.json", {"songs": by_lang})
    save_json(DATA / "highlights.json", {"highlights": highlights})
    clist = sorted(covers.values(), key=lambda c: c.get("date") or "", reverse=True)
    save_json(DATA / "covers.json", {"covers": clist})
    members_only |= set(src_api.members_only)
    members_only -= set(streams)
    save_json(DATA / "scan_state.json", {
        "說明": "更新腳本的掃描紀錄，用來跳過已經看過的影片。刪掉這個檔案就會全部重新掃。",
        "scanned": sorted(scanned | src_api.done_scans),
        "seen": sorted(seen - set(streams) - set(covers)),
        "membersOnly": sorted(members_only),
        "deleted": sorted(deleted),
        "ownChannelIds": sorted(own_ids),
    })
    collabs["pending"] = [p for p in collabs["pending"] if not (p["id"] in streams or p["id"] in covers)]
    save_json(DATA / "collabs.json", collabs)


if __name__ == "__main__":
    main()
