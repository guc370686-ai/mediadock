# -*- coding: utf-8 -*-
"""跨平台路径与依赖解析。

原则：仓库里不出现任何绝对路径。所有「东西在哪」的判断都集中在这个文件，
换一台电脑只需要 `git clone`，剩下的由 `bootstrap` 自动补齐。
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

# ---------------------------------------------------------------- 基本位置

REPO = Path(__file__).resolve().parent.parent
USER_HOME = Path(os.environ.get("MEDIADOCK_HOME") or (Path.home() / ".mediadock"))
CONFIG_PATH = USER_HOME / "config.json"
BIN_DIR = REPO / "bin"
VENDOR_DIR = USER_HOME / "vendor"

MUSICDOCK_REPO_URL = "https://github.com/HRuiCcc/RuiC-MusicDock"
# 我们针对这个 commit 做过补丁与实测，pin 住才能保证补丁必然能打上
MUSICDOCK_PIN = "0ab58d87149806f10f6638466f4275ab1a710f54"

_DEFAULTS = {
    "out_video": "",          # 空 = ~/Downloads/mediadock/video
    "out_music": "",          # 空 = ~/Downloads/mediadock/music
    "ytdlp": "",              # 指定 yt-dlp 可执行文件，空 = 自动找/自动下
    "ffmpeg": "",             # 指定 ffmpeg 所在目录，空 = 自动找
    "musicdock_dir": "",      # 空 = ~/.mediadock/vendor/RuiC-MusicDock
    "musicdock_python": "",   # 空 = 用 musicdock_dir/.venv
    "cobalt_api_url": "",     # 可选备用引擎，空 = 不用
    "cobalt_api_key": "",
    "proxy": "",
    "cookies_from_browser": "",
    "pip_index": "",          # 空 = PyPI 官方；国内可填清华源
}

_ENV_MAP = {
    "MEDIADOCK_YTDLP": "ytdlp",
    "MEDIADOCK_FFMPEG": "ffmpeg",
    "MEDIADOCK_MUSICDOCK": "musicdock_dir",
    "MEDIADOCK_PIP_INDEX": "pip_index",
    "MEDIADOCK_COOKIES": "cookies_from_browser",
    "HTTPS_PROXY": "proxy",
}


def is_windows() -> bool:
    return os.name == "nt"


def exe(name: str) -> str:
    """Windows 上补 .exe，方便拼路径。"""
    return name + ".exe" if is_windows() else name


# ---------------------------------------------------------------- 配置

def load_config() -> dict:
    cfg = dict(_DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception as exc:  # 配置坏了不能拖垮主流程
            print(f"⚠  配置文件解析失败，改用默认值：{exc}", flush=True)
    for env_key, cfg_key in _ENV_MAP.items():
        if os.environ.get(env_key):
            cfg[cfg_key] = os.environ[env_key]
    return cfg


def save_config(updates: dict) -> dict:
    cfg = load_config()
    cfg.update({k: v for k, v in updates.items() if k in _DEFAULTS})
    USER_HOME.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return cfg


def default_out(cfg: dict, kind: str) -> Path:
    """kind: video / music。用户没配就落到 ~/Downloads/mediadock/<kind>。"""
    raw = cfg.get("out_video" if kind == "video" else "out_music") or ""
    path = Path(raw).expanduser() if raw else Path.home() / "Downloads" / "mediadock" / kind
    return path


# ---------------------------------------------------------------- yt-dlp

def _ytdlp_asset_name() -> str:
    """按平台选官方发布的静态可执行文件。"""
    system = platform.system().lower()
    machine = platform.machine().lower()
    if system == "windows":
        return "yt-dlp.exe"
    if system == "darwin":
        return "yt-dlp_macos"
    if "arm" in machine or "aarch64" in machine:
        return "yt-dlp_linux_aarch64"
    return "yt-dlp_linux"


def _module_ytdlp() -> list[str] | None:
    """系统里 pip 装过 yt-dlp 的话，可以直接 python -m yt_dlp 跑。"""
    try:
        r = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--version"],
            capture_output=True, timeout=25, text=True, errors="replace",
        )
        if r.returncode == 0 and r.stdout.strip():
            return [sys.executable, "-m", "yt_dlp"]
    except Exception:
        pass
    return None


def download_ytdlp(target_dir: Path | None = None, quiet: bool = False) -> Path | None:
    """拉一份 yt-dlp 静态可执行文件。官方源不通时依次试国内镜像，全失败返回 None。"""
    target_dir = target_dir or BIN_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    asset = _ytdlp_asset_name()
    dest = target_dir / exe("yt-dlp") if is_windows() else target_dir / "yt-dlp"
    tail = f"yt-dlp/yt-dlp/releases/latest/download/{asset}"
    # 官方在前，后面是国内可达的 GitHub 反代镜像；哪个通用哪个
    urls = [
        f"https://github.com/{tail}",
        f"https://ghfast.top/https://github.com/{tail}",
        f"https://gh-proxy.com/https://github.com/{tail}",
        f"https://ghproxy.net/https://github.com/{tail}",
    ]
    tmp = dest.with_suffix(dest.suffix + ".part")
    for url in urls:
        if not quiet:
            print(f"▸ 下载 yt-dlp（{asset}）← {url.split('/')[2]}", flush=True)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "mediadock"})
            with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as fh:
                shutil.copyfileobj(resp, fh)
            if tmp.stat().st_size < 1024 * 1024:  # 太小说明拿到的是错误页
                raise ValueError(f"文件异常小：{tmp.stat().st_size} bytes")
            tmp.chmod(0o755)
            tmp.replace(dest)
            return dest
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            if not quiet:
                print(f"  ⚠  失败（{str(exc)[:80]}），换下一个源", flush=True)
    if not quiet:
        print("   所有镜像都不通。手动装：pip install -U yt-dlp（工具会自动用 python -m yt_dlp）", flush=True)
    return None


def ytdlp_cmd(cfg: dict | None = None, auto_install: bool = True) -> list[str] | None:
    """返回「怎么调用 yt-dlp」的命令前缀，找不到就返回 None。

    顺序：配置指定 → 仓库 bin/ → PATH → 已安装的 python 模块 → 现场下载。
    """
    cfg = cfg or load_config()

    explicit = (cfg.get("ytdlp") or "").strip()
    if explicit:
        p = Path(explicit).expanduser()
        if p.exists():
            return [str(p)]

    for candidate in (BIN_DIR / exe("yt-dlp"), BIN_DIR / "yt-dlp"):
        if candidate.exists():
            return [str(candidate)]

    hit = shutil.which("yt-dlp")
    if hit:
        return [hit]

    mod = _module_ytdlp()
    if mod:
        return mod

    if auto_install:
        got = download_ytdlp()
        if got:
            return [str(got)]
    return None


def ytdlp_version(prefix: list[str]) -> str:
    try:
        r = subprocess.run(prefix + ["--version"], capture_output=True, timeout=30,
                           text=True, errors="replace")
        return (r.stdout or "").strip().splitlines()[0] if r.returncode == 0 else ""
    except Exception:
        return ""


# ---------------------------------------------------------------- ffmpeg

def find_ffmpeg(cfg: dict | None = None) -> str | None:
    """返回 ffmpeg 所在目录（yt-dlp 的 --ffmpeg-location 用）。"""
    cfg = cfg or load_config()
    explicit = (cfg.get("ffmpeg") or "").strip()
    if explicit:
        p = Path(explicit).expanduser()
        if p.is_dir() and (p / exe("ffmpeg")).exists():
            return str(p)
        if p.is_file():
            return str(p.parent)

    hit = shutil.which("ffmpeg")
    if hit:
        return str(Path(hit).resolve().parent)

    guesses = [
        Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path("/usr/bin"),
        Path.home() / "scoop" / "shims",
        Path("C:/ffmpeg/bin"), Path("C:/Program Files/ffmpeg/bin"),
        Path.home() / ".workbuddy" / "binaries" / "ffmpeg" / "bin",
        Path.home() / "AppData" / "Local" / "ffmpeg",
    ]
    for folder in guesses:
        if (folder / exe("ffmpeg")).exists():
            return str(folder)
    return None


# ---------------------------------------------------------------- MusicDock

def musicdock_dir(cfg: dict | None = None) -> Path:
    cfg = cfg or load_config()
    raw = (cfg.get("musicdock_dir") or "").strip()
    return Path(raw).expanduser() if raw else VENDOR_DIR / "RuiC-MusicDock"


def musicdock_python(cfg: dict | None = None) -> Path:
    """MusicDock 的虚拟环境解释器（要能 import mutagen）。"""
    cfg = cfg or load_config()
    explicit = (cfg.get("musicdock_python") or "").strip()
    if explicit:
        return Path(explicit).expanduser()
    base = musicdock_dir(cfg)
    if is_windows():
        return base / ".venv" / "Scripts" / "python.exe"
    return base / ".venv" / "bin" / "python"


def musicdock_exe(cfg: dict | None = None) -> Path:
    base = musicdock_dir(cfg)
    name = "musicdock.exe" if is_windows() else "musicdock"
    sub = "Scripts" if is_windows() else "bin"
    return base / ".venv" / sub / name


def musicdock_ready(cfg: dict | None = None) -> bool:
    cfg = cfg or load_config()
    py = musicdock_python(cfg)
    exe_path = musicdock_exe(cfg)
    return py.exists() and (exe_path.exists() or (musicdock_dir(cfg) / "musicdock" / "cli.py").exists())


# ---------------------------------------------------------------- 环境自检

def report(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    prefix = ytdlp_cmd(cfg, auto_install=False)
    ff = find_ffmpeg(cfg)
    return {
        "repo": str(REPO),
        "config": str(CONFIG_PATH),
        "python": sys.executable,
        "platform": f"{platform.system()} {platform.machine()}",
        "ytdlp": (" ".join(prefix) if prefix else ""),
        "ytdlp_version": ytdlp_version(prefix) if prefix else "",
        "ffmpeg": ff or "",
        "musicdock_dir": str(musicdock_dir(cfg)),
        "musicdock_ready": musicdock_ready(cfg),
        "out_video": str(default_out(cfg, "video")),
        "out_music": str(default_out(cfg, "music")),
    }
