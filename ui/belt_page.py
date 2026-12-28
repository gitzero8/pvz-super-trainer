# -*- coding: utf-8 -*-
"""功能页：传送带 —— 坚果保龄球 / 植物玩法。

- 坚果保龄球：查看包裹；一键把场上普通坚果全部改成爆炸坚果
- 植物玩法：自动识别出现的植物；勾选“只刷新它”后，传送带包裹持续变成该植物
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.constants import BELT_NUT_TYPES, BOMB_PLANT_ID, plant_name
from ui.page import Page
from ui.theme import COLOR_EMPTY, COLOR_WARN, UI_FONT
from ui.widgets import sync_tree


class BeltPage(Page):
    title = "传送带"

    def __init__(self, master, app):
        super().__init__(master, app)
        self._game_mode: str | None = None     # 游戏里的传送带玩法
        self._view_mode = "nut"                # 当前页签：nut / plant
        self._force_type: int | None = None    # 只刷新该植物
        self._rw_seen = 0                      # 已提示过的改写计数
        self._force_signature = None           # 已渲染的植物列表

        self.state_var = tk.StringVar(value="未检测到传送带")
        ttk.Label(self, textvariable=self.state_var,
                  font=(UI_FONT, 11, "bold")).pack(anchor="w")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, pady=(8, 0))
        self.nut_tab = ttk.Frame(self.notebook, padding=8)
        self.plant_tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(self.nut_tab, text="坚果保龄球")
        self.notebook.add(self.plant_tab, text="植物玩法")
        self._build_nut_tab()
        self._build_plant_tab()
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        # 初始在坚果页签，先关闭植物识别；切到植物页签时再开
        self.pvz.belt.set_detect_plants(False)

    # ================= 页签模式切换 =================
    def _selected_tab_mode(self) -> str:
        return "plant" if self.notebook.select() == str(self.plant_tab) else "nut"

    def _on_tab_changed(self, event=None):
        self._set_view(self._selected_tab_mode())

    def _set_view(self, view: str):
        if view == self._view_mode:
            self.pvz.belt.set_detect_plants(view == "plant")
            return
        self._view_mode = view
        self.pvz.belt.set_detect_plants(view == "plant")
        if view == "nut":
            self._reset_plant_ui()
        else:
            # 打开识别后立刻补一次，避免这一帧列表为空
            self.pvz.belt.list()

    # ================= 坚果保龄球 =================
    def _build_nut_tab(self):
        tab = self.nut_tab
        bar = ttk.Frame(tab)
        bar.pack(fill="x")
        ttk.Button(bar, text="场上全部变炸弹", width=16,
                   command=self._all_bombs).pack(side="left")

        wrap = ttk.Frame(tab)
        wrap.pack(fill="both", expand=True, pady=8)
        cols = ("slot", "name", "counter")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings",
                                 height=10, selectmode="none")
        for cid, text, width, anchor in (
                ("slot", "槽位", 50, "center"),
                ("name", "包裹", 140, "w"),
                ("counter", "计数器（归 0 离场/移位）", 200, "w")):
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=width, anchor=anchor)
        tsb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        tsb.pack(side="left", fill="y")
        self.tree.tag_configure("bomb", foreground=COLOR_WARN,
                                font=(UI_FONT, 9, "bold"))
        self.tree.tag_configure("empty", foreground=COLOR_EMPTY)

    def _all_bombs(self):
        n = self.pvz.belt.all_bombs()
        self.log(f"已把 {n} 个普通坚果改为爆炸坚果" if n
                 else "场上没有普通坚果（或不在传送带关卡）")

    # ================= 植物玩法 =================
    def _build_plant_tab(self):
        tab = self.plant_tab
        body = ttk.Frame(tab)
        body.pack(fill="both", expand=True)

        force = ttk.LabelFrame(body, text="只刷新指定植物")
        force.pack(side="left", fill="both", expand=True)
        fbar = ttk.Frame(force)
        fbar.pack(fill="x", padx=8, pady=(6, 2))
        self.force_state_var = tk.StringVar(
            value="当前：不限制（按关卡正常刷新）")
        ttk.Label(fbar, textvariable=self.force_state_var).pack(side="left")
        ttk.Button(fbar, text="取消限制", width=10,
                   command=self._clear_force).pack(side="right")

        list_wrap = ttk.Frame(force)
        list_wrap.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        bg = ttk.Style(self).lookup("TFrame", "background") or "#f0f0f0"
        self.force_canvas = tk.Canvas(list_wrap, highlightthickness=0,
                                      background=bg, height=170, width=340)
        vsb = ttk.Scrollbar(list_wrap, orient="vertical",
                            command=self.force_canvas.yview)
        self.force_canvas.configure(yscrollcommand=vsb.set)
        self.force_inner = ttk.Frame(self.force_canvas)
        self._force_window = self.force_canvas.create_window(
            (0, 0), window=self.force_inner, anchor="nw")
        self.force_inner.bind(
            "<Configure>",
            lambda e: self.force_canvas.configure(
                scrollregion=self.force_canvas.bbox("all")))
        self.force_canvas.bind(
            "<Configure>",
            lambda e: self.force_canvas.itemconfigure(
                self._force_window, width=e.width))
        self.force_canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="left", fill="y")
        self._force_vars: dict[int, tk.BooleanVar] = {}

        pkg = ttk.LabelFrame(body, text="当前包裹")
        pkg.pack(side="right", fill="y", padx=(8, 0))
        pwrap = ttk.Frame(pkg)
        pwrap.pack(fill="both", expand=True, padx=8, pady=4)
        pcols = ("slot", "name", "counter")
        self.pkg_tree = ttk.Treeview(pwrap, columns=pcols, show="headings",
                                     height=10, selectmode="none")
        for cid, text, width, anchor in (
                ("slot", "槽位", 45, "center"),
                ("name", "包裹", 120, "w"),
                ("counter", "计数器", 70, "center")):
            self.pkg_tree.heading(cid, text=text)
            self.pkg_tree.column(cid, width=width, anchor=anchor)
        self.pkg_tree.pack(side="left", fill="both", expand=True)
        self.pkg_tree.tag_configure("empty", foreground=COLOR_EMPTY)

    def _force_clicked(self, t: int):
        var = self._force_vars.get(t)
        if var is None:
            return
        if var.get():
            self._force_type = t
            self.pvz.belt.set_plant_force(t)
            self._rw_seen = 0
            for u, v in self._force_vars.items():
                if u != t:
                    v.set(False)
            self.log(f"只刷新：{plant_name(t)}（之后的新包裹都会变成它）")
        else:
            if self._force_type == t:
                self._force_type = None
                self.pvz.belt.set_plant_force(None)
                self._rw_seen = 0
                self.log("已取消“只刷新”，恢复关卡正常刷新")
        self._update_force_state()

    def _clear_force(self):
        self._force_type = None
        self.pvz.belt.set_plant_force(None)
        self._rw_seen = 0
        for v in self._force_vars.values():
            v.set(False)
        self._update_force_state()
        self.log("已取消“只刷新”限制")

    def _update_force_state(self):
        if self._force_type is None:
            self.force_state_var.set("当前：不限制（按关卡正常刷新）")
        else:
            self.force_state_var.set(
                f"当前：只刷新 {plant_name(self._force_type)}"
                f"（{self._force_type}）")

    def _sync_force_rows(self, types: set[int]):
        sig = (frozenset(types), self._force_type)
        if sig == self._force_signature:
            return
        self._force_signature = sig
        for w in self.force_inner.winfo_children():
            w.destroy()
        self._force_vars.clear()
        for t in sorted(types):
            var = tk.BooleanVar(value=(t == self._force_type))
            self._force_vars[t] = var
            ttk.Checkbutton(
                self.force_inner,
                text=f"{plant_name(t)}（{t}）   只刷新它",
                variable=var,
                command=lambda t=t: self._force_clicked(t),
            ).pack(anchor="w", pady=1)
        self.force_inner.update_idletasks()
        self.force_canvas.configure(
            scrollregion=self.force_canvas.bbox("all"))
        self._update_force_state()

    def _reset_plant_ui(self):
        self._force_type = None
        self._rw_seen = 0
        self.pvz.belt.stop_plant_features()
        for w in self.force_inner.winfo_children():
            w.destroy()
        self._force_vars.clear()
        self._force_signature = None
        self._update_force_state()
        sync_tree(self.pkg_tree, [])

    # ================= 刷新 =================
    def _detect_mode(self, slots) -> str | None:
        if not slots:
            return None
        types = [s["type"] for s in slots if not s["empty"]]
        if not types:
            return None
        return "nut" if all(t in BELT_NUT_TYPES for t in types) else "plant"

    def refresh(self):
        slots = self.pvz.belt.list()
        game_mode = self._detect_mode(slots)

        # 游戏里的玩法切换时，自动切到对应页签（页签切换会停掉另一玩法）
        if game_mode != self._game_mode:
            self._game_mode = game_mode
            if game_mode == "plant":
                self.notebook.select(self.plant_tab)
                self._set_view("plant")
            elif game_mode == "nut":
                self.notebook.select(self.nut_tab)
                self._set_view("nut")

        view_label = "植物玩法" if self._view_mode == "plant" else "坚果保龄球"

        if not slots:
            self.state_var.set(
                f"{view_label}：未检测到传送带（检测到后自动恢复识别）")
            sync_tree(self.tree, [])
            sync_tree(self.pkg_tree, [])
            if self._view_mode == "plant":
                # 保留只刷新设置，但不显示旧的植物识别列表
                for w in self.force_inner.winfo_children():
                    w.destroy()
                self._force_vars.clear()
                self._force_signature = None
                self._update_force_state()
            return

        if self._view_mode == "nut":
            self._refresh_nut(slots)
        else:
            self._refresh_plant(slots)

    def _refresh_nut(self, slots):
        n = sum(1 for s in slots if not s["empty"])
        head = "坚果保龄球"
        if self._game_mode != "nut":
            head += "（当前传送带不是坚果玩法）"
        self.state_var.set(f"{head}：{n} 个包裹")
        rows = []
        for s in slots:
            tag = ("empty" if s["empty"]
                   else "bomb" if s["type"] == BOMB_PLANT_ID else "")
            rows.append((str(s["slot"]),
                         (s["slot"], s["name"],
                          "—" if s["empty"] else s["counter"]),
                         tag))
        sync_tree(self.tree, rows)

    def _refresh_plant(self, slots):
        n = sum(1 for s in slots if not s["empty"])
        observed = self.pvz.belt.plant_types
        types = set(observed)
        if self._force_type is not None:
            types.add(self._force_type)
        self._sync_force_rows(types)
        rw = self.pvz.belt.rewrite_count
        if rw != self._rw_seen:
            self._rw_seen = rw
            last = self.pvz.belt.last_rewrite
            if last:
                self.log(f"已改写包裹：{plant_name(last[0])} → "
                         f"{plant_name(last[1])}")
        marks = []
        force = self.pvz.belt.plant_force
        if force is not None:
            mark = f"只刷新 {plant_name(force)}"
            if rw:
                mark += f"×{rw}"
            marks.append(mark)
        head = "植物玩法"
        if self._game_mode != "plant":
            head += "（当前传送带不是植物玩法）"
        self.state_var.set(
            f"{head}：识别到 {len(observed)} 种植物，{n} 个包裹"
            + ("｜" + "｜".join(marks) if marks else ""))
        rows = []
        for s in slots:
            rows.append((str(s["slot"]),
                         (s["slot"], s["name"],
                          "—" if s["empty"] else s["counter"]),
                         "empty" if s["empty"] else ""))
        sync_tree(self.pkg_tree, rows)