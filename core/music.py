# -*- coding: utf-8 -*-
"""音乐内核：把音乐请求交给 MusicDock（多音源搜歌 + 无损镜像）。

关键点：
- MusicDock 本身是别人的项目，我们不复制它的代码，只负责「装上、跑对、修掉坑」。
- 首次使用会自动 clone + 建 venv + pip install + 打补丁（见 core/bootstrap.py）。
- MusicDock 自己的曲库仍在它默认的 ~/.musicdock，不搬动，免得用户已有记录失效。
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import bootstrap, paths

MUSICDOCK_HOME = Path.home() / ".musicdock"      # MusicDock 自己的数据目录
DB = MUSICDOCK_HOME / "library.db"
DEFAULT_PORT = 8765


# ---------------------------------------------------------------- 基础

def _decode(raw: bytes) -> str:
    for enc in ("utf-8", "cp936", "mbcs"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def _run(args: list[str], timeout: int = 1200) -> tuple[int, str]:
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        proc = subprocess.run(args, capture_output=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return 124, "命令超时（网络太慢或镜像卡住，稍后重试）"
    return proc.returncode, _decode(proc.stdout or b"") + _decode(proc.stderr or b"")


def ensure(cfg: dict, quiet: bool = False) -> bool:
    """确保 MusicDock 可用；不可用就当场装。"""
    if paths.musicdock_ready(cfg):
        return True
    if not quiet:
        print("▸ 这台机器上还没有 MusicDock，先装一下（首次约 1–3 分钟）…", flush=True)
    return bootstrap.ensure_musicdock(cfg, quiet=quiet)


def exe_cmd(cfg: dict) -> list[str]:
    exe = paths.musicdock_exe(cfg)
    if exe.exists():
        return [str(exe)]
    py = paths.musicdock_python(cfg)
    repo = paths.musicdock_dir(cfg)
    return [str(py), "-m", "musicdock.cli"] if (repo / "musicdock").exists() else [str(py)]


# ---------------------------------------------------------------- 曲库设置

def set_save_dir(path: Path) -> bool:
    """下载目录存在 MusicDock 的 SQLite 设置里，改这里才生效。"""
    if not DB.exists():
        return False
    try:
        path.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(DB) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT INTO settings(key, value) VALUES('save_dir', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(path),),
            )
            conn.commit()
        return True
    except Exception as exc:
        print(f"⚠  改下载目录失败（用默认目录继续）：{exc}")
        return False


def current_save_dir() -> Path:
    try:
        with sqlite3.connect(DB) as conn:
            row = conn.execute("SELECT value FROM settings WHERE key='save_dir'").fetchone()
        if row and row[0]:
            return Path(row[0])
    except Exception:
        pass
    return Path.home() / "Music" / "MusicDock"


# ---------------------------------------------------------------- 读音频信息

_PROBE = (
    "import json,sys\n"
    "from mutagen import File as MF\n"
    "a = MF(sys.argv[1]); i = a.info\n"
    "tags = {k: str(v) for k, v in (a.tags or {}).items() if k in ('title', 'artist', 'album')}\n"
    "print(json.dumps({'codec': type(a).__name__,"
    " 'bits': getattr(i, 'bits_per_sample', None),"
    " 'sample_rate': getattr(i, 'sample_rate', None),"
    " 'bitrate_kbps': round(float(getattr(i, 'bitrate', 0)) / 1000),"
    " 'duration': round(float(i.length), 1), 'tags': tags}, ensure_ascii=False))"
)


def probe(cfg: dict, path: Path) -> dict:
    """用 MusicDock 的 venv 读真实编码，证明不是试听片段。"""
    info = {"path": str(path), "size": path.stat().st_size if path.exists() else 0}
    py = paths.musicdock_python(cfg)
    if not path.exists() or not py.exists():
        return info
    try:
        r = subprocess.run([str(py), "-c", _PROBE, str(path)],
                           capture_output=True, timeout=60)
        if r.returncode == 0:
            info.update(json.loads(_decode(r.stdout).strip().splitlines()[-1]))
    except Exception:
        pass
    return info


def newest_files(directory: Path, since: float) -> list[Path]:
    if not directory.exists():
        return []
    files = [
        p for p in directory.iterdir()
        if p.is_file() and p.stat().st_mtime >= since - 1
        and p.suffix.lower() in {".flac", ".mp3", ".m4a", ".ogg", ".wav", ".opus"}
    ]
    files.sort(key=lambda p: p.stat().st_mtime)
    return files


# ---------------------------------------------------------------- 搜歌

def search(cfg: dict, keyword: str, limit: int = 10, sources: str = "") -> int:
    if not ensure(cfg):
        return 3
    cmd = exe_cmd(cfg) + ["search", keyword, "--limit", str(limit)]
    if sources:
        cmd += ["--sources", sources]
    rc, out = _run(cmd, timeout=180)
    print(out.strip())
    return rc


# ---------------------------------------------------------------- 下载

def download(cfg: dict, keyword: str, index: int = 0, quality: str = "lossless",
             out_dir: Path | None = None, force: bool = False,
             limit: int = 8, sources: str = "", no_skip: bool = False) -> dict:
    if not ensure(cfg):
        raise RuntimeError("MusicDock 没能装起来，音乐功能不可用（见上面报错）")

    target_dir = Path(out_dir) if out_dir else paths.default_out(cfg, "music")
    set_save_dir(target_dir)
    started = time.time()

    cmd = exe_cmd(cfg) + ["download", keyword, "--index", str(index),
                          "--limit", str(limit), "--quality", quality]
    if sources:
        cmd += ["--sources", sources]
    if force:
        cmd.append("--force")
    if no_skip:
        cmd.append("--no-skip")
    rc, out = _run(cmd)
    print(out.strip())

    skipped = [l.split("已存在，跳过：", 1)[1].strip()
               for l in out.splitlines() if "已存在，跳过：" in l]
    if skipped:
        p = Path(skipped[0])
        print(f"\n⏭  已在曲库，跳过：{p.name}")
        return {"skipped": True, "files": [probe(cfg, p)] if p.exists() else []}

    files: list[Path] = []
    for line in out.splitlines():
        if "完成：" in line:
            raw = line.split("完成：", 1)[1].rsplit("（", 1)[0].strip()
            p = Path(raw)
            if p.exists():
                files.append(p)
    if not files:
        files = newest_files(target_dir, started)
    if rc != 0 or not files:
        raise RuntimeError("没拿到文件（多半是只有会员音源、镜像 503、或搜到的是伴奏）")
    return {"skipped": False, "files": [probe(cfg, p) for p in files]}


# ---------------------------------------------------------------- 歌单

def api_call(port: int, method: str, path: str, body: dict | None = None, timeout: int = 60):
    url = f"http://127.0.0.1:{port}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def ensure_server(cfg: dict, port: int = DEFAULT_PORT) -> bool:
    try:
        api_call(port, "GET", "/api/health", timeout=3)
        return True
    except Exception:
        pass
    print(f"▸ 后台启动 MusicDock 服务（:{port}）…", flush=True)
    subprocess.Popen(
        exe_cmd(cfg) + ["serve", "--port", str(port), "--no-open"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    for _ in range(30):
        time.sleep(1)
        try:
            api_call(port, "GET", "/api/health", timeout=2)
            return True
        except Exception:
            continue
    return False


def playlist(cfg: dict, url: str, max_items: int = 0, quality: str = "lossless",
             out_dir: Path | None = None, port: int = DEFAULT_PORT) -> dict:
    if not ensure(cfg):
        raise RuntimeError("MusicDock 不可用")
    if not ensure_server(cfg, port):
        raise RuntimeError(f"服务起不来，看 {MUSICDOCK_HOME}/musicdock.log")

    target_dir = Path(out_dir) if out_dir else paths.default_out(cfg, "music")
    set_save_dir(target_dir)
    started = time.time()

    parsed = api_call(port, "POST", "/api/playlist", {"url": url}, timeout=90)
    tracks = parsed.get("tracks") or []
    print(f"▸ 歌单：{parsed.get('title')}（{parsed.get('source')}，{parsed.get('count')} 首）")
    if not tracks:
        raise RuntimeError("歌单里没解析到曲目")

    chosen = tracks[:(max_items or len(tracks))]
    print(f"▸ 入队 {len(chosen)} 首，音质 {quality} → {target_dir}")
    api_call(port, "POST", "/api/downloads",
             {"items": [{"uid": t["uid"]} for t in chosen], "quality": quality}, timeout=90)

    done = failed = 0
    while True:
        time.sleep(2)
        snap = api_call(port, "GET", "/api/downloads", timeout=30)
        active = snap.get("active") or []
        ids = {t["uid"] for t in chosen}
        mine = [j for j in (snap.get("recent") or []) if j.get("track", {}).get("uid") in ids]
        done = len([j for j in mine if j.get("status") == "done"])
        failed = len([j for j in mine if j.get("status") == "failed"])
        print(f"\r  完成 {done} / 失败 {failed} / 进行中 {len(active)}（共 {len(chosen)}）",
              end="", flush=True)
        if not active and done + failed >= len(chosen):
            break
    print()
    files = newest_files(target_dir, started)
    return {"done": done, "failed": failed, "dir": str(target_dir),
            "files": [str(p) for p in files[:50]]}


def serve(cfg: dict, port: int = DEFAULT_PORT) -> int:
    if not ensure(cfg):
        return 3
    return subprocess.call(exe_cmd(cfg) + ["serve", "--port", str(port)])


# ---------------------------------------------------------------- 链接解析

def netease_meta(url: str) -> tuple[str, str] | None:
    """网易云单曲链接 → (歌名, 歌手)，用来转成关键词再搜。"""
    import re
    m = re.search(r"[?&#]id=(\d+)", url)
    if not m or "music.163.com" not in url:
        return None
    try:
        req = urllib.request.Request(
            f"https://music.163.com/api/song/detail?ids=[{m.group(1)}]",
            headers={"Referer": "https://music.163.com/",
                     "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        song = (data.get("songs") or [{}])[0]
        name = song.get("name") or ""
        artist = ((song.get("artists") or [{}])[0]).get("name") or ""
        return (name, artist) if name else None
    except Exception:
        return None
