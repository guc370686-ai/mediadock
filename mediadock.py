#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MediDock —— 一个入口，链接或一句话都能落地成文件。

用法：
    python mediadock.py <链接或歌名>              # 自动判断，直接下载
    python mediadock.py download <链接或歌名>     # 同上（显式写法）
    python mediadock.py search "孙燕姿 遇见"       # 只搜不下
    python mediadock.py playlist "<歌单链接>"      # 歌单批量
    python mediadock.py setup                       # 首次使用装依赖
    python mediadock.py doctor                      # 环境自检
    python mediadock.py config [--set k=v ...]      # 看/改配置
    python mediadock.py serve                       # 打开听歌界面
    python mediadock.py clean                       # 清理重复的 (1) 副本

只用 Python 标准库，不需要先 pip install 任何东西。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import bootstrap, music, paths, video  # noqa: E402

# 音乐站域名（这些域名下的单曲/歌单走音乐内核，而不是 yt-dlp）
MUSIC_HOSTS = (
    "music.163.com", "y.qq.com", "qq.com", "kuwo.cn", "kugou.com",
    "migu.cn", "xiami.com", "5sing.kugou.com",
)
# 歌单链接里出现这些字样就当歌单处理
PLAYLIST_HINTS = ("playlist", "toplist", "discover/toplist", "/dj/", "album")


# ---------------------------------------------------------------- 路由

def classify(text: str) -> str:
    """输入 → direct / video / music_url / playlist / music_query。"""
    raw = (text or "").strip()
    if not video.is_url(raw):
        return "music_query"

    host = video.host_of(raw)
    is_music_host = any(host == h or host.endswith("." + h) for h in MUSIC_HOSTS)

    if is_music_host:
        lowered = raw.lower()
        if any(hint in lowered for hint in PLAYLIST_HINTS):
            return "playlist"
        return "music_url"

    if video.is_direct_file(raw) and not video.is_media_page(raw):
        return "direct"
    return "video"


# ---------------------------------------------------------------- 输出

def emit(payload: dict) -> None:
    print("\n===RESULT===")
    print(json.dumps(payload, ensure_ascii=False, default=str))


def show_files(files: list, title: str = "文件") -> None:
    if not files:
        return
    print(f"\n✓ {title}：")
    for item in files:
        p = Path(item if not isinstance(item, dict) else item.get("path", ""))
        if not p.exists():
            continue
        size = p.stat().st_size
        unit = f"{size / 1048576:.1f}MB" if size >= 1048576 else f"{size / 1024:.1f}KB"
        extra = ""
        if isinstance(item, dict):
            if item.get("codec"):
                extra += f" · {item['codec']}"
            if item.get("bits"):
                extra += f" {item['bits']}bit"
            if item.get("sample_rate"):
                extra += f"/{int(item['sample_rate']) // 1000}kHz"
            if item.get("bitrate_kbps"):
                extra += f" · {item['bitrate_kbps']}kbps"
            if item.get("duration"):
                d = int(item["duration"])
                extra += f" · {d // 60}:{d % 60:02d}"
        print(f"  {p}{extra} · {unit}")


# ---------------------------------------------------------------- 各命令

def cmd_setup(args) -> int:
    return bootstrap.setup(paths.load_config(), with_music=not args.no_music)


def cmd_doctor(args) -> int:
    cfg = paths.load_config()
    report = paths.report(cfg)
    print("=== MediDock 环境自检 ===")
    for key in ("platform", "python", "repo", "config"):
        print(f"  {key:<16}: {report.get(key, '')}")
    print(f"  {'ytdlp':<16}: {report.get('ytdlp') or '✗ 未安装'}")
    if report.get("ytdlp_version"):
        print(f"  {'ytdlp_version':<16}: {report['ytdlp_version']}")
    print(f"  {'ffmpeg':<16}: {report.get('ffmpeg') or '✗ 未找到（合并/转码受限）'}")
    print(f"  {'musicdock':<16}: {report.get('musicdock_dir')}")
    print(f"  {'musicdock_ready':<16}: {report.get('musicdock_ready')}")
    print(f"  {'out_video':<16}: {report.get('out_video')}")
    print(f"  {'out_music':<16}: {report.get('out_music')}")
    emit({"ok": True, "doctor": report})
    return 0


def cmd_config(args) -> int:
    cfg = paths.load_config()
    if args.set:
        updates = {}
        for item in args.set:
            if "=" not in item:
                print(f"✗ 格式要写成 key=value：{item}")
                return 2
            k, v = item.split("=", 1)
            updates[k.strip()] = v.strip()
        unknown = set(updates) - set(cfg)
        if unknown:
            print(f"✗ 未知配置项：{', '.join(sorted(unknown))}")
            print(f"  可用配置：{', '.join(sorted(cfg))}")
            return 2
        cfg = paths.save_config(updates)
        print(f"✓ 已写入 {paths.CONFIG_PATH}")
    print(json.dumps(cfg, ensure_ascii=False, indent=2))
    emit({"ok": True, "config": cfg, "path": str(paths.CONFIG_PATH)})
    return 0


def cmd_search(args) -> int:
    cfg = paths.load_config()
    rc = music.search(cfg, args.keyword, limit=args.limit, sources=args.sources)
    emit({"ok": rc == 0, "keyword": args.keyword})
    return rc


def cmd_playlist(args) -> int:
    cfg = paths.load_config()
    out = Path(args.out).expanduser() if args.out else paths.default_out(cfg, "music")
    try:
        result = music.playlist(
            cfg, args.url, max_items=args.max, quality=args.quality, out_dir=out
        )
        show_files(result.get("files", []), "歌单落盘")
        emit({"ok": True, **result})
        return 0
    except Exception as exc:
        print(f"✗ 歌单下载失败：{exc}")
        emit({"ok": False, "error": str(exc)})
        return 1


def cmd_serve(args) -> int:
    cfg = paths.load_config()
    return music.serve(cfg, port=args.port)


def cmd_clean(args) -> int:
    from core import cleanup

    return cleanup.main(args.paths)


def cmd_download(args) -> int:
    """核心：一个输入，自动路由。"""
    cfg = paths.load_config()
    target = (args.input or "").strip()
    if not target:
        print("✗ 请给一个链接或歌名。")
        print("  例：python mediadock.py https://www.bilibili.com/video/BVxxx")
        print("      python mediadock.py '孙燕姿 遇见'")
        return 2

    kind = args.type if args.type != "auto" else classify(target)
    quality = args.quality
    out = Path(args.out).expanduser() if args.out else None
    proxy = args.proxy or cfg.get("proxy") or ""
    cookies = args.cookies or cfg.get("cookies_from_browser") or ""

    print(f"▸ 识别为：{kind}")
    result: dict = {"ok": False, "kind": kind, "input": target}

    try:
        if kind == "music_query":
            out = out or paths.default_out(cfg, "music")
            r = music.download(
                cfg, target, index=args.index, quality=quality or "lossless",
                out_dir=out, force=args.force, limit=args.limit, sources=args.sources,
                no_skip=bool(args.out),
            )
            if r.get("skipped"):
                print(f"⏭  已在曲库：{target}")
            show_files(r.get("files", []), "音乐")
            result.update(ok=True, skipped=bool(r.get("skipped")), files=r.get("files", []), out=str(out))

        elif kind == "music_url":
            # 网易云单曲链接 → 查歌名歌手 → 转成关键词走音乐内核
            meta = music.netease_meta(target)
            if meta:
                name, artist = meta
                keyword = f"{artist} {name}".strip()
                print(f"▸ 解析到歌曲：{keyword}")
                out = out or paths.default_out(cfg, "music")
                r = music.download(
                    cfg, keyword, index=0, quality=quality or "lossless",
                    out_dir=out, force=args.force, sources=args.sources,
                    no_skip=bool(args.out),
                )
                show_files(r.get("files", []), "音乐")
                result.update(ok=True, keyword=keyword, files=r.get("files", []), out=str(out))
            else:
                # 其它音乐站单曲：yt-dlp 有解析器就直接用
                print("▸ 没查出歌名，交给 yt-dlp 直接解析链接")
                out = out or paths.default_out(cfg, "music")
                opts = video.Options(
                    quality="192", audio=True, proxy=proxy,
                    cookies_browser=cookies, info=args.info,
                )
                r = video.download(cfg, target, out, opts)
                show_files(r.get("files", []), "音频")
                result.update(ok=True, engine=r.get("engine"), files=r.get("files", []), out=str(out))

        elif kind == "playlist":
            out = out or paths.default_out(cfg, "music")
            r = music.playlist(
                cfg, target, max_items=args.max, quality=quality or "lossless", out_dir=out
            )
            show_files(r.get("files", []), "歌单")
            result.update(ok=True, files=r.get("files", []), out=str(out))

        else:  # direct / video
            out = out or paths.default_out(cfg, "video")
            opts = video.Options(
                quality=quality or "1080",
                audio=args.audio,
                subs=args.subs,
                playlist=args.playlist,
                cookies_browser=cookies,
                cookies_file=args.cookies_file,
                proxy=proxy,
                info=args.info,
            )
            r = video.download(cfg, target, out, opts)
            if args.info:
                print(json.dumps(r.get("meta", {}), ensure_ascii=False, indent=2))
                result.update(ok=True, meta=r.get("meta"))
            else:
                show_files(r.get("files", []), "视频" if kind == "video" else "文件")
                result.update(ok=True, engine=r.get("engine"), files=r.get("files", []), out=str(out))

    except Exception as exc:
        print(f"✗ 下载失败：{exc}")
        if kind == "music_query":
            print("  提示：换更精确的「歌手 歌名」，或用 search 先确认有没有原版。")
        elif kind in ("video", "music_url"):
            print("  提示：需要登录的站点加 --cookies chrome/edge；境外站加 --proxy。")
        result["error"] = str(exc)

    emit(result)
    return 0 if result.get("ok") else 1


# ---------------------------------------------------------------- 入口

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="mediadock",
        description="MediDock：丢链接下视频/音乐，丢歌名下音乐。",
    )
    sub = ap.add_subparsers(dest="cmd")

    d = sub.add_parser("download", help="下载（可省略这个命令，直接给链接/歌名）")
    d.add_argument("input")
    d.add_argument("--type", choices=["auto", "video", "direct", "music_url", "playlist", "music_query"],
                   default="auto", help="手动指定类型，默认自动识别")
    d.add_argument("-o", "--out", help="输出目录")
    d.add_argument("--quality", help="视频 1080/720/max；音乐 lossless/best/standard")
    d.add_argument("--audio", action="store_true", help="视频只提音频 mp3")
    d.add_argument("--subs", action="store_true", help="下载字幕")
    d.add_argument("--playlist", action="store_true", help="允许视频合集")
    d.add_argument("--cookies", help="从浏览器读登录态：chrome/edge/firefox")
    d.add_argument("--cookies-file", help="Netscape 格式 cookies.txt")
    d.add_argument("--proxy", help="代理，如 http://127.0.0.1:7890")
    d.add_argument("--info", action="store_true", help="只探测不下")
    d.add_argument("--index", type=int, default=0, help="音乐搜索结果序号（0 起）")
    d.add_argument("--limit", type=int, default=8, help="音乐搜索条数")
    d.add_argument("--sources", help="音乐音源，逗号分隔")
    d.add_argument("--max", type=int, default=0, help="歌单最多下几首")
    d.add_argument("--force", action="store_true", help="音乐已下过也重下（旧文件进回收站）")
    d.set_defaults(func=cmd_download)

    s = sub.add_parser("search", help="搜音乐，只列结果不下")
    s.add_argument("keyword")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--sources", help="音源，逗号分隔")
    s.set_defaults(func=cmd_search)

    pl = sub.add_parser("playlist", help="歌单批量下载")
    pl.add_argument("url")
    pl.add_argument("--max", type=int, default=0)
    pl.add_argument("--quality", default="lossless")
    pl.add_argument("-o", "--out")
    pl.set_defaults(func=cmd_playlist)

    st = sub.add_parser("setup", help="首次使用：装齐依赖")
    st.add_argument("--no-music", action="store_true", help="只装视频依赖")
    st.set_defaults(func=cmd_setup)

    doc = sub.add_parser("doctor", help="环境自检")
    doc.set_defaults(func=cmd_doctor)

    cf = sub.add_parser("config", help="查看/修改配置")
    cf.add_argument("--set", nargs="+", metavar="KEY=VALUE")
    cf.set_defaults(func=cmd_config)

    sv = sub.add_parser("serve", help="打开音乐 Web 界面")
    sv.add_argument("--port", type=int, default=8765)
    sv.set_defaults(func=cmd_serve)

    cl = sub.add_parser("clean", help="清理重复的 (1) 副本（送回收站）")
    cl.add_argument("paths", nargs="*", help="要清的歌曲名关键字，留空=全部")
    cl.set_defaults(func=cmd_clean)
    return ap


_COMMANDS = {
    "download", "search", "playlist", "setup", "doctor",
    "config", "serve", "clean", "-h", "--help",
}


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    # 「丢链接/歌名直接下载」：第一个参数不是子命令时，自动补 download
    if args_list and args_list[0] not in _COMMANDS and not args_list[0].startswith("-"):
        args_list.insert(0, "download")
    ap = build_parser()
    args = ap.parse_args(args_list)
    if not getattr(args, "func", None):
        ap.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
