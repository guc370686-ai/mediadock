---
name: "guc-mediadock"
display_name: "MediaDock 全能下载坞"
display_name_en: "MediaDock Universal Downloader"
description: "给链接就把公开文件存到本地：公开视频、公开音频、歌单整理、直链文件。当用户说下载视频、找首歌、整理歌单、把链接存下来，或给出任何公开的视频或音频链接时使用。"
description_zh: "把一条链接变成能用的本地文件。做自媒体素材归档、公开视频收藏、直链文件下载、个人曲库整理，不必为每种站点装一个工具、记一套命令。丢链接或说句话，它自己选引擎、自动命名、自动归档：1800+ 公开视频站点，公开音源与歌单批量整理，FLAC 与封面歌词一并入库，重复文件自动去重。换台电脑一条命令就绪。只处理公开可访问内容，付费及版权受限资源不支持。"
description_en: "Turn a link into a local file. Archive public videos, save direct-link files, and organize personal media libraries without installing one tool per site. Paste a link or just say what you need: it picks the engine, names the file, and files it away. 1800+ public video sites, public sources and playlists in bulk, FLAC with cover art and lyrics, automatic dedup. One command to set up on any machine. Only publicly accessible content; paid or rights-restricted resources are not supported."
examples_zh: ["下载这个B站视频 https://www.bilibili.com/video/BVxxx", "把这个直链 PDF 存到本地 https://example.com/report.pdf", "把这个公开歌单里能访问的部分整理到曲库"]
examples_en: ["Download this Bilibili video", "Save this direct-link PDF locally", "Organize the accessible parts of this public playlist"]
version: 1.0.0
author: "guc370686-ai"
---

# MediDock · 一个入口，什么都能下

**核心承诺**：丢给它一个链接或一句话，它自己判断该用什么引擎、下到哪、怎么命名。

## 一条命令

```bash
python <技能目录>/mediadock.py <链接或歌名>
```

不需要记子命令——第一个参数不是子命令时自动按 `download` 处理。

| 用户说什么 | 实际执行 | 结果 |
|---|---|---|
| `https://www.bilibili.com/video/BVxxx` | 识别为视频 → yt-dlp | 1080p mp4 → `~/Downloads/mediadock/video` |
| `https://v.douyin.com/xxx` | 识别为视频 → yt-dlp | mp4（必要时读浏览器登录态） |
| `https://music.163.com/song?id=5280822` | 查歌名歌手 → 音乐内核 | 真 FLAC → `~/Downloads/mediadock/music` |
| `https://music.163.com/playlist?id=...` | 识别为歌单 → 批量 | 多首 FLAC + 封面 + 歌词 |
| `https://example.com/file.pdf` | 识别为直链 → HTTP 直下 | 原文件 |
| `孙燕姿 遇见` | 识别为文字 → 音乐搜索下载 | 真 FLAC（已下过会跳过） |

## 首次使用（换电脑必做）

```bash
python mediadock.py setup
```

它会自动：
1. 找 yt-dlp（PATH / python 模块 / 现场从官方 release 下静态二进制，约 30MB）
2. 探测 ffmpeg（不代装，会打印各平台安装命令）
3. 克隆 MusicDock 固定 commit → 建 venv → 装依赖 → 打上我们的加固补丁

国内网络卡可以设置清华源：`python mediadock.py config --set pip_index=https://pypi.tuna.tsinghua.edu.cn/simple`

先自检：`python mediadock.py doctor`。

## 子命令速查

```
mediadock.py setup                          # 装依赖
mediadock.py doctor                         # 环境自检
mediadock.py <链接|歌名>                     # 自动下载（最常用）
mediadock.py search "孙燕姿 遇见" --limit 10  # 只搜不下
mediadock.py playlist "<歌单链接>" --max 20   # 歌单批量
mediadock.py serve                          # 网页听歌界面 :8765
mediadock.py config                         # 看配置
mediadock.py config --set out_music=D:/Music # 改配置
mediadock.py clean                          # 清重复副本（dry run）
mediadock.py clean --apply                  # 真清（送回收站）
```

## 常用参数（跟在链接/歌名后面）

| 参数 | 用途 |
|---|---|
| `--audio` | 视频只提 mp3 |
| `--quality max` / `720` | 视频画质；音乐用 `lossless`/`best`/`standard` |
| `--cookies chrome\|edge\|firefox` | 读浏览器登录态（抖音/小红书/网易云常需要） |
| `--proxy http://127.0.0.1:7890` | 代理（境外站） |
| `--info` | 只探测不下载 |
| `--index 2` | 音乐搜索结果第 3 条 |
| `--max 20` | 歌单最多下 20 首 |
| `--force` | 音乐已下过也重下（旧文件先送回收站） |
| `-o "D:/Music"` | 指定输出目录 |
| `--type` | 手动指定类型，绕过自动识别 |

## 平台能力

| 类型 | 覆盖 |
|---|---|
| 视频（yt-dlp，1800+ 站） | B站、抖音、快手、小红书、微博、西瓜、优酷、腾讯视频、YouTube、X、Instagram、TikTok、Vimeo、Twitch、Reddit、Pinterest |
| 音乐（MusicDock，11 音源） | 网易云、酷我、Audius、ccMixter、Jamendo、FMA、维基共享、5sing；QQ音乐/酷狗默认关闭 |
| 歌单 | 网易云 / 酷我 / QQ 歌单链接批量下 |
| 音频/有声 | 喜马拉雅、播客、任意视频抽音轨 |
| 直链 | 任意 `.mp4/.pdf/.zip/.jpg/...` |

**天花板要说清楚**：只下公开可访问的音源。付费/会员专享拿不到就是拿不到，不伪造成功。搜周杰伦《晴天》出来的是翻唱和伴奏——这是版权现实，不是工具坏了。

## 目录结构（换电脑也只有这些）

```
mediadock/
├── mediadock.py          # 唯一入口
├── core/
│   ├── paths.py          # 跨平台路径/配置/依赖探测（所有"东西在哪"都在这里）
│   ├── bootstrap.py      # 首次安装：yt-dlp / ffmpeg 探测 / MusicDock clone+venv+patch
│   ├── video.py          # 视频与直链内核
│   ├── music.py          # 音乐/歌单/搜索内核
│   └── cleanup.py        # 重复副本清理
├── patches/
│   └── musicdock-harden.patch   # 去重守卫 + 两个假失败 bug 的修复
├── bin/.gitkeep          # yt-dlp 下载后放这里（不入库）
├── SKILL.md
└── README.md
```

**没有任何硬编码的个人路径**。所有状态都在 `~/.mediadock/`（配置）和 `~/.musicdock/`（MusicDock 曲库）。

## 已知边界

- **ffmpeg 不代装**：体积大且各平台装法不同，`setup` 会打印对应命令。没有它，DASH 视频合流和 mp3 转码会失败，单文件视频不受影响。
- **登录态**：抖音/小红书/部分网易云需要浏览器登录态。用 `--cookies edge` 或 `--cookies chrome`，前提是那个浏览器本机登录过。
- **境外网络**：YouTube/TikTok 等在本机网络不通时加 `--proxy`；工具本身不解决网络问题。
- **网易云 403**：yt-dlp 对网易云媒体 CDN 一律 403，所以这类链接强制转音乐内核走公开镜像，不是 yt-dlp 的锅。
- **重复下载**：已加去重守卫（按 `音源:歌曲ID` 查曲库）。要重下加 `--force`，旧文件进回收站，不会生成 `(1)` 副本。
- **服务安全**：`serve` 只监听 `127.0.0.1`，没有鉴权，别暴露公网。

## 给 AI 的调用约定

脚本输出末尾有 `===RESULT===` + JSON。据此判断成败和落盘文件，不要自己猜路径。

- 成功：`{"ok": true, "kind": ..., "files": [...], "out": ...}`
- 音乐跳过：`{"ok": true, "skipped": true, ...}`
- 失败：`{"ok": false, "error": "..."}`

`doctor` 返回 `{"ok": true, "doctor": {...}}`，可据此告知用户缺什么依赖。
