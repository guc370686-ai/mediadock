# -*- coding: utf-8 -*-
"""视频 / 直链内核（源自 cobalt-downloader 的实测版本，去掉不可用的 cobalt 兜底）。

路由：直链文件 → HTTP 直下；页面链接 → yt-dlp（1800+ 站点）。
"""

from __future__ import annotations

import json
import re
import subprocess
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from . import paths

FILE_SUFFIXES = {
    ".mp4", ".mkv", ".webm", ".mov", ".avi", ".flv", ".ts", ".m3u8",
    ".mp3", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".aac",
    ".zip", ".rar", ".7z", ".tar", ".gz", ".iso", ".apk", ".exe", ".msi", ".dmg",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".txt",
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".psd",
}

MEDIA_HOSTS = (
    "youtube.com", "youtu.be", "bilibili.com", "b23.tv", "acfun.cn",
    "douyin.com", "iesdouyin.com", "kuaishou.com", "ixigua.com",
    "xiaohongshu.com", "xhslink.com", "weibo.com", "weibo.cn",
    "tiktok.com", "twitter.com", "x.com", "instagram.com", "facebook.com",
    "fb.watch", "threads.net", "vimeo.com", "dailymotion.com", "twitch.tv",
    "soundcloud.com", "bandcamp.com", "spotify.com",
    "qq.com", "v.qq.com", "iqiyi.com", "youku.com", "mgtv.com", "le.com",
    "reddit.com", "tumblr.com", "pinterest.com", "snapchat.com",
    "streamable.com", "rumble.com", "bitchute.com", "vk.com", "ok.ru",
    "loom.com", "imgur.com", "giphy.com", "ted.com", "coursera.org",
)


@dataclass
class Options:
    """一次下载的选项，由统一入口填。"""
    quality: str = "1080"
    audio: bool = False          # 只提音频（mp3）
    subs: bool = False           # 下字幕并内嵌
    playlist: bool = False       # 允许合集/播放列表
    cookies_browser: str = ""    # chrome/edge/firefox/...
    cookies_file: str = ""
    proxy: str = ""
    info: bool = False
    extras: dict = field(default_factory=dict)


# ---------------------------------------------------------------- 判定

def is_url(text: str) -> bool:
    return bool(re.match(r"^https?://", (text or "").strip(), re.I))


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def is_media_page(url: str) -> bool:
    host = host_of(url)
    return any(host == h or host.endswith("." + h) for h in MEDIA_HOSTS)


def is_direct_file(url: str) -> bool:
    path = (urlparse(url).path or "").lower()
    return Path(path).suffix in FILE_SUFFIXES


# ---------------------------------------------------------------- 直链

def http_download(url: str, out_dir: Path, filename: str | None = None,
                  proxy: str = "") -> Path:
    """纯标准库下载直链，不依赖 curl（Windows 上更稳）。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    name = safe_name(filename or Path(urlparse(url).path).name or "download")
    target = out_dir / name
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy} if proxy else {})
    )
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36"
    })
    with opener.open(req, timeout=120) as resp, open(target, "wb") as fh:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(262144)
            if not chunk:
                break
            fh.write(chunk)
            done += len(chunk)
            if total and done % (4 * 262144) < 262144:
                print(f"\r   {done * 100 // total:3d}%  {human_size(done)}", end="", flush=True)
    if total:
        print()
    if not target.exists() or target.stat().st_size == 0:
        target.unlink(missing_ok=True)
        raise RuntimeError("直链下载为空文件（链接可能已失效或需要登录）")
    return target


# ---------------------------------------------------------------- yt-dlp

def _decode_line(raw: bytes) -> str:
    """Windows 控制台可能用 GBK 输出，逐行做多编码兜底。"""
    for enc in ("utf-8", "cp936", "mbcs"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def snapshot(directory: Path) -> dict:
    """目录快照：路径 -> (size, mtime)。下载后比对找新文件，绕开控制台编码问题。"""
    out = {}
    if not directory.exists():
        return out
    for p in directory.rglob("*"):
        if p.is_file() and p.suffix not in (".part", ".ytdl"):
            try:
                st = p.stat()
                out[p] = (st.st_size, st.st_mtime)
            except OSError:
                pass
    return out


def build_cmd(cfg: dict, prefix: list[str], url: str, out_dir: Path, opts: Options) -> list[str]:
    q = "9999" if opts.quality in ("max", "") else opts.quality
    cmd = prefix + [
        "--no-warnings", "--newline", "--no-mtime",
        "--retries", "5", "--fragment-retries", "10",
        "--concurrent-fragments", "4",
        "-P", str(out_dir),
        "-o", "%(title).80s [%(id)s].%(ext)s",
        "--print", "after_move:filepath",
    ]
    if paths.is_windows():
        cmd.append("--windows-filenames")
    cmd.append("--yes-playlist" if opts.playlist else "--no-playlist")

    if opts.audio:
        cmd += ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "0"]
    else:
        cmd += ["-f", f"bv*[height<={q}]+ba/b[height<={q}]/bv*+ba/b",
                "--merge-output-format", "mp4", "--remux-video", "mp4"]
        if opts.subs:
            cmd += ["--write-subs", "--write-auto-subs",
                    "--sub-langs", "zh-Hans,zh-CN,zh,en", "--embed-subs"]

    browser = opts.cookies_browser or cfg.get("cookies_from_browser") or ""
    if browser:
        cmd += ["--cookies-from-browser", browser]
    if opts.cookies_file:
        cmd += ["--cookies", opts.cookies_file]
    proxy = opts.proxy or cfg.get("proxy") or ""
    if proxy:
        cmd += ["--proxy", proxy]

    ff = paths.find_ffmpeg(cfg)
    if ff:
        cmd += ["--ffmpeg-location", ff]

    return cmd + [url]


def probe(cfg: dict, prefix: list[str], url: str, opts: Options) -> dict:
    cmd = prefix + ["--no-warnings", "--dump-single-json", "--skip-download",
                    "--no-playlist" if not opts.playlist else "--yes-playlist"]
    browser = opts.cookies_browser or cfg.get("cookies_from_browser") or ""
    if browser:
        cmd += ["--cookies-from-browser", browser]
    if opts.cookies_file:
        cmd += ["--cookies", opts.cookies_file]
    proxy = opts.proxy or cfg.get("proxy") or ""
    if proxy:
        cmd += ["--proxy", proxy]
    cmd.append(url)

    r = subprocess.run(cmd, capture_output=True, timeout=180, text=True, errors="replace")
    if r.returncode != 0:
        tail = (r.stderr or "").strip().splitlines()
        raise RuntimeError(tail[-1] if tail else "探测失败")
    data = json.loads(r.stdout)
    return {
        "title": data.get("title"),
        "uploader": data.get("uploader") or data.get("channel"),
        "duration": data.get("duration"),
        "extractor": data.get("extractor_key") or data.get("extractor"),
        "url": data.get("webpage_url"),
        "format_count": len(data.get("formats") or []),
        "entries": len(data.get("entries") or []) if data.get("entries") else 1,
    }


def run(cfg: dict, prefix: list[str], url: str, out_dir: Path, opts: Options) -> list[Path]:
    """跑 yt-dlp，只打关键进度；用目录快照确定产出文件。"""
    print("⬇  yt-dlp 下载中…", flush=True)
    before = snapshot(out_dir)
    proc = subprocess.Popen(
        build_cmd(cfg, prefix, url, out_dir, opts),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0,
    )
    tail, last_pct = [], -10
    assert proc.stdout is not None
    for raw in iter(proc.stdout.readline, b""):
        line = _decode_line(raw).rstrip()
        if not line:
            continue
        tail.append(line)
        if len(tail) > 60:
            tail.pop(0)
        m = re.search(r"\[download\]\s+(\d{1,3}(?:\.\d+)?)%", line)
        if m:
            pct = int(float(m.group(1)))
            if pct - last_pct >= 10:
                last_pct = pct
                print(f"   ── {pct}%", flush=True)
            continue
        if re.search(r"\[(Merger|ExtractAudio|FixupM3u8|VideoConvertor|Metadata)\]", line):
            print("   " + line.strip(), flush=True)
    proc.wait()

    after = snapshot(out_dir)
    files = [p for p, meta in after.items() if before.get(p) != meta]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    if proc.returncode != 0:
        errs = [l for l in tail if "ERROR" in l or "错误" in l]
        raise RuntimeError("yt-dlp 失败：" + ("; ".join(errs[-2:]) if errs else "；".join(tail[-2:])))
    return files


# ---------------------------------------------------------------- 工具

def safe_name(name: str, fallback: str = "download") -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", (name or "").strip()).strip(" .")
    if len(name) > 150:
        stem, dot, ext = name.rpartition(".")
        name = (stem[:140] + dot + ext) if dot else name[:150]
    return name or fallback


def human_size(n: float) -> str:
    if not n:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f}{unit}" if unit != "B" else f"{int(n)}B"
        n /= 1024
    return f"{n:.1f}GB"


def download(cfg: dict, url: str, out_dir: Path, opts: Options) -> dict:
    """直链或页面，返回 {"engine":..., "files":[...]}。"""
    prefix = paths.ytdlp_cmd(cfg)
    proxy = opts.proxy or cfg.get("proxy") or ""

    if opts.info:
        if not prefix:
            raise RuntimeError("找不到 yt-dlp，无法探测")
        return {"engine": "info", "meta": probe(cfg, prefix, url, opts)}

    if is_direct_file(url) and not is_media_page(url):
        target = http_download(url, out_dir, proxy=proxy)
        return {"engine": "direct", "files": [target]}

    if not prefix:
        raise RuntimeError("找不到 yt-dlp（先跑 `mediadock.py setup`，或 pip install yt-dlp）")

    try:
        files = run(cfg, prefix, url, out_dir, opts)
        return {"engine": "ytdlp", "files": files}
    except Exception as exc:
        raise RuntimeError(str(exc)) from exc
