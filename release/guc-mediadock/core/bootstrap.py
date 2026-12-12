# -*- coding: utf-8 -*-
"""依赖引导：把「别人电脑上的第一次运行」变成一条命令。

- yt-dlp：截图顺序查找，找不到就下官方静态可执行文件
- ffmpeg：只探测并给出各平台安装指令（体积大，不代装）
- MusicDock：git clone 固定 commit → 建 venv → pip install → 打我们的补丁
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from . import paths


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 900) -> tuple[int, str]:
    try:
        r = subprocess.run(
            cmd, cwd=str(cwd) if cwd else None, capture_output=True,
            timeout=timeout, text=True, errors="replace",
        )
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except FileNotFoundError:
        return 127, f"找不到命令：{cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"超时：{' '.join(cmd[:3])}"


def ensure_ytdlp(cfg: dict, quiet: bool = False) -> list[str] | None:
    prefix = paths.ytdlp_cmd(cfg, auto_install=True)
    if prefix and not quiet:
        ver = paths.ytdlp_version(prefix)
        print(f"✓ yt-dlp：{ver or '已就绪'}（{' '.join(prefix)}）")
    return prefix


def ensure_ffmpeg(cfg: dict, quiet: bool = False) -> str | None:
    folder = paths.find_ffmpeg(cfg)
    if folder:
        if not quiet:
            print(f"✓ ffmpeg：{folder}")
        return folder
    if not quiet:
        print("⚠  没找到 ffmpeg —— 合并音视频、转 mp3 会失败（单文件视频仍可下）")
        print("   Windows: winget install Gyan.FFmpeg    或  scoop install ffmpeg")
        print("   macOS  : brew install ffmpeg")
        print("   Linux  : sudo apt install ffmpeg")
    return None


def apply_patch(repo: Path, patch_file: Path) -> tuple[bool, str]:
    if not patch_file.exists():
        return False, "补丁文件不存在"
    code, out = _run(["git", "apply", "--check", str(patch_file)], cwd=repo)
    if code != 0:
        if "already" in out.lower() or "patch does not apply" in out.lower():
            return False, "补丁可能已经打过"
        return False, out.strip()[:300]
    code, out = _run(["git", "apply", str(patch_file)], cwd=repo)
    return code == 0, out.strip()[:300]


def _copy_bundled_vendor(target: Path) -> bool:
    """优先用技能包内置的 MusicDock 源码（打成 zip），彻底免 git clone。

    源码压成 _vendor/musicdock-src.zip 是为了满足技能市场「最多两级目录」的限制，
    这里解压还原成正常目录结构。兼容旧版直接放目录的形态。
    """
    import zipfile
    archive = paths.REPO / "_vendor" / "musicdock-src.zip"
    if archive.exists():
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive) as vz:
                vz.extractall(target)
            return (target / "musicdock" / "cli.py").exists()
        except Exception:
            return False
    bundled = paths.REPO / "_vendor" / "RuiC-MusicDock"
    if not (bundled / "musicdock" / "cli.py").exists():
        return False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        ignore = shutil.ignore_patterns(".git", ".venv", "__pycache__", "*.egg-info", "*.pyc")
        shutil.copytree(bundled, target, ignore=ignore, dirs_exist_ok=True)
        return True
    except Exception:
        return False


def ensure_musicdock(cfg: dict, quiet: bool = False, force: bool = False) -> bool:
    """把 MusicDock 装到 ~/.mediadock/vendor/RuiC-MusicDock（venv 齐全）。

    优先用包内 _vendor（已打补丁，免联网免 git）；没有才回退到 git clone。
    """
    target = paths.musicdock_dir(cfg)
    if paths.musicdock_ready(cfg) and not force:
        if not quiet:
            print(f"✓ MusicDock：{target}")
        return True

    used_bundled = False
    if not target.exists() or force:
        used_bundled = _copy_bundled_vendor(target)
        if used_bundled:
            if not quiet:
                print("✓ 用内置 MusicDock 源码（已打补丁，无需联网克隆）")
        else:
            git = shutil.which("git")
            if not git:
                if not quiet:
                    print("✗ 需要 git 才能装 MusicDock（音乐功能）。装了 git 再跑 setup。")
                return False
            target.parent.mkdir(parents=True, exist_ok=True)
            if not quiet:
                print(f"▸ 克隆 MusicDock 到 {target} …")
            code, out = _run([git, "clone", "--quiet", paths.MUSICDOCK_REPO_URL, str(target)], timeout=600)
            if code != 0:
                if not quiet:
                    print(f"✗ 克隆失败：{out.strip()[:200]}")
                return False
            code, out = _run([git, "checkout", "--quiet", paths.MUSICDOCK_PIN], cwd=target)
            if code != 0 and not quiet:
                print(f"⚠  没能切到锁定版本 {paths.MUSICDOCK_PIN[:8]}，继续用默认分支")

    patch_file = paths.REPO / "patches" / "musicdock-harden.patch"
    if used_bundled:
        # 内置源码已是打过补丁的版本，跳过（再打会 "patch does not apply"）
        if not quiet:
            print("✓ mediadock 补丁已内置")
    else:
        ok, msg = apply_patch(target, patch_file)
        if not quiet:
            print("✓ 已打上 mediadock 补丁（去重守卫 + 入库容错）" if ok else f"⚠  补丁未打：{msg}")

    venv_dir = target / ".venv"
    if not venv_dir.exists():
        if not quiet:
            print("▸ 创建虚拟环境…")
        code, out = _run([sys.executable, "-m", "venv", str(venv_dir)], timeout=300)
        if code != 0:
            if not quiet:
                print(f"✗ venv 创建失败：{out.strip()[:200]}")
            return False

    py = paths.musicdock_python(cfg)
    if not py.exists():
        if not quiet:
            print(f"✗ 找不到虚拟环境解释器：{py}")
        return False

    pip_cmd = [str(py), "-m", "pip", "install", "--quiet", "-e", str(target)]
    index = (cfg.get("pip_index") or "").strip()
    if index:
        pip_cmd += ["-i", index]
    if not quiet:
        print("▸ 安装依赖（首次约 1–3 分钟）…")
    code, out = _run(pip_cmd, cwd=target, timeout=1800)
    if code != 0:
        if not quiet:
            print(f"✗ 依赖安装失败：{out.strip()[-400:]}")
        return False

    ready = paths.musicdock_ready(cfg)
    if not quiet:
        print("✓ MusicDock 就绪" if ready else "✗ MusicDock 装完了但仍不可用，看看上面的报错")
    return ready


def setup(cfg: dict, with_music: bool = True) -> int:
    print("=== mediadock 环境自检 ===")
    ytd = ensure_ytdlp(cfg)
    ff = ensure_ffmpeg(cfg)
    md = ensure_musicdock(cfg, quiet=not with_music) if with_music else paths.musicdock_ready(cfg)

    print("\n=== 结果 ===")
    print(f"  yt-dlp    : {'✓' if ytd else '✗'}")
    print(f"  ffmpeg    : {'✓ ' + ff if ff else '✗（合并/转码会受限）'}")
    print(f"  MusicDock : {'✓' if md else '✗（音乐功能不可用，视频/直链不受影响）'}")
    print(f"  配置      : {paths.CONFIG_PATH}")
    print(f"  视频目录  : {paths.default_out(cfg, 'video')}")
    print(f"  音乐目录  : {paths.default_out(cfg, 'music')}")
    return 0 if ytd else 3
