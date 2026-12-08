# Uririn Songlist（幽李鈴 Uririn 歌單）

**English** | [繁體中文](README.zh-TW.md)

An unofficial, fan-made songlist website for the Taiwanese VTuber **幽李鈴 Uririn**. It builds setlists and stream highlights automatically from her YouTube streams, and plays any song straight from its timestamp.

幽李鈴 Uririn 的歌回整理・搜尋網站（粉絲非官方製作）。中文說明請看 [README.zh-TW.md](README.zh-TW.md)。

![Screenshot](docs/screenshot.jpg)

- **Songs** — filter by language, sort by stream date or title; search works across Traditional/Simplified Chinese and hiragana/katakana
- **Highlights** — collected from timestamps in video descriptions and comments, and you can add your own while watching
- **Covers & originals** — a YouTube Music–style playlist with a large video player, including collab covers on other channels
- **Streams** — browse by year, month, type and channel (main channel / Twitch VOD archive / collabs on other channels)
- **Stats** — most-sung songs, songs per year, language breakdown
- **Player bar** — continuous play (moves to the next song when one ends), shuffle, random pick, favourites, share links, keyboard shortcuts
- **Edit on your own computer** — fix song titles, languages, tags and dates; delete unwanted highlights

Data is fetched on your own computer with [yt-dlp](https://github.com/yt-dlp/yt-dlp) — no API key needed. To share the site with others, publish it to GitHub Pages (read-only). Change the channels and names in `config.json` to use it for any other VTuber.

## Getting started

1. **Install Python 3.9 or newer** from https://www.python.org/downloads/. On Windows, tick **"Add Python to PATH"** during installation.
2. **Unzip** this folder.
3. **Double-click `update-and-open.bat`**. Mac launchers are in the **`mac/`** folder (if macOS blocks one the first time, right-click it → **Open**).

It installs or updates yt-dlp, fetches the data, and opens http://localhost:8000 in your browser. **Keep the black console window open** — closing it stops the site. The first run reads the whole channel and takes a few minutes; later runs only check for new videos and are quick.

| To do this | Double-click |
|---|---|
| Fetch new streams, then open the site | `update-and-open` |
| Just open the site | `open-site` |
| Update automatically every day | `tools/schedule-daily-update` (to stop: `tools/cancel-daily-update`) |
| Put the site online for others | `tools/publish-to-github` |

Use the `.bat` files on Windows; on a Mac the same launchers are in `mac/` as `.command` files.

Don't open `index.html` directly — the page can't load its data that way.

## Your data is safe when you update the program

All data lives in the **`data/`** folder. New releases don't include `data/`, so you can unzip a new version straight over the old one.

- Before every fetch, and before the first edit in each session, `data/` is copied to **`backup/<date-time>/`** (the 20 most recent backups are kept). If something goes wrong, copy the files from a backup back into `data/`.
- Until you've fetched any data, the site shows the samples in `assets/sample/`.
- Data left in the top folder by older versions is moved into `data/` automatically on the first run, and leftover old program files (including the old Chinese-named launchers) are cleaned up.

## Features

**Player bar**: previous / play-pause / next, **continuous play** (each song stops where the next one starts and moves on; highlights play 90 seconds each), **shuffle**, **🎲 random pick**.

**Favourites**: click ♡ on any row; the "♥ 收藏" filter shows only your favourites. Favourites are stored in your browser.

**Share**: 🔗 copies a link that opens the site and plays that song from its timestamp (others can only use it once the site is published — see below).

**Stats**: most-sung songs (with first and latest dates), songs per year, language breakdown. Click a title to play it, or "N 次 ›" to see every performance.

**Search**: Traditional and Simplified Chinese match each other (「周杰伦」 finds 「周杰倫」), as do full-/half-width characters, upper/lower case, and hiragana/katakana.

**Keyboard shortcuts**: `Space` play/pause, `←` `→` previous/next, `R` random pick, `F` favourite the current song, `/` search, `C` add a highlight (edit mode).

**Covers tab**: switches to a YouTube Music–style layout with a large video on the left and the playlist on the right.

## Editing data on the site (edit mode)

When the site is opened with a launcher, **"✎ 編輯模式"** (edit mode) appears at the top and you can change data directly:

- **Songs**: ✎ on a row → edit title, artist, language, timestamp, or delete. Automatic language detection is often wrong (Japanese songs written only in kanji are detected as Chinese) — this is the quickest place to fix it.
- **Highlights**: ✎ → edit the description or timestamp, or delete it.
- **Add highlights while watching**: when something funny happens, press **＋ 精華** in the player bar (or `C`). The current time is filled in for you; just type a short description.
- **Covers & originals**: ✎ → edit title, original artist, type (cover / original / duet), date, or remove it.
- **Collaborations**: the 「🔍 合作影片」 panel at the top of the Covers and Streams tabs → confirm videos found by search, paste a URL to add one, and fetch them now (see "How the data is collected").
- **Streams**: ✎ 編輯 → edit date, guests and tags (click a tag to add or remove it, or type a new one). If a video has gone private or been deleted, click **刪除這場直播** (delete this stream) — its setlist and highlights are removed too.

Your edits are never overwritten by later updates, and deleted songs and highlights won't come back. Deleting asks you to click twice to confirm.

The published GitHub Pages site has no editing — visitors can only view.

## How the data is collected

**Channels** (`channels` in `config.json`):

```json
{ "handle": "@u00_Vtuber", "name": "幽李鈴Uririn Ch." },
{ "handle": "@U00_TwitchVOD", "name": "Twitch VOD", "vod": true, "extraTags": ["Twitch"] }
```

- Main channel: reads the **Live** tab.
- Twitch VOD archive channel (`"vod": true`): reads the **Videos** tab. Videos of **20 minutes or longer** (`minVodMinutes`) count as streams and shorter clips are skipped. Each one gets a "Twitch" tag. **Dates**: if the title or description contains a date (2025/11/03, 2025年11月3日 or 11/3 all work), that date is used; otherwise the upload date. You can correct it on the site.

**Setlists**: for streams whose title contains 歌回 (`songStreamTags`), timestamps are read from the description first, then from top comments.

**Highlights**: for other streams, a full timestamp list in the description is used if there is one; otherwise every timestamp in the top comments is collected (`highlightStreamTags` can limit this to certain stream types).

**Covers & originals**: videos on the main channel's Videos tab whose titles contain words like cover, 翻唱 or 原創 (`coverKeywords`) and that are 15 minutes or shorter.

**Collaborations (covers and streams on other people's channels)**: videos she appears in on other channels aren't on her own channel, so they're handled separately:

- A starter list (`assets/collab_seed.json`) of 34 videos — collab covers found on YouTube and streams tagged 別人家／連動 (on another channel / collab) in UririnStreamList — is added on the first update. Only the video IDs are used; titles, dates and timestamps are fetched fresh from YouTube, and anything already in your data is skipped.
- Every update searches YouTube for her name (`collabSearch`, `nameKeywords`) and puts new videos from other channels into a **"to confirm"** list. Fan clips and highlight compilations (`clipKeywords`) are skipped automatically.
- In edit mode, at the top of the Covers or Streams tab, click **加入翻唱** (add as cover), **加入直播** (add as stream) or **不是** (not her), then **立即抓取** (fetch now). You can also paste a YouTube URL to add one yourself.
- Collab covers are labelled "合作・<channel name>"; streams on other channels are grouped under 「其他頻道」 (other channels) with the 別人家 tag, and their setlists or highlights are collected like any other stream.
- The search runs once per update (one extra request, a few seconds); videos you've rejected or already added never reappear. To turn it off, set `discoverCollabs` to `false`.
- Videos that can't be read (private, deleted or members-only) are skipped automatically.

**Stream tags**: detected from title keywords (`streamTags`); add any that are missing on the site.

**Members-only streams**: can't be read without signing in, so they're skipped and not retried. If you're a member, set `"cookiesFromBrowser": "firefox"` in `config.json` (or chrome, edge, safari; Firefox is recommended on Windows).

**Why later updates are fast**: streams, covers and irrelevant videos already seen are remembered in `data/`. Once a channel tab has been fully scanned, later runs only check the latest 60 videos (`scanLatest`). To rescan everything, delete `data/scan_state.json` or run with `--full`.

## Daily automatic updates

Double-click `tools/schedule-daily-update` and enter a time (e.g. 12:30). The site will update in the background at that time every day while the computer is on. The log is in `data/update.log`.

**Your GitHub Pages site updates automatically too**: once you've published with `tools/publish-to-github`, every scheduled update that finds new data uploads it to GitHub, and the site refreshes a minute or two later. Edits you made on the site are uploaded as well.

- Nothing is uploaded if you haven't published yet, or if there's no new data.
- If an upload fails (for example, your GitHub sign-in expired), it's noted in `update.log` and nothing hangs. Run `tools/publish-to-github` once by hand to sign in again — any updates that weren't sent are uploaded then.
- To turn off automatic uploads, set `"autoPublish"` to `false` in `config.json`.

- Windows uses Task Scheduler, so no window pops up.
- Mac: if this folder is inside Downloads, Documents or Desktop, macOS may block background programs from reading it. If `update.log` stops getting new entries, move the folder somewhere under your home folder and set the schedule again.
- If you move the folder later, run `tools/schedule-daily-update` again so it points to the new location.

## Publishing to GitHub Pages (so others can see it)

1. Install Git from https://git-scm.com/downloads (default options are fine).
2. Create an empty repository on GitHub: **Public**, object format **SHA-1**, and leave README, .gitignore and license **unticked**.
3. Double-click `tools/publish-to-github` and paste the repository's HTTPS address when asked. A GitHub sign-in window appears the first time.
4. In the repository, go to **Settings → Pages**, set Source to **Deploy from a branch**, Branch to **main** and **/ (root)**, then Save. After a minute or two the site is at `https://<your-account>.github.io/<repository-name>/`.

After each update, double-click `tools/publish-to-github` again. `api_key.txt` and `backup/` are never uploaded. Please use this launcher rather than GitHub's web upload, which often misses files starting with a dot (such as `.gitignore`).

## What's in the folder

```
StreamList/
├─ update-and-open.bat    fetch new data and open the site (the one you'll use most)
├─ open-site.bat          just open the site
├─ config.json            settings you can change: names, profile, links, channels, colours, rules
├─ index.html             site entry point (GitHub Pages needs it in the top folder — don't move it)
├─ README.md              this file (README.zh-TW.md is the Chinese version)
├─ tools/                 schedule-daily-update, cancel-daily-update, publish-to-github (Windows)
├─ mac/                   all launchers for Mac
├─ assets/                site code, styles, Traditional/Simplified table; sample/ holds sample data
├─ scripts/               Python: start (launcher), update_from_youtube (fetching), serve (local server), common (shared)
├─ docs/                  screenshot for this README
├─ data/                  your data (created automatically) — never touched by program updates
└─ backup/                automatic backups (created automatically, never uploaded to GitHub)
```

## Command line (advanced)

Open a terminal in this folder (`py` on Windows, `python3` on Mac):

```bash
python3 scripts/update_from_youtube.py                    # fetch new videos only
python3 scripts/update_from_youtube.py --refresh VIDEO_ID # re-read one stream's setlist or highlights
python3 scripts/update_from_youtube.py --full             # reprocess everything (your edits are kept)
python3 scripts/update_from_youtube.py --dry-run          # show results without saving
python3 scripts/serve.py 8000                             # open the site (edit mode)
```

## Optional: YouTube API key

Not required, but faster and less likely to be rate-limited by YouTube. In the [Google Cloud Console](https://console.cloud.google.com/), enable **YouTube Data API v3**, create an **API key**, and paste it into a file named `api_key.txt` in this folder. To switch back to yt-dlp temporarily, add `--use-ytdlp`.

## Troubleshooting

- **"找不到 yt-dlp" (yt-dlp not found)**: the first line of the window shows which Python is being used; run the install command shown in the message. If you downloaded `yt-dlp.exe`, you can also put it in this folder.
- **"Sign in to confirm you're not a bot"**: YouTube is temporarily blocking requests. Wait a while, or set `requestDelay` to 3 in `config.json`.
- **yt-dlp suddenly stops working**: YouTube changed something. The launcher updates yt-dlp every time, and a fix usually arrives within a day.
- **Port 8000 is already in use**: the site is probably already running — close the other console window and try again.
- **Any other error**: take a screenshot of the console window and report it in this repository's **Issues**.

## Special thanks

- **[UririnStreamList](https://shadowgame856-coder.github.io/UririnStreamList/)** by [shadowgame856-coder](https://github.com/shadowgame856-coder) — where this project started. The song and stream views, filtering by language, year and month, playing a song from its timestamp, and the data format all come from this site.
- **[Δ./delutaya 歌枠まとめ・検索](https://delutaya.v-music.fun/)** by 天野ゆきゆき — the layout with the player at the top left, the song list on the right and the player bar at the bottom is based on this site.

Thank you to both authors for making such great fan sites!

## License

The code is released under the [MIT License](LICENSE). Videos, songs and channel content belong to their respective rights holders. This project is not affiliated with the VTuber or her agency.
