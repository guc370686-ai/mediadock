# MediDock

> 一个入口，链接或一句话都能落地成文件。

![MediDock 一图看懂：丢链接或歌名，自动路由到视频/无损音乐/歌单/直链](docs/quickstart.png)

丢一个链接进来，它自己判断该用什么引擎：视频平台下视频，音乐网站下无损音乐，直链文件直接下。或者直接告诉它歌名，它去搜、去下、自动写好标签封面歌词。

不需要会员，不需要 API Key，不需要登录。**换一台电脑，`git clone` + 一条 setup 命令就能用。**

## 为什么做这个

网上下载的工具有个通病：能下视频的下不了音乐，能搜歌的搜不到视频；每个都要自己配环境、装依赖、记一套命令；换个电脑全部重来。

MediDock 把两条实测能跑通的链路合成一个入口：

- **视频**：yt-dlp —— 1800+ 站点的老牌内核，B站免登录就能到 1080p
- **音乐**：[RuiC-MusicDock](https://github.com/HRuiCcc/RuiC-MusicDock) —— 11 音源聚合 + 公开无损镜像，拿到的是真 FLAC（16bit/44.1kHz 起步），不是把 mp3 改后缀

并且把踩过的坑都修进去了：假失败、重复副本、Windows 中文文件名乱码、版权曲目误判……都在下面。

## 60 秒上手

```bash
git clone https://github.com/guc370686-ai/mediadock.git mediadock
cd mediadock
python mediadock.py setup       # 首次装依赖，之后不用再跑
```

然后就是丢东西进去：

```bash
# 视频
python mediadock.py https://www.bilibili.com/video/BV1GJ411x7h7

# 音乐（链接或歌名都行）
python mediadock.py https://music.163.com/song?id=5280822
python mediadock.py 孙燕姿 遇见

# 歌单批量
python mediadock.py playlist "https://music.163.com/#/playlist?id=3778678" --max 20

# 只是想搜搜看
python mediadock.py search "周杰伦 晴天"
```

默认落盘位置：`~/Downloads/mediadock/video` 和 `~/Downloads/mediadock/music`。

## 实测能力矩阵

| 输入 | 引擎 | 实测结果 |
|---|---|---|
| B站视频 | yt-dlp | 1080p / 12.6MB ✓ |
| B站视频转音频 | yt-dlp + ffmpeg | mp3 / 6.6MB ✓ |
| 直链 png/pdf | 纯标准库 HTTP | 原文件 ✓ |
| 网易云单曲链接 | MusicDock 公开镜像 | 真 FLAC 24bit/48kHz ✓ |
| 歌名文字 | 11 音源聚合搜索 | FLAC + 封面 + 歌词 ✓ |
| 网易云歌单 | 歌单 API 批量 | 多首 FLAC ✓ |
| 抖音 / 小红书 | yt-dlp + 浏览器登录态 | 需 `--cookies edge` |

**下不了的情况也说清楚**：会员专享、付费墙、DRM 内容不碰；境外站在本机网络不通时要自己加代理。搜周杰伦《晴天》只会出翻唱和伴奏——版权曲目拿不到原版是现实，工具不会造假。

## 它凭什么能下无损

两个引擎各有来路，都不破解任何东西：

1. **视频**走 yt-dlp 的公开解析，支持 wbi 签名，B站免登录能到 1080p。
2. **音乐**走 MusicDock 的公开接口聚合 + GD 音乐台的公开镜像换 FLAC 直链；拿不到退 320K，再退 128K。下完读真实时长、码率、文件头，10 秒试听片段直接丢弃。最后写 ID3/FLAC 标签 + 内嵌封面 + 歌词，落 `.flac` + `.lrc` + 封面三件套。

真正合法长期免费的部分是 Jamendo / FMA / ccMixter / 维基共享那批 CC 授权音乐。

## 路线设计

```
               ┌─ 直链文件 ────────→ HTTP 直下（无依赖）
用户输入 ──路由─┼─ 视频站链接 ──────→ yt-dlp（1800+ 站）
               ├─ 音乐站单曲 ──────→ 查歌名 → MusicDock 搜索 → 真 FLAC
               ├─ 音乐站歌单 ──────→ MusicDock 歌单 API 批量
               └─ 纯文字歌名 ──────→ MusicDock 11 音源搜索
```

`mediadock.py` 是唯一入口，路由规则在 `classify()`；所有路径/依赖判断集中在 `core/paths.py`，换电脑不用改一行代码。

## 装进 WorkBuddy（三种方式，选一个）

**方式一：对话安装（最省事）**

把下面这句话发给 WorkBuddy，它会自动完成安装和配置：

> 帮我安装这个技能：https://github.com/guc370686-ai/mediadock

**方式二：技能市场上传**

在 WorkBuddy 左侧「专家·技能·连接器 → 技能」里，点 `添加技能 → 上传技能`，把本仓库下载为 ZIP 后拖进去即可。

**方式三：手动放目录**

把这个目录整个放到技能目录即可：

```bash
# Windows
copy /E mediadock "%USERPROFILE%\.workbuddy\skills\mediadock"

# macOS / Linux
cp -r mediadock ~/.workbuddy/skills/
```

之后直接对 WorkBuddy 说「下首孙燕姿的歌」或丢链接，它会自动调用。详细说明见 [SKILL.md](SKILL.md)。

## 已修的坑（都是真踩出来的）

- **假失败**：原版 MusicDock 的 `job.quality_label` 属性不存在，下载成功后一打印就崩，看着像失败。已修。
- **重复入库**：同路径再下一次撞 UNIQUE 约束抛 `IntegrityError`，也是假失败。已修为复用已有记录。
- **重复副本**：原版只按文件名防重名，同一首下两次就多一个 ` (1)` 文件 + 两条曲库记录。加了按 `音源:歌曲ID` 的去重守卫；要重下用 `--force`，旧文件先送回收站。
- **Windows 中文路径乱码**：yt-dlp 控制台用 GBK 输出中文路径，按 UTF-8 解码会导致"下载成功却找不到文件"。改为按输出目录快照 diff 找新文件，编码无关。
- **cobalt 后端过时**：曾尝试 cobalt 自托管实例，B站实现还指望首屏 HTML 里的 `__playinfo__`，已被 B站掐掉；境外站网络不通。故不作为主路径，保留补丁仅作记录。

这些修复以补丁形式放在 `patches/musicdock-harden.patch`，`setup` 会自动打上。

## 目录

```
mediadock/
├── mediadock.py            # 唯一入口
├── core/                   # 内核：路径 / 引导 / 视频 / 音乐 / 清理
├── patches/                # MusicDock 加固补丁
├── bin/                    # yt-dlp 自动下载到这里（不入库）
├── SKILL.md                # WorkBuddy 技能说明
└── README.md
```

## 边界与许可

- 只下公开可访问音源；付费/会员/DRM 内容明确失败，不伪造成功。
- 下载内容仅供个人使用，不要二次分发或商用；CC 音源请逐首核对许可。
- `serve` 只监听 localhost 且无鉴权，不要暴露公网。

许可证见 [LICENSE](LICENSE)。上游项目：[yt-dlp](https://github.com/yt-dlp/yt-dlp)、[RuiC-MusicDock](https://github.com/HRuiCcc/RuiC-MusicDock)，版权归各自作者。

---

如果这个项目帮你省了事，点个 ⭐ 让更多人看到。
