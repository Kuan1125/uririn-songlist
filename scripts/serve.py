"""
本機網站伺服器：提供網頁，並讓網頁可以直接修改資料（data/ 裡的 JSON）。

用法：python scripts/serve.py [埠號，預設 8000]

* 只接受這台電腦自己的連線（127.0.0.1），別人連不進來改資料。
* 每次開伺服器後第一次修改前，會先把資料備份到 backup/。
* 改過的東西會標上 manual / tagsManual / dateManual，之後更新不會被蓋掉；
  刪掉的歌曲和片段會記在 scan_state.json，之後更新也不會再加回來。
* 放到 GitHub Pages 時沒有這個伺服器，網站會自動變成唯讀。
"""
import json
import os
import re
import subprocess
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

ROOT = common.ROOT
DATA = common.data_dir(ROOT)
LOCK = threading.Lock()
_backed_up = False


def clean_text(v, limit=120):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:limit]


def clean_tags(tags):
    out = []
    for t in tags if isinstance(tags, list) else []:
        t = clean_text(t, 20)
        if t and t not in out:
            out.append(t)
    return out[:20]


def clean_time(v):
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        raise ValueError("時間格式錯誤")
    if not 0 <= n < 24 * 3600:
        raise ValueError("時間超出範圍")
    return n


def clean_date(v):
    v = clean_text(v, 10)
    if v and not re.fullmatch(r"20\d\d-\d\d-\d\d", v):
        raise ValueError("日期要像 2026-01-31")
    return v


def load(name, default):
    return common.load_json(DATA / name, default)


def save(name, data):
    global _backed_up
    if not _backed_up:
        b = common.backup(ROOT, "before-edit")
        if b:
            print(f"  （已先備份資料到 {b.relative_to(ROOT)}）")
        _backed_up = True
    common.save_json(DATA / name, data)


def remember_deleted(item_id, seen=False):
    state = load("scan_state.json", {})
    key = "seen" if seen else "deleted"
    lst = set(state.get(key, []))
    lst.add(item_id)
    state[key] = sorted(lst)
    save("scan_state.json", state)


# ---------------------------------------------------------------- 各種修改


def edit_stream(req):
    sdata = load("streams.json", {"streams": {}})
    sid = str(req.get("id"))
    s = sdata.get("streams", {}).get(sid)
    if not s:
        raise LookupError("找不到這場直播")
    if req.get("delete"):
        # 連同這場的歌單、精華片段一起刪掉，並記住之後更新不要再加回來
        del sdata["streams"][sid]
        sdata["streamYears"] = sorted({int(x["year"]) for x in sdata["streams"].values()}, reverse=True)
        gdata = load("songs.json", {"songs": {}})
        gdata["songs"] = {k: [x for x in v if x.get("streamId") != sid] for k, v in gdata.get("songs", {}).items()}
        gdata["songs"] = {k: v for k, v in gdata["songs"].items() if v}
        hdata = load("highlights.json", {"highlights": []})
        hdata["highlights"] = [h for h in hdata.get("highlights", []) if h.get("streamId") != sid]
        save("streams.json", sdata)
        save("songs.json", gdata)
        save("highlights.json", hdata)
        if s.get("collab"):
            cdata = load("collabs.json", {})
            cdata["done"] = [x for x in cdata.get("done", []) if x != sid]
            cdata.setdefault("rejected", [])
            if sid not in cdata["rejected"]:
                cdata["rejected"].append(sid)
            save("collabs.json", cdata)
        else:
            remember_deleted(sid, seen=True)
        print(f"  ✕ 刪除直播：{s.get('date', '')} {s.get('title', '')[:30]}")
        return {"deleted": True}
    if "tags" in req:
        s["tags"] = clean_tags(req["tags"])
        s["tagsManual"] = True
    if req.get("date"):
        d = clean_date(req["date"])
        if d and d != s.get("date"):
            s["date"], s["year"], s["dateManual"] = d, int(d[:4]), True
            sdata["streamYears"] = sorted({int(x["year"]) for x in sdata["streams"].values()}, reverse=True)
    if "guests" in req:
        s["guests"] = clean_tags(req["guests"])
    save("streams.json", sdata)
    print(f"  ✎ 直播：{s.get('date', '')} {s.get('title', '')[:30]}")
    return {"stream": s}


def edit_song(req):
    gdata = load("songs.json", {"songs": {}})
    sid = str(req.get("id"))
    for lang, lst in gdata.get("songs", {}).items():
        for i, song in enumerate(lst):
            if str(song.get("id")) != sid:
                continue
            if req.get("delete"):
                lst.pop(i)
                remember_deleted(sid)
                save("songs.json", gdata)
                print(f"  ✕ 刪除歌曲：{song.get('name')}")
                return {"deleted": True}
            if "name" in req:
                song["name"] = clean_text(req["name"]) or song["name"]
                song["catalogId"] = common.catalog_id(song["name"])
            if "artist" in req:
                song["artist"] = clean_text(req["artist"])
            if "timeSeconds" in req:
                song["timeSeconds"] = clean_time(req["timeSeconds"])
            song["manual"] = True
            new_lang = clean_text(req.get("lang"), 10) or lang
            if new_lang != lang:
                lst.pop(i)
                gdata["songs"].setdefault(new_lang, []).append(song)
            gdata["songs"] = {k: v for k, v in gdata["songs"].items() if v}
            save("songs.json", gdata)
            print(f"  ✎ 歌曲：{song['name']} / {song.get('artist', '')}（{new_lang}）")
            return {"song": song, "lang": new_lang}
    raise LookupError("找不到這首歌")


def edit_clip(req):
    hdata = load("highlights.json", {"highlights": []})
    clips = hdata.setdefault("highlights", [])
    if req.get("add"):
        sdata = load("streams.json", {"streams": {}})
        sid = str(req.get("streamId"))
        if sid not in sdata.get("streams", {}):
            raise LookupError("這部影片不在直播紀錄裡")
        text = clean_text(req.get("text"), 80)
        if not text:
            raise ValueError("請輸入片段說明")
        n = 1 + sum(1 for c in clips if str(c.get("id", "")).startswith(f"{sid}-u"))
        clip = {"id": f"{sid}-u{n:02d}", "streamId": sid, "timeSeconds": clean_time(req.get("timeSeconds")),
                "text": text, "source": "manual", "manual": True}
        while any(c["id"] == clip["id"] for c in clips):
            n += 1
            clip["id"] = f"{sid}-u{n:02d}"
        clips.append(clip)
        save("highlights.json", hdata)
        print(f"  ＋ 新增片段：{text}")
        return {"clip": clip}
    cid = str(req.get("id"))
    for i, c in enumerate(clips):
        if str(c.get("id")) != cid:
            continue
        if req.get("delete"):
            clips.pop(i)
            remember_deleted(cid)
            save("highlights.json", hdata)
            print(f"  ✕ 刪除片段：{c.get('text')}")
            return {"deleted": True}
        if "text" in req:
            c["text"] = clean_text(req["text"], 80) or c["text"]
        if "timeSeconds" in req:
            c["timeSeconds"] = clean_time(req["timeSeconds"])
        c["manual"] = True
        save("highlights.json", hdata)
        print(f"  ✎ 片段：{c['text']}")
        return {"clip": c}
    raise LookupError("找不到這個片段")


def edit_cover(req):
    cdata = load("covers.json", {"covers": []})
    covers = cdata.setdefault("covers", [])
    cid = str(req.get("id"))
    for i, c in enumerate(covers):
        if str(c.get("id")) != cid:
            continue
        if req.get("delete"):
            covers.pop(i)
            remember_deleted(cid, seen=True)
            save("covers.json", cdata)
            print(f"  ✕ 移除翻唱：{c.get('name')}")
            return {"deleted": True}
        for k in ("name", "artist", "kind"):
            if k in req:
                c[k] = clean_text(req[k], 80) or (c.get(k) if k != "artist" else "")
        if req.get("date"):
            c["date"] = clean_date(req["date"])
            c["year"] = int(c["date"][:4])
        c["manual"] = True
        save("covers.json", cdata)
        print(f"  ✎ 翻唱：{c.get('name')}")
        return {"cover": c}
    raise LookupError("找不到這首作品")


# ---------------------------------------------------------------- 合作影片


def edit_collab(req):
    data = load("collabs.json", {})
    for k in ("queue", "pending", "rejected", "done", "failed"):
        data.setdefault(k, [])
    action = req.get("action")
    typ = req.get("type") if req.get("type") in ("cover", "stream") else "stream"
    if action == "url":
        vid = common.yt_id(clean_text(req.get("url"), 300)) or clean_text(req.get("url"), 20)
        if not re.fullmatch(r"[\w-]{11}", vid or ""):
            raise ValueError("看不懂這個網址，請貼 YouTube 影片網址")
    else:
        vid = clean_text(req.get("id"), 20)
    streams = load("streams.json", {"streams": {}}).get("streams", {})
    covers = {c["id"] for c in load("covers.json", {"covers": []}).get("covers", [])}
    if action in ("add", "url"):
        if vid in streams or vid in covers:
            raise ValueError("這部影片已經在資料裡了")
        note = next((p.get("title", "") for p in data["pending"] if p["id"] == vid), "")
        data["pending"] = [p for p in data["pending"] if p["id"] != vid]
        data["rejected"] = [r for r in data["rejected"] if r != vid]
        data["failed"] = [r for r in data["failed"] if r != vid]
        data["done"] = [r for r in data["done"] if r != vid]
        if not any(q["id"] == vid for q in data["queue"]):
            data["queue"].append({"id": vid, "type": typ, "note": note, "source": "web"})
        print(f"  ＋ 合作影片排入佇列：{vid}（{'翻唱' if typ == 'cover' else '直播'}）")
    elif action == "reject":
        data["pending"] = [p for p in data["pending"] if p["id"] != vid]
        data["queue"] = [q for q in data["queue"] if q["id"] != vid]
        if vid not in data["rejected"]:
            data["rejected"].append(vid)
        print(f"  ✕ 不是合作影片：{vid}")
    else:
        raise ValueError("未知的動作")
    save("collabs.json", data)
    return {"collabs": data}


RUN_LOCK = threading.Lock()


def run_queue(req):
    """「立即抓取」：只處理已確認的合作影片。"""
    if not RUN_LOCK.acquire(blocking=False):
        raise ValueError("已經在抓取中了，請稍等")
    try:
        print("  ⟳ 抓取合作影片…")
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "update_from_youtube.py"), "--queue-only"],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=1800, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        out = (r.stdout + r.stderr).strip()
        print("\n".join("    " + line for line in out.splitlines()[-8:]))
        return {"exit": r.returncode, "log": out[-3000:]}
    finally:
        RUN_LOCK.release()


ROUTES = {"/api/stream": edit_stream, "/api/stream-tags": edit_stream, "/api/song": edit_song,
          "/api/clip": edit_clip, "/api/cover": edit_cover,
          "/api/collab": edit_collab, "/api/collab-run": run_queue}


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # 修改時另外印出比較好讀的訊息

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/info":
            return self.send_json(200, {"editable": True})
        return super().do_GET()

    def do_POST(self):
        route = ROUTES.get(self.path.split("?")[0])
        if not route:
            return self.send_json(404, {"error": "not found"})
        origin, host = self.headers.get("Origin", ""), self.headers.get("Host", "")
        if origin and origin.split("://", 1)[-1] != host:  # 只接受從本機網頁送來的修改
            return self.send_json(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(min(n, 100_000)).decode("utf-8"))
            if not isinstance(req, dict):
                raise ValueError
        except Exception:
            return self.send_json(400, {"error": "格式錯誤"})
        try:
            if route is run_queue:
                return self.send_json(200, {"ok": True, **route(req)})
            with LOCK:
                return self.send_json(200, {"ok": True, **route(req)})
        except LookupError as e:
            return self.send_json(404, {"error": str(e)})
        except ValueError as e:
            return self.send_json(400, {"error": str(e) or "格式錯誤"})


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    common.migrate_old_layout(ROOT)
    handler = partial(Handler, directory=str(ROOT))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError:
        sys.exit(f"埠號 {port} 已經被占用。可能網站已經開著了，或換一個數字：python scripts/serve.py 8080")
    print(f"網站：http://localhost:{port} （可以在網頁上編輯資料；關閉這個視窗就會停止）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
