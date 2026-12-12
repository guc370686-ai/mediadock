# -*- coding: utf-8 -*-
"""把文件送进 Windows 回收站（不是物理删除），供 --force 重下时清理旧版本用。

非 Windows 平台退化为「不删除、返回失败」，调用方据此决定是否继续。
"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("wFunc", ctypes.c_uint),
        ("pFrom", ctypes.c_wchar_p),
        ("pTo", ctypes.c_wchar_p),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", ctypes.c_int),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", ctypes.c_wchar_p),
    ]


def recycle_paths(paths: list[Path | str]) -> tuple[int, bool]:
    """把给定文件送进回收站。

    返回 (成功送走的数量, 是否全部成功)。参数可以是单个文件或列表混用；
    不存在的路径直接忽略，不算失败。
    """
    flat: list[Path] = []
    for item in paths:
        if isinstance(item, (list, tuple, set)):
            flat.extend(Path(p) for p in item)
        else:
            flat.append(Path(item))
    flat = [p for p in flat if p.exists()]
    if not flat:
        return 0, True
    if sys.platform != "win32":
        return 0, False

    FO_DELETE = 3
    FOF_SILENT = 0x0004
    FOF_NOCONFIRMATION = 0x0010
    FOF_ALLOWUNDO = 0x0040
    FOF_NOERRORUI = 0x0400

    buf = "\0".join(str(p) for p in flat) + "\0\0"
    op = _SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = buf
    op.pTo = None
    op.fFlags = FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI

    res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if res != 0 or op.fAnyOperationsAborted:
        return 0, False
    moved = sum(1 for p in flat if not p.exists())
    return moved, moved == len(flat)


def sibling_files(media_path: Path) -> list[Path]:
    """同名的伴奏文件：歌词 .lrc、封面 .jpg/.png（和音频同 stem）。"""
    out: list[Path] = []
    for ext in (".lrc", ".jpg", ".jpeg", ".png", ".webp"):
        candidate = media_path.with_suffix(ext)
        if candidate.exists():
            out.append(candidate)
    return out
