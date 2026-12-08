# 幽李鈴 Uririn 歌單

[English](README.md) | **繁體中文**

幽李鈴 Uririn 的歌回整理・搜尋網站（粉絲非官方製作）。從 YouTube 直播自動整理歌單和精華片段，點歌名就從那首歌開始播。

![網站畫面](docs/screenshot.jpg)

- **歌曲**：依語言、直播日期、歌名篩選排序，繁簡、假名互通搜尋
- **精華片段**：從說明欄和留言的時間軸自動整理，也能邊看邊自己加
- **翻唱・原創**：YouTube Music 風格的大畫面播放清單
- **直播紀錄**：依年份、月份、類型、頻道（主頻道／Twitch VOD）瀏覽
- **統計**：最常唱的歌、每年唱了幾首、語言比例
- **播放列**：連續播放（一首唱完自動跳下一首）、隨機、抽一首、收藏、分享連結、鍵盤快捷鍵
- **在自己電腦上修改資料**：改歌名、語言、標籤、日期，刪掉不要的片段

資料在自己電腦上用 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 抓，不需要 API 金鑰；想給別人看就發佈到 GitHub Pages（唯讀）。

改 `config.json` 的頻道和名字，也可以用在其他 VTuber 身上。

## 第一次使用

1. **安裝 Python 3.9 以上**：https://www.python.org/downloads/ 。Windows 安裝時要勾「Add Python to PATH」。
2. **解壓縮**這個資料夾。
3. **雙擊 `update-and-open.bat`**（更新並開啟網站）。Mac 的啟動檔都在 **`mac/`** 資料夾裡（第一次被擋就在檔案上按右鍵 →「打開」）。

它會安裝或更新 yt-dlp、抓資料，然後用瀏覽器打開 http://localhost:8000 。**黑色視窗不要關**，關掉網站就停了。第一次要把頻道整個讀一遍，需要幾分鐘；之後只看新的，很快。

| 想做的事 | 雙擊 |
|---|---|
| 抓新直播，再打開網站 | `update-and-open` |
| 只看網站 | `open-site` |
| 每天自動更新 | `tools/schedule-daily-update`（取消：`tools/cancel-daily-update`） |
| 放上網給別人看 | `tools/publish-to-github` |

Windows 用 `.bat`；Mac 的話，上面這些都在 `mac/` 資料夾裡（`.command`），名字一樣。

不要直接雙擊 `index.html`，這樣讀不到資料。

## 更新程式時不用擔心資料

所有資料都在 **`data/`** 資料夾。新版的 zip 裡**沒有** `data/`，直接解壓縮覆蓋就好，資料不會被蓋掉。

- 每次抓資料前、每次在網頁上第一次修改前，都會把 `data/` 備份到 **`backup/日期時間/`**，保留最近 20 份。弄壞了就把備份的檔案複製回 `data/`。
- 還沒抓過資料時，網站會顯示 `assets/sample/` 裡的範例。
- 舊版把資料放在最外層的話，第一次執行時會自動搬進 `data/`；舊版的程式檔和中文檔名的啟動檔也會自動清掉。

## 網頁上的功能

**播放列**：上一首／播放暫停／下一首、**連續播放**（一首歌播到下一首開始就自動跳下一首；精華片段每段播 90 秒）、**隨機**、**🎲 抽一首**。

**收藏**：每一列右邊的 ♡ 點一下就收藏，篩選列的「♥ 收藏」可以只看收藏的。收藏存在你的瀏覽器裡。

**分享**：點 🔗 會複製連結，別人打開就直接從那首歌的時間點開始播（要放上網才能給別人用，見下面「發佈」）。

**統計**：最常唱的歌（第一次和最近一次唱的日期）、每年唱了幾首、語言比例。點歌名直接播，點「N 次 ›」看全部演唱紀錄。

**搜尋**：繁體簡體互通（搜「周杰伦」找得到「周杰倫」）、全形半形、大小寫、平假名片假名都當成一樣。

**快捷鍵**：`空白` 播放／暫停、`←` `→` 上一首／下一首、`R` 抽一首、`F` 收藏目前這首、`/` 搜尋、`C` 加入精華（編輯模式）。

**翻唱・原創分頁**：畫面會變成類似 YouTube Music，影片放大在左邊，右邊是播放清單。

## 在網頁上修改資料（編輯模式）

用啟動檔開的網站，左上角會有「✎ 編輯模式」，可以直接改資料：

- **歌曲**：每一列的 ✎ → 改歌名、歌手、語言、時間，或刪除。自動判斷的語言常常錯（純漢字的日文歌會被當成中文），在這裡改最快。
- **精華片段**：✎ → 改說明、時間，或刪除沒用的。
- **邊看邊加精華**：播放直播時，看到好笑的地方按播放列的 **＋ 精華**（或按 `C`），時間會自動帶入，打一句說明就好。
- **翻唱・原創**：✎ → 改曲名、原唱、類型（翻唱／原創／合唱）、日期，或移除。
- **合作影片**：「翻唱・原創」和「直播紀錄」分頁上方的「🔍 合作影片」→ 確認搜尋到的影片、貼網址新增、立即抓取（見下面「資料是怎麼抓的」）。
- **直播紀錄**：✎ 編輯 → 改日期、來賓、標籤（點標籤加上或拿掉，也可以打新標籤）。影片變成私人或被刪掉的話，按「刪除這場直播」，歌單和精華片段會一起刪掉。

改過的東西之後更新都不會被蓋掉；刪掉的歌曲和片段之後更新也不會再加回來。刪除要按兩次確認。

放到 GitHub Pages 的網站沒有編輯功能，別人只能看。

## 資料是怎麼抓的

**頻道**（`config.json` 的 `channels`）：

```json
{ "handle": "@u00_Vtuber", "name": "幽李鈴Uririn Ch." },
{ "handle": "@U00_TwitchVOD", "name": "Twitch VOD", "vod": true, "extraTags": ["Twitch"] }
```

- 主頻道：讀「直播」分頁。
- Twitch VOD 存檔頻道（`"vod": true`）：讀「影片」分頁，**20 分鐘以上**（`minVodMinutes`）的影片當成一場直播，短片略過，自動加上「Twitch」標籤。**日期**：標題或說明欄有寫日期（2025/11/03、2025年11月3日、11/3 都可以）就用那個，沒有就用上傳日期；不對的話在網頁上改。

**歌單**：標題有「歌回」的直播（`songStreamTags`），先看說明欄的時間軸，不夠就看熱門留言。

**精華片段**：其他直播，說明欄有完整時間軸就用說明欄，不然收集熱門留言裡所有的時間點（`highlightStreamTags` 可以限定類型）。

**翻唱・原創**：主頻道「影片」分頁裡，標題有 cover、翻唱、原創等字（`coverKeywords`）、15 分鐘以內的影片。

**合作影片（別人頻道上的翻唱、連動直播）**：她出現在別人頻道的影片不會在她的頻道裡，所以另外處理：

- 附帶一份初始清單（`assets/collab_seed.json`）：YouTube 上找到的合作翻唱，以及 UririnStreamList 標為「別人家／連動」的直播，共 34 部。第一次更新時會自動加進來（只用影片 ID，標題、日期、時間軸都從 YouTube 重新抓；已經在資料裡的會跳過）。
- 每次更新會搜尋她的名字（`collabSearch`、`nameKeywords`），把別人頻道上新出現的影片放進「待確認」。切片、精華、剪輯類的影片（`clipKeywords`）會自動略過。
- 在編輯模式的「翻唱・原創」或「直播紀錄」分頁上方，按「加入翻唱」「加入直播」或「不是」，再按「立即抓取」就會加進來。也可以直接貼 YouTube 網址新增。
- 合作翻唱會標成「合作・頻道名稱」；別人頻道的直播歸在「其他頻道」，加上「別人家」標籤，一樣會抓歌單或精華片段。
- 每次更新都會搜尋一次（只多一次請求，幾秒鐘）；按過「不是」或已經加入的影片不會再出現。不想要自動搜尋：`discoverCollabs` 改成 `false`。
- 讀不到的影片（私人、已刪除、會限）會自動略過，不會被加進來。

**直播類型標籤**：看標題關鍵字（`streamTags`），漏掉的在網頁上補。

**會限直播**：沒登入讀不到，會略過、之後不再重試。有加入會員的話，`config.json` 填 `"cookiesFromBrowser": "firefox"`（或 chrome、edge、safari；Windows 建議用 Firefox）。

**更新很快的原因**：抓過的直播、翻唱，看過但不需要的影片都記在 `data/` 裡；每個分頁完整掃過一次後，之後只看最新 60 部（`scanLatest`）。想全部重掃：刪掉 `data/scan_state.json`，或用指令加 `--full`。

## 每天自動更新

雙擊 `tools/schedule-daily-update`，輸入時間（例如 12:30）。之後每天那個時間會在背景更新，電腦要開著。紀錄在 `data/update.log`。

**GitHub Pages 網站也會跟著自動更新**：已經用 `tools/publish-to-github` 發佈過一次的話，每次自動更新抓到新資料後，會自動上傳到 GitHub，網站一兩分鐘後就換成新內容。你在網頁上改過的資料也會一起上傳。

- 還沒發佈過、或沒有新資料時，就不會上傳。
- 上傳失敗（例如 GitHub 登入過期）會寫在 `update.log`，不會卡住。手動執行一次 `tools/publish-to-github` 重新登入就好，之前沒送出去的更新會一起補上傳。
- 不想自動上傳：把 `config.json` 的 `"autoPublish"` 改成 `false`。

- Windows 用「工作排程器」，不會跳出視窗。
- Mac：這個資料夾如果在「下載／文件／桌面」裡，macOS 可能不讓背景程式讀取。`update.log` 一直沒有新紀錄的話，把資料夾搬到家目錄底下，再設定一次。
- 之後如果搬動了資料夾，要重新執行一次 `tools/schedule-daily-update`，排程才會指到新位置。

## 發佈到 GitHub Pages（讓別人也能看）

1. 安裝 Git：https://git-scm.com/downloads （都按預設）。
2. 在 GitHub 建一個空的 repository：選 **Public**、object format 選 **SHA-1**，README、.gitignore、license 都**不要勾**。
3. 雙擊 `tools/publish-to-github`，貼上 repository 的 HTTPS 網址。第一次會跳出 GitHub 登入視窗。
4. 到 repository 的 **Settings → Pages**，Source 選「Deploy from a branch」、Branch 選「main」「/ (root)」→ Save。一兩分鐘後網址就是 `https://你的帳號.github.io/repository名稱/`。

之後每次更新完，再雙擊一次 `tools/publish-to-github` 就好。`api_key.txt` 和 `backup/` 不會被上傳。請用這個啟動檔上傳，不要用 GitHub 網頁的拖拉上傳，網頁上傳常常會漏掉 `.gitignore` 這類「.」開頭的檔案。

## 資料夾裡有什麼

```
StreamList/
├─ update-and-open.bat    更新並開啟網站（平常雙擊這個）
├─ open-site.bat          只開啟網站
├─ config.json            你會改的設定：名字、介紹、連結、頻道、主題色、各種規則
├─ index.html             網頁入口（GitHub Pages 需要它在最外層，不要移動）
├─ README.md              英文說明（README.zh-TW.md 是這份中文說明）
├─ tools/                 schedule-daily-update、cancel-daily-update、publish-to-github（Windows）
├─ mac/                   Mac 用的所有啟動檔
├─ assets/                網頁的程式、樣式、繁簡對照表；sample/ 是範例資料
├─ scripts/               Python 程式：start（啟動）、update_from_youtube（抓資料）、serve（網站伺服器）、common（共用）
├─ docs/                  README 用的截圖
├─ data/                  你的資料（自動產生）——程式更新不會動到
└─ backup/                自動備份（自動產生，不會上傳到 GitHub）
```

## 指令（進階）

在資料夾裡打開終端機（Windows 用 `py`，Mac 用 `python3`）：

```bash
python3 scripts/update_from_youtube.py                  # 只抓新的
python3 scripts/update_from_youtube.py --refresh 影片ID  # 重抓某一場的歌單或片段
python3 scripts/update_from_youtube.py --full           # 全部重新處理（手動改過的會保留）
python3 scripts/update_from_youtube.py --dry-run        # 只看結果，不寫入
python3 scripts/serve.py 8000                           # 開網站（編輯模式）
```

## 選用：YouTube API 金鑰

不需要，但有的話比較快、比較不會被 YouTube 擋。到 [Google Cloud Console](https://console.cloud.google.com/) 啟用 **YouTube Data API v3**、建立 **API 金鑰**，貼進資料夾裡的 `api_key.txt`。想暫時改回 yt-dlp：加 `--use-ytdlp`。

## 常見問題

- **「找不到 yt-dlp」**：視窗第一行會顯示用的是哪個 Python；照訊息給的指令裝。下載的是 `yt-dlp.exe` 的話，放進這個資料夾也可以。
- **「Sign in to confirm you're not a bot」**：YouTube 暫時擋你。等一陣子，或把 `requestDelay` 調到 3。
- **yt-dlp 突然讀不到**：YouTube 改版了。啟動檔每次都會更新 yt-dlp，通常隔天就好。
- **8000 埠被占用**：可能網站已經開著了。關掉另一個黑色視窗再試。
- **出現錯誤**：把黑色視窗截圖，到這個 repository 的 **Issues** 回報。

## 特別鳴謝

- **[UririnStreamList](https://shadowgame856-coder.github.io/UririnStreamList/)**（[shadowgame856-coder](https://github.com/shadowgame856-coder)）：本專案的起點。歌曲／直播紀錄兩種瀏覽方式、依語言・年份・月份篩選、點歌名從時間點播放的設計，以及資料格式，都參考自這個網站。
- **[Δ./delutaya 歌枠まとめ・検索](https://delutaya.v-music.fun/)**（製作：天野ゆきゆき）：左上播放器、右側歌曲清單、底部播放列的版面配置參考自這個網站。

謝謝兩個網站的作者做出這麼好用的粉絲網站！

## 授權

程式碼採用 [MIT License](LICENSE)。影片、歌曲與頻道相關內容的權利屬於各權利人，本專案與 VTuber 本人及其所屬單位無關。
