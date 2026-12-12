# -*- coding: utf-8 -*-
"""清理重复副本（文件名带 " (1)" 的那批）：送回收站 + 清曲库记录。

默认只列清单（dry run）；要真删必须显式带 --apply。
目录不写死，跟着 paths 的配置走（换电脑也能用）。
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from . import paths

EXTS = {".flac", ".lrc", ".jpg", ".jpeg", ".png", ".webp", ".m4a", ".mp3", ".ogg", ".opus"}
DUP_MARK = " (1)"


def recycle(file_paths: list[Path]) -> tuple[int, bool]:
    """送进回收站（不是物理删除）。非 Windows 用 trash CLI 或返回失败。"""
    file_paths = [p for p in file_paths if p.exists()]
    if not file_paths:
        return 0, True
    if sys.platform != "win32":
        import shutil
        trash = shutil.which("trash-put") or shutil.which("gio")
        if not trash:
            return 0, False
        for p in file_paths:
            if trash.endswith("gio"):
                import subprocess
                subprocess.run([trash, "trash", str(p)], check=False)
            else:
                import subprocess
                subprocess.run([trash, str(p)], check=False)
        moved = sum(1 for p in file_paths if not p.exists())
        return moved, moved == len(file_paths)

    import ctypes
    import ctypes.wintypes as wt

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wt.HWND), ("wFunc", wt.UINT), ("pFrom", wt.LPCWSTR),
            ("pTo", wt.LPCWSTR), ("fFlags", wt.USHORT),
            ("fAnyOperationsAborted", wt.BOOL), ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wt.LPCWSTR),
        ]

    FO_DELETE = 3
    FOF_SILENT = 0x0004
    FOF_NOCONFIRMATION = 0x0010
    FOF_ALLOWUNDO = 0x0040
    FOF_NOERRORUI = 0x0400
    buf = "\0".join(str(p) for p in file_paths) + "\0\0"
    op = SHFILEOPSTRUCTW()
    op.hwnd, op.wFunc, op.pFrom, op.pTo = None, FO_DELETE, buf, None
    op.fFlags = FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI
    res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if res != 0 or op.fAnyOperationsAborted:
        return 0, False
    moved = sum(1 for p in file_paths if not p.exists())
    return moved, moved == len(file_paths)


def _db_path() -> Path:
    """MusicDock 自己的曲库位置（跟 music.py 保持一致）。"""
    return Path(music_home_env() or (Path.home() / ".musicdock")) / "library.db"


def music_home_env() -> str:
    import os
    return os.environ.get("MUSICDOCK_HOME") or os.environ.get("MEDIADOCK_HOME") or ""


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    apply = "--apply" in argv
    filters = [a for a in argv if not a.startswith("--")]

    cfg = paths.load_config()
    base = paths.default_out(cfg, "music")
    if not base.exists():
        print(f"目录不存在：{base}")
        return 1

    all_files = [p for p in base.iterdir() if p.is_file() and p.suffix.lower() in EXTS]
    dups = sorted(p for p in all_files if DUP_MARK in p.name)
    if filters:
        dups = [p for p in dups if any(f in p.name for f in filters)]
    keep = sorted(p for p in all_files if DUP_MARK not in p.name)

    print(f"目录：{base}")
    print(f"待清理副本：{len(dups)} 个")
    for p in dups:
        print(f"   - {p.name}")
    flacs = [p for p in keep if p.suffix.lower() == ".flac"]
    print(f"\n保留：{len(keep)} 个文件（{len(flacs)} 首 FLAC）")

    if not dups:
        print("\n没有要清理的副本。")
        return 0
    if not apply:
        print("\n[DRY RUN] 未做任何删改。确认后加 --apply 执行（送回收站，可还原）。")
        return 0

    moved, ok = recycle(dups)
    print(f"\n回收站：{moved} 个文件，{'成功' if ok else '部分失败'}")

    db = _db_path()
    removed = 0
    if db.exists():
        with sqlite3.connect(db) as conn:
            cur = conn.execute(
                "DELETE FROM downloads WHERE path LIKE ?", (f"%{DUP_MARK}%",)
            )
            removed = cur.rowcount
            conn.commit()
            total = conn.execute("SELECT COUNT(*) FROM downloads").fetchone()[0]
        print(f"曲库重复记录：删除 {removed} 条，剩余 {total} 条")

    left = [p for p in dups if p.exists()]
    print(f"\n最终：{len(flacs)} 首 FLAC，残留副本 {len(left)} 个")
    return 0 if not left else 2


if __name__ == "__main__":
    sys.exit(main())
