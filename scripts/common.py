"""共用工具：資料位置、舊版資料搬家、備份、安全存檔。"""
import json
import os
import re
import shutil
import tempfile
import unicodedata
import urllib.parse
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_FILES = ["streams.json", "songs.json", "highlights.json", "covers.json", "collabs.json", "scan_state.json"]
KEEP_BACKUPS = 20


def data_dir(root=ROOT):
    return Path(root) / "data"


def migrate_old_layout(root=ROOT):
    """舊版把資料放在網站根目錄，這裡自動搬到 data/。已經有 data/ 的檔案就不動。"""
    root = Path(root)
    d = data_dir(root)
    moved = []
    for name in DATA_FILES:
        old, new = root / name, d / name
        if old.exists() and not new.exists():
            try:
                if is_sample(json.loads(old.read_text("utf-8"))):
                    old.unlink()  # 舊版附的範例資料，直接丟掉
                    continue
            except Exception:
                pass
            d.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old), str(new))
            moved.append(name)
    if moved:
        print(f"已把舊資料搬到 data/ 資料夾：{', '.join(moved)}")
    return moved


# 舊版放在最外層、新版已經搬走的程式檔（只刪這些，資料檔不在這裡面）
OLD_FILES = ["app.js", "style.css", "zh_table.js", "scripts/import_original.py",
             # 舊版的中文檔名（新版改成英文）
             "更新並開啟網站.bat", "只開啟網站.bat", "更新並開啟網站.command", "只開啟網站.command",
             "工具/設定每日自動更新.bat", "工具/取消自動更新.bat", "工具/發佈到GitHub.bat",
             "工具/設定每日自動更新.command", "工具/取消自動更新.command", "工具/發佈到GitHub.command",
             "工具/匯入原站資料.command", "工具/匯入原站資料.bat",
             "Mac/更新並開啟網站.command", "Mac/只開啟網站.command", "Mac/設定每日自動更新.command",
             "Mac/取消自動更新.command", "Mac/發佈到GitHub.command"]
OLD_DIRS = ["sample_data"]
EMPTY_DIRS = ["工具", "Mac"]  # 清完舊檔後變成空的就刪掉


def cleanup_old_files(root=ROOT):
    """覆蓋解壓縮新版後，舊版留在最外層的程式檔自動清掉，資料夾看起來才乾淨。"""
    root = Path(root)
    if not (root / "assets" / "app.js").exists():
        return  # 不是新版的資料夾，什麼都不動
    removed = []
    for name in OLD_FILES:
        p = root / name
        if p.is_file():
            p.unlink()
            removed.append(name)
    for name in OLD_DIRS:
        d = root / name
        # 只刪範例資料夾：裡面每個檔案都是範例才刪
        if d.is_dir() and all(f.suffix == ".json" and is_sample(load_json(f, {})) for f in d.iterdir()):
            shutil.rmtree(d)
            removed.append(name + "/")
    for name in EMPTY_DIRS:
        d = root / name
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()
            removed.append(name + "/")
    if removed:
        print(f"已清掉舊版留下的檔案：{', '.join(removed)}")


def is_sample(data):
    """檔案裡的紀錄有 "sample": true 就是範例資料。"""
    def records(x):
        if isinstance(x, dict):
            if "sample" in x:
                yield x
            for v in x.values():
                yield from records(v)
        elif isinstance(x, list):
            for v in x:
                yield from records(v)
    return any(r.get("sample") for r in records(data))


def backup(root=ROOT, tag=""):
    """把 data/ 裡的資料複製一份到 backup/日期時間/，只留最近 KEEP_BACKUPS 份。"""
    root = Path(root)
    d = data_dir(root)
    files = [d / n for n in DATA_FILES if (d / n).exists()]
    if not files:
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S") + (f"-{tag}" if tag else "")
    dest = root / "backup" / stamp
    n = 2
    while dest.exists():  # 同一秒內備份兩次，不要蓋掉前一份
        dest = root / "backup" / f"{stamp}-{n}"
        n += 1
    dest.mkdir(parents=True)
    for f in files:
        shutil.copy2(f, dest / f.name)
    olds = sorted(p for p in (root / "backup").iterdir() if p.is_dir())
    for p in olds[:-KEEP_BACKUPS]:
        shutil.rmtree(p, ignore_errors=True)
    return dest


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text("utf-8"))
    except FileNotFoundError:
        return default


def save_json(path, data):
    """先寫暫存檔再換掉：寫到一半當掉也不會把檔案弄壞。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    os.replace(tmp, path)


def catalog_id(name, artist=""):
    key = unicodedata.normalize("NFKC", name or "").lower()
    key = re.sub(r"[\s\W_]+", "", key)
    return key or (name or "")


def yt_id(url):
    try:
        u = urllib.parse.urlparse(url or "")
    except ValueError:
        return ""
    if "youtu.be" in u.netloc:
        return u.path.strip("/")[:11]
    if "youtube.com" in u.netloc:
        q = urllib.parse.parse_qs(u.query).get("v")
        if q:
            return q[0]
        m = re.search(r"/(?:live|embed|shorts)/([\w-]{11})", u.path)
        return m.group(1) if m else ""
    return ""
