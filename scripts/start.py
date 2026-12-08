"""
啟動程式（雙擊 .bat / .command 時會執行這個）。全部用「執行這個檔案的同一套 Python」。

  python scripts/start.py update        檢查 yt-dlp → 抓新資料 → 開網站
  python scripts/start.py serve         只開網站
  python scripts/start.py updateonly    只抓新資料（排程用，紀錄寫到 data/update.log）
  python scripts/start.py schedule      設定每天自動更新
  python scripts/start.py unschedule    取消每天自動更新
  python scripts/start.py publish       把資料推到 GitHub（GitHub Pages 網站就會更新）
"""
import importlib.util
import os
import plistlib
import shutil
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import common  # noqa: E402

PORT = 8000
TASK = "StreamListUpdate"
MAC_LABEL = "com.streamlist.update"


def ensure_ytdlp(quiet=False):
    if (ROOT / "api_key.txt").exists():
        print("找到 api_key.txt，使用 YouTube API，不需要 yt-dlp。")
        return
    if any((ROOT / n).exists() for n in ("yt-dlp.exe", "yt-dlp")):
        print("使用資料夾裡的 yt-dlp 執行檔。")
        return
    had = importlib.util.find_spec("yt_dlp") is not None
    print("更新 yt-dlp ..." if had else "第一次使用，安裝 yt-dlp ...")
    cmd = [sys.executable, "-m", "pip", "install", "-U", "--disable-pip-version-check", "yt-dlp"]
    if quiet:
        cmd.append("-q")
    r = subprocess.run(cmd)
    if r.returncode != 0:
        r = subprocess.run(cmd + ["--user"])
    if r.returncode != 0 and sys.platform == "darwin":
        r = subprocess.run(cmd + ["--user", "--break-system-packages"])
    if r.returncode != 0:
        if had:
            print("\n（yt-dlp 更新失敗，先用目前的版本繼續。）\n")
        else:
            print("\n[!] yt-dlp 安裝失敗。請把上面的訊息截圖，到 GitHub 的 Issues 回報。")
            print("    也可以把下載好的 yt-dlp.exe 放進這個資料夾，再重新執行。\n")


def run_update(extra=()):
    return subprocess.run([sys.executable, str(SCRIPTS / "update_from_youtube.py"), *extra]).returncode


def serve():
    url = f"http://localhost:{PORT}"
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    import serve as server  # scripts/serve.py
    sys.argv = ["serve.py", str(PORT)]
    server.main()


def update_only(extra):
    """排程用：不開網站，輸出寫進 data/update.log。"""
    log = common.data_dir(ROOT) / "update.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M} 自動更新 =====\n")
        f.flush()
        sys.stdout = sys.stderr = f
        ensure_ytdlp(quiet=True)
        f.flush()
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, str(SCRIPTS / "update_from_youtube.py"), *extra], stdout=f, stderr=f, env=env)
        f.flush()
        cfg = common.load_json(ROOT / "config.json", {})
        if r.returncode != 0:
            print("更新沒有完成，這次不上傳到 GitHub。")
        elif cfg.get("autoPublish", True):
            try:
                publish(auto=True)
            except SystemExit as e:
                print(e)
        f.flush()


# ---------------------------------------------------------------- 排程


def ask_time():
    t = input("每天幾點自動更新？（24 小時制，例如 12:30，直接按 Enter 就是 12:30）：").strip() or "12:30"
    try:
        h, m = (int(x) for x in t.replace("：", ":").split(":"))
        assert 0 <= h < 24 and 0 <= m < 60
    except Exception:
        print("時間格式不對，改用 12:30。")
        h, m = 12, 30
    return h, m


def publish_note():
    cfg = common.load_json(ROOT / "config.json", {})
    if not cfg.get("autoPublish", True):
        return "  更新完不會上傳到 GitHub（config.json 的 autoPublish 是 false）。"
    if (ROOT / ".git").exists():
        return "  更新完會自動上傳到 GitHub，網站跟著更新。"
    return "  之後用 tools/publish-to-github 設定好 GitHub，更新完就會自動上傳。"


def schedule():
    h, m = ask_time()
    start = str(SCRIPTS / "start.py")
    if os.name == "nt":
        py = Path(sys.executable)
        pyw = py.with_name("pythonw.exe")  # 用 pythonw 就不會跳出黑色視窗
        exe = str(pyw if pyw.exists() else py)
        cmd = ["schtasks", "/Create", "/TN", TASK, "/TR", f'"{exe}" "{start}" updateonly',
               "/SC", "DAILY", "/ST", f"{h:02d}:{m:02d}", "/F"]
        r = subprocess.run(cmd)
        if r.returncode == 0:
            print(f"\n✓ 已設定：每天 {h:02d}:{m:02d} 自動更新（電腦要開著）。紀錄在 data\\update.log。")
            print(publish_note())
            print("  想取消：執行 tools\\cancel-daily-update.bat。")
        else:
            print("\n[!] 設定失敗，請把上面的訊息截圖，到 GitHub 的 Issues 回報。")
    elif sys.platform == "darwin":
        agents = Path.home() / "Library" / "LaunchAgents"
        agents.mkdir(parents=True, exist_ok=True)
        plist = agents / f"{MAC_LABEL}.plist"
        log = str(common.data_dir(ROOT) / "update.log")
        with open(plist, "wb") as f:
            plistlib.dump({"Label": MAC_LABEL, "ProgramArguments": [sys.executable, start, "updateonly"],
                           "StartCalendarInterval": {"Hour": h, "Minute": m}, "WorkingDirectory": str(ROOT),
                           "StandardOutPath": log, "StandardErrorPath": log}, f)
        subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
        r = subprocess.run(["launchctl", "load", "-w", str(plist)])
        if r.returncode == 0:
            print(f"\n✓ 已設定：每天 {h:02d}:{m:02d} 自動更新（電腦要開著）。紀錄在 data/update.log。")
            print(publish_note())
            if any(p in str(ROOT) for p in ("/Downloads", "/Documents", "/Desktop")):
                print("  注意：這個資料夾在「下載／文件／桌面」裡，macOS 可能不讓背景程式讀取。")
                print("  如果 update.log 一直沒有新紀錄，把整個資料夾搬到別的地方（例如家目錄），再設定一次。")
        else:
            print("\n[!] 設定失敗，請把上面的訊息截圖，到 GitHub 的 Issues 回報。")
    else:
        print(f"請自己加到 crontab：{m} {h} * * * cd '{ROOT}' && '{sys.executable}' scripts/start.py updateonly")


def unschedule():
    if os.name == "nt":
        r = subprocess.run(["schtasks", "/Delete", "/TN", TASK, "/F"])
        print("✓ 已取消自動更新。" if r.returncode == 0 else "（本來就沒有設定自動更新）")
    elif sys.platform == "darwin":
        plist = Path.home() / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist"
        if plist.exists():
            subprocess.run(["launchctl", "unload", "-w", str(plist)], capture_output=True)
            plist.unlink()
            print("✓ 已取消自動更新。")
        else:
            print("（本來就沒有設定自動更新）")


# ---------------------------------------------------------------- 發佈到 GitHub


_AUTO = False  # 自動上傳時：不跳出任何要你輸入的東西，失敗就直接寫進紀錄


def git(*args, check=True):
    env = dict(os.environ)
    if _AUTO:
        env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    sys.stdout.flush()
    r = subprocess.run(["git", *args], cwd=ROOT, env=env, stdout=sys.stdout, stderr=sys.stdout)
    if check and r.returncode != 0:
        if _AUTO:
            raise SystemExit(f"[!] 自動上傳失敗（git {args[0]}）。手動執行一次 tools\\publish-to-github 看看；"
                             "如果跳出 GitHub 登入視窗，登入後之後的自動上傳就會恢復。")
        raise SystemExit(f"\n[!] git {' '.join(args)} 失敗，請把上面的訊息截圖，到 GitHub 的 Issues 回報。")
    return r.returncode


def publish(auto=False):
    global _AUTO
    _AUTO = auto
    if not shutil.which("git"):
        if auto:
            print("（沒有安裝 Git，這次不上傳到 GitHub。）")
            return
        raise SystemExit("找不到 git。請先安裝 Git：https://git-scm.com/downloads（安裝時都按預設就好），再執行一次。")
    if subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT, capture_output=True).returncode != 0:
        if auto:
            print("（還沒用 tools/publish-to-github 設定過 GitHub，這次只更新資料、不上傳。）")
            return
        print("第一次發佈，需要一個 GitHub repository（儲存庫）：")
        print("  1. 登入 https://github.com ，右上角「+」→ New repository")
        print("  2. 名字例如 uririn-songlist，選 Public、object format 選 SHA-1，README / .gitignore / license 都不要勾")
        print("  3. 按 Create repository，複製頁面上的 HTTPS 網址（像 https://github.com/你的帳號/uririn-songlist.git）\n")
        url = input("貼上 repository 網址：").strip()
        if not url:
            raise SystemExit("沒有輸入網址，取消。")
        git("init")
        git("checkout", "-B", "main")
        git("remote", "add", "origin", url)
        first = True
    else:
        first = False
    if subprocess.run(["git", "config", "user.name"], cwd=ROOT, capture_output=True).returncode != 0:
        git("config", "user.name", "StreamList")
        git("config", "user.email", "streamlist@users.noreply.github.com")
    git("add", "-A")
    # 從 Windows 上傳時，Mac 的 .command 會失去「可執行」權限，這裡補上
    for f in sorted((ROOT / "mac").glob("*.command")):
        git("update-index", "--chmod=+x", str(f.relative_to(ROOT)), check=False)
    nothing_new = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0
    if nothing_new and not first:
        # 沒有新變更，但上次上傳失敗、還有沒送出去的更新的話，照樣上傳
        ahead = subprocess.run(["git", "rev-list", "--count", "@{u}..HEAD"], cwd=ROOT, capture_output=True, text=True)
        if ahead.returncode == 0 and ahead.stdout.strip() == "0":
            print("沒有新的變更，不用發佈。")
            return
        print("補上傳之前沒送出去的更新…")
    if not nothing_new or first:
        git("commit", "-m", f"{'自動' if auto else ''}更新歌單 {datetime.now():%Y-%m-%d %H:%M}", check=False)
    print("上傳到 GitHub…" if auto else "\n上傳中…（第一次會跳出 GitHub 登入視窗）")
    git("push", "-u", "origin", "main")
    if auto:
        print("✓ 已自動上傳到 GitHub，網站一兩分鐘後會更新。")
        return
    print("\n✓ 已發佈！")
    if first:
        print("最後一步：到 GitHub 的 repository 頁面 → Settings → Pages →")
        print("  Source 選「Deploy from a branch」，Branch 選「main」、「/ (root)」→ Save。")
        print("  等一兩分鐘，網址會是 https://你的帳號.github.io/repository名稱/")
    print("別人看到的是唯讀版本（不能編輯）。之後更新完再執行一次 tools\\publish-to-github 就好。")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "serve"
    extra = sys.argv[2:]
    if mode == "updateonly":
        return update_only(extra)
    print(f"Python：{sys.executable}")
    common.migrate_old_layout(ROOT)
    common.cleanup_old_files(ROOT)
    if mode == "update":
        ensure_ytdlp()
        print()
        run_update(extra)
        print()
    elif mode == "schedule":
        return schedule()
    elif mode == "unschedule":
        return unschedule()
    elif mode == "publish":
        return publish()
    serve()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
