# -*- coding: utf-8 -*-
"""从 PE 可执行文件读取镜像数据（按 RVA）。

用途：读取未被运行时改写的原始数据（如植物定义默认值）。游戏把静态表放在
可写镜像页里，修改器写入后进程内存即改变；磁盘文件始终保持出厂值。
"""
from __future__ import annotations

import struct


def read_image_data(path: str, rva: int, size: int) -> bytes | None:
    """按镜像 RVA 从 PE 文件读取 size 字节；失败（文件/节/RVA 越界）返回 None。"""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if len(data) < 0x40:
        return None
    try:
        e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
        if data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
            return None
        nsec = struct.unpack_from("<H", data, e_lfanew + 6)[0]
        opt_size = struct.unpack_from("<H", data, e_lfanew + 20)[0]
        sec = e_lfanew + 24 + opt_size
        for i in range(nsec):
            off = sec + i * 40
            vsize, vaddr, rawsize, rawptr = struct.unpack_from(
                "<IIII", data, off + 8)
            span = max(vsize, rawsize)
            if not (vaddr <= rva and rva + size <= vaddr + span):
                continue
            foff = rawptr + (rva - vaddr)
            if foff + size > len(data):
                return None
            return data[foff:foff + size]
    except struct.error:
        return None
    return None