# -*- coding: utf-8 -*-
"""生成 WorkBuddy 开放平台上架包（可重复运行）。

产出：
  release/guc-mediadock/          上架源目录（顶层就是 SKILL.md）
  release/icon-512.png            市场图标 512x512 PNG
  release/guc-mediadock-v1.0.0.zip 上传用 zip（顶层直接 SKILL.md）

用法：python build_release.py
"""
from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REL = ROOT / "release" / "guc-mediadock"
OUT = ROOT / "release"
ICON = OUT / "icon-512.png"
NAME = "guc-mediadock"
VERSION = "1.0.0"          # 发新版本只改这里，文件名/frontmatter 自动跟着变
ZIP = OUT / f"guc-mediadock-v{VERSION}.zip"

# ---- 1. 合规 frontmatter（8 必填字段 + examples 各 3 条）----
# 所有值用双引号包裹；值内不出现半角「冒号+空格」，规避 YAML 冒号炸弹。
FM = '''---
name: "guc-mediadock"
display_name: "MediaDock 全能下载坞"
display_name_en: "MediaDock Universal Downloader"
description: "给链接就把公开文件存到本地：公开视频、公开音频、歌单整理、直链文件。当用户说下载视频、找首歌、整理歌单、把链接存下来，或给出任何公开的视频或音频链接时使用。"
description_zh: "把一条链接变成能用的本地文件。做自媒体素材归档、公开视频收藏、直链文件下载、个人曲库整理，不必为每种站点装一个工具、记一套命令。丢链接或说句话，它自己选引擎、自动命名、自动归档：1800+ 公开视频站点，公开音源与歌单批量整理，FLAC 与封面歌词一并入库，重复文件自动去重。换台电脑一条命令就绪。只处理公开可访问内容，付费及版权受限资源不支持。"
description_en: "Turn a link into a local file. Archive public videos, save direct-link files, and organize personal media libraries without installing one tool per site. Paste a link or just say what you need: it picks the engine, names the file, and files it away. 1800+ public video sites, public sources and playlists in bulk, FLAC with cover art and lyrics, automatic dedup. One command to set up on any machine. Only publicly accessible content; paid or rights-restricted resources are not supported."
examples_zh: ["下载这个B站视频 https://www.bilibili.com/video/BVxxx", "把这个直链 PDF 存到本地 https://example.com/report.pdf", "把这个公开歌单里能访问的部分整理到曲库"]
examples_en: ["Download this Bilibili video", "Save this direct-link PDF locally", "Organize the accessible parts of this public playlist"]
version: {version}
author: "guc370686-ai"
---
'''


def build_skill_md() -> str:
    src = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n.*?\n---\s*\n", src, re.S)
    body = src[m.end():] if m else src
    return FM.format(version=VERSION) + "\n" + body.lstrip("\n")


def build_icon() -> None:
    """512x512 PNG，简单几何图形，压缩后远小于 500KB。"""
    from PIL import Image, ImageDraw

    S = 1024  # 先 2x 画，再缩到 512 抗锯齿
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 圆角深蓝底
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=230, fill=(19, 27, 58, 255))
    # 顶部一道青色高光
    d.rounded_rectangle([70, 70, S - 70, 96], radius=13, fill=(53, 222, 196, 255))
    # 中央浅色圆盘
    d.ellipse([232, 210, 792, 770], fill=(30, 43, 88, 255), outline=(53, 222, 196, 255), width=14)

    # 下载箭头（竖杆 + 三角）
    d.rounded_rectangle([492, 300, 532, 560], radius=18, fill=(240, 248, 255, 255))
    d.polygon([(396, 520), (628, 520), (512, 672)], fill=(53, 222, 196, 255))
    # 托盘
    d.rounded_rectangle([336, 700, 688, 748], radius=22, fill=(240, 248, 255, 255))

    # 音符点缀（右上）
    d.ellipse([690, 236, 742, 288], fill=(240, 248, 255, 255))
    d.rounded_rectangle([732, 240, 752, 372], radius=9, fill=(240, 248, 255, 255))
    d.polygon([(752, 240), (752, 292), (808, 268)], fill=(240, 248, 255, 255))

    img.resize((512, 512), Image.LANCZOS).save(ICON, "PNG", optimize=True)


def copy_payload() -> None:
    if REL.exists():
        shutil.rmtree(REL)
    REL.mkdir(parents=True)
    (REL / "SKILL.md").write_text(build_skill_md(), encoding="utf-8")

    for f in ["mediadock.py", "README.md", "requirements.txt",
              "setup.bat", "setup.sh", "LICENSE", "一键下载.bat"]:
        shutil.copy2(ROOT / f, REL / f)

    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "yt-dlp*", ".venv")
    for dname in ["core", "patches", "docs", "bin"]:
        shutil.copytree(ROOT / dname, REL / dname, ignore=ignore)

    # 内置已打补丁的 MusicDock 源码。
    # 平台只接受两级目录（根/二级/文件），所以把整个源码压成单个 zip 放进 _vendor/，
    # 外层保持两级；setup 时由 bootstrap 解压还原，免 git clone、彻底绕开 GitHub。
    vendored = Path.home() / ".mediadock" / "vendor" / "RuiC-MusicDock"
    (REL / "_vendor").mkdir(parents=True, exist_ok=True)
    if (vendored / "musicdock" / "cli.py").exists():
        vend_ignore = shutil.ignore_patterns(
            ".git", ".venv", "__pycache__", "*.egg-info", "*.pyc", "tests", "docs"
        )
        with zipfile.ZipFile(REL / "_vendor" / "musicdock-src.zip", "w",
                             zipfile.ZIP_DEFLATED, compresslevel=9) as vz:
            for p in sorted(vendored.rglob("*")):
                if not p.is_file():
                    continue
                rel = p.relative_to(vendored)
                parts = rel.parts
                if any(x in parts for x in (".git", ".venv", "__pycache__", "tests", "docs")):
                    continue
                if any(x.endswith(".pyc") for x in parts) or any("egg-info" in x for x in parts):
                    continue
                vz.write(p, rel.as_posix())
    else:
        print("⚠  未找到已打补丁的 MusicDock 源码，内置 vendor 跳过（setup 将回退到 git clone）")


def pack_zip() -> None:
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(REL.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(REL).as_posix())


def validate() -> None:
    """对照官方文档做本地预检，尽量把解析失败挡在上传之前。"""
    text = (REL / "SKILL.md").read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    assert m, "SKILL.md 缺少 frontmatter"
    fm = m.group(1)

    required = ["name", "display_name", "display_name_en", "description",
                "description_zh", "description_en", "version", "author"]
    for k in required:
        assert re.search(rf"^{k}:\s", fm, re.M), f"缺少必填字段：{k}"

    assert re.search(r"^version:\s*\d+\.\d+\.\d+\s*$", fm, re.M), "version 必须三段式"

    for key in ["examples_zh", "examples_en"]:
        mm = re.search(rf"^{key}:\s*\[(.*?)\]\s*$", fm, re.M)
        assert mm, f"{key} 应为单行流式数组"
        assert len([x for x in mm.group(1).split(",") if x.strip()]) <= 3, f"{key} 超过 3 条"

    for line in fm.splitlines():
        stripped = line.strip()
        if ":" not in line or stripped.startswith("#"):
            continue
        value = line.split(":", 1)[1].strip()
        # 只有「值未被双引号包裹」时，半角冒号+空格才会触发 YAML 冒号炸弹
        if not (value.startswith('"') and value.endswith('"')):
            assert not re.search(r":\s+\S", value), f"疑似冒号炸弹：{line[:60]}"

    with zipfile.ZipFile(ZIP) as z:
        names = z.namelist()
        assert "SKILL.md" in names, "zip 顶层缺少 SKILL.md"
        assert not any(n.startswith(NAME + "/") for n in names), "zip 多套了一层目录"
        assert all(not n.startswith(".git/") for n in names), "zip 里混入了 .git"
        assert all("yt-dlp" not in n for n in names), "zip 里混入了 yt-dlp 大文件"
        # 平台硬限制：仅支持「根目录/二级目录/文件」，即任何路径最多一层斜杠
        too_deep = [n for n in names if n.count("/") > 1]
        assert not too_deep, f"存在三级以上目录，会被平台拒绝：{too_deep[:5]}"

    size = ICON.stat().st_size
    assert size <= 500 * 1024, f"图标超过 500KB：{size}"
    from PIL import Image
    assert Image.open(ICON).size == (512, 512), "图标不是 512x512"

    print("✓ 本地预检全部通过")
    print(f"  zip      : {ZIP}  ({ZIP.stat().st_size/1024:.1f} KB, {len(names)} 个文件)")
    print(f"  icon     : {ICON}  ({size/1024:.1f} KB, 512x512)")
    print(f"  顶层文件 : {[n for n in names if '/' not in n]}")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    build_icon()
    copy_payload()
    pack_zip()
    validate()
