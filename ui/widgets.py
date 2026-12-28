# -*- coding: utf-8 -*-
"""通用界面小工具。"""
from __future__ import annotations

from tkinter import ttk


def sync_tree(tree: ttk.Treeview, rows) -> None:
    """用 rows 增量同步 Treeview 内容，并删除多余行。

    rows: 可迭代的 (iid, values, tags)，tags 为空元组/空字符串表示无标签。
    """
    alive = set()
    for iid, values, tags in rows:
        alive.add(iid)
        tag_tuple = (tags,) if tags else ()
        if tree.exists(iid):
            tree.item(iid, values=values, tags=tag_tuple)
        else:
            tree.insert("", "end", iid=iid, values=values, tags=tag_tuple)
    for iid in tree.get_children():
        if iid not in alive:
            tree.delete(iid)


def num_key_validator(max_len: int):
    """返回只允许非负整数的输入校验函数（配合 Entry validate）。"""

    def validate(text: str) -> bool:
        return text == "" or (text.isdigit() and len(text) <= max_len)

    return validate