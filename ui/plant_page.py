# -*- coding: utf-8 -*-
"""功能页：植物编辑。

列表展示全部 53 种植物；双击行编辑该植物的花费/冷却/行动间隔/血量，
土豆地雷另有发育时间，寒冰射手另有减速持续时间。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.constants import CHOMPER_ID, POTATO_ID, SHOOT_MIN_CS, SNOW_PEA_ID
from ui.page import Page
from ui.theme import COLOR_HINT, COLOR_OK, COLOR_WARN, UI_FONT
from ui.widgets import sync_tree


class PlantEditDialog(tk.Toplevel):
    """双击植物行弹出：编辑单种植物的属性。"""

    PRODUCERS = {1, 9, 38, 41}  # 向日葵 / 阳光菇 / 金盏花 / 双子向日葵

    def __init__(self, page: "PlantEditPage", d: dict):
        top = page.winfo_toplevel()
        super().__init__(top)
        self.page, self.pvz, self.d = page, page.pvz, d
        self.title(f"编辑 {d['name']}")
        self.transient(top)
        self.wait_visibility()
        self.grab_set()
        self.resizable(False, False)

        pid = d["id"]
        self.is_shooter = d.get("shooter") == 1
        self.has_interval = d["interval_default"] > 0
        self.is_potato = pid == POTATO_ID
        self.is_snow = pid == SNOW_PEA_ID
        self.is_chomper = pid == CHOMPER_ID

        # ---- 变量 ----
        self.cost_var = tk.StringVar(value=str(d["cost"]))
        self.cd_var = tk.StringVar(value=f'{d["refresh"]/100:g}')
        self.iv_var = tk.StringVar(value=f'{d["interval"]/100:g}')
        self.sync_var = tk.BooleanVar(value=True)

        targets = self.pvz.plants.hp_targets
        if pid in targets:
            hp_val = targets[pid]
        else:
            found = [p["maxhp"] for p in self.pvz.plants.list()
                     if p["type"] == pid and p["maxhp"]]
            hp_val = found[0] if found else self.pvz.plants.hp_default(pid)
        self.hp_var = tk.StringVar(value=str(hp_val))
        self.hp_initial = hp_val       # 打开弹窗时显示的血量
        self.inv_initial = pid in self.pvz.plants.invincible_types
        self.inv_var = tk.BooleanVar(value=self.inv_initial)

        self.arm_var = tk.StringVar(value="15")
        if self.is_potato and self.pvz.plants.arm is not None:
            self.arm_var.set(f"{self.pvz.plants.arm/100:g}")

        self.slow_var = tk.StringVar(value="10")
        if self.is_snow and self.pvz.zombies.slow is not None:
            self.slow_var.set(f"{self.pvz.zombies.slow/100:g}")

        self.chew_var = tk.StringVar(value="40")
        if self.is_chomper and self.pvz.plants.chew is not None:
            self.chew_var.set(f"{self.pvz.plants.chew/100:g}")

        # ---- 行定义：(标题, 变量, 提示, 附加勾选框) ----
        rows: list[tuple[str, tk.StringVar, str,
                         tuple[tk.BooleanVar, str] | None]] = [
            ("阳光花费", self.cost_var, f'默认 {d["cost_default"]}', None),
            ("冷却时间（秒）", self.cd_var,
             f'默认 {d["refresh_default"]/100:g}', None),
        ]
        if self.has_interval:
            label, hint = self._interval_text(d)
            # 射手与产出植物都支持立即同步场上现有植株
            rows.append((label, self.iv_var, hint,
                         (self.sync_var, "同步场上现有该植物")))
        rows.append(("血量", self.hp_var,
                     f'默认 {self.pvz.plants.hp_default(pid)}，同种通用',
                     (self.inv_var, "无敌")))
        if self.is_potato:
            rows.append(("发育时间（秒）", self.arm_var, "默认 15，运行时锁定", None))
        if self.is_snow:
            rows.append(("减速持续（秒）", self.slow_var, "默认 10，寒冰命中时改写",
                         None))
        if self.is_chomper:
            rows.append(("咀嚼时间（秒）", self.chew_var,
                         "默认 40，运行时锁定；短于默认立即生效", None))

        # ---- 布局 ----
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"{d['name']}（编号 {pid}）",
                  font=(UI_FONT, 11, "bold")).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))
        vcmd = (self.register(self._validate), "%P")
        for r, (label, var, hint, checkbox) in enumerate(rows, start=1):
            ttk.Label(body, text=label).grid(row=r, column=0, sticky="w", pady=4)
            if label == "血量" and checkbox:
                # 无敌勾选框紧跟在血量输入框后面
                cell = ttk.Frame(body)
                cell.grid(row=r, column=1, padx=8, pady=4, sticky="w")
                ttk.Entry(cell, textvariable=var, width=10, validate="key",
                          validatecommand=vcmd).pack(side="left")
                ttk.Checkbutton(cell, variable=checkbox[0],
                                text=checkbox[1]).pack(side="left", padx=(8, 0))
            else:
                ttk.Entry(body, textvariable=var, width=10, validate="key",
                          validatecommand=vcmd).grid(
                    row=r, column=1, padx=8, pady=4)
            ttk.Label(body, text=hint, foreground=COLOR_HINT).grid(
                row=r, column=2, sticky="w")
            if checkbox and label != "血量":
                ttk.Checkbutton(body, variable=checkbox[0], text=checkbox[1]).grid(
                    row=r, column=3, sticky="w", padx=(8, 0))

        btns = ttk.Frame(body)
        btns.grid(row=len(rows) + 1, column=0, columnspan=4,
                  pady=(12, 0), sticky="e")
        ttk.Button(btns, text="应用", width=8,
                   command=self._apply).pack(side="left", padx=4)
        ttk.Button(btns, text="恢复该植物默认", width=14,
                   command=self._reset).pack(side="left", padx=4)
        ttk.Button(btns, text="取消", width=8,
                   command=self.destroy).pack(side="left", padx=4)

    # ---- 描述文本 ----
    @staticmethod
    def _validate(text: str) -> bool:
        if text == "":
            return True
        try:
            return 0 <= float(text) <= 999999
        except ValueError:
            return False

    def _interval_text(self, d: dict) -> tuple[str, str]:
        default = f'{d["interval_default"]/100:g}'
        if d["id"] in self.PRODUCERS:
            return "产出间隔（秒）", f"默认 {default}"
        if self.is_shooter:
            return ("攻击间隔（秒）",
                    f"默认 {default}，最快 {SHOOT_MIN_CS/100:g}（射击动画限制）")
        return "行动间隔（秒）", f"默认 {default}"

    # ---- 输入解析 ----
    def _parse(self, var: tk.StringVar, default: str,
               scale: int = 1) -> int | None:
        """把输入框文本解析为整数；scale=100 表示秒 → 厘秒。失败返回 None。"""
        try:
            return int(round(float(var.get() or default) * scale))
        except ValueError:
            self.page.log("数值格式不正确")
            return None

    def _effective_interval(self, plant_id: int, fallback: int) -> int:
        """写入后实际生效的间隔（射手可能被游戏钳制）。"""
        for x in self.pvz.defs.list():
            if x["id"] == plant_id:
                return x["interval"]
        return fallback

    # ---- 动作 ----
    def _apply(self):
        d = self.d
        cost = self._parse(self.cost_var, "0")
        cd = self._parse(self.cd_var, "0", 100)
        iv = self._parse(self.iv_var, "0", 100) if self.has_interval else None
        hp = self._parse(self.hp_var, "300")
        arm = self._parse(self.arm_var, "15", 100) if self.is_potato else None
        slow = self._parse(self.slow_var, "10", 100) if self.is_snow else None
        chew = self._parse(self.chew_var, "40", 100) if self.is_chomper else None
        values = [cost, cd, hp]
        if self.has_interval:
            values.append(iv)
        if self.is_potato:
            values.append(arm)
        if self.is_snow:
            values.append(slow)
        if self.is_chomper:
            values.append(chew)
        if any(v is None for v in values):
            return

        ok = self.pvz.defs.set_cost(d["id"], cost)
        ok &= self.pvz.defs.set_refresh(d["id"], cd)
        extra_sync = ""
        if self.has_interval:
            ok &= self.pvz.defs.set_interval(d["id"], iv)
            eff = self._effective_interval(d["id"], iv)
            if ok:
                n = self.pvz.plants.set_rate(
                    d["id"], eff, apply_current=self.sync_var.get())
                if self.sync_var.get():
                    extra_sync = f"，同步场上 {n} 株"
                else:
                    extra_sync = "（仅对之后种下的生效）"
            if eff != iv:
                extra_sync += f"（间隔被钳到 {eff/100:g}s）"
        if not ok:
            self.page.log("写入失败：未附加游戏进程")
            return

        extra = ""
        if hp != self.hp_initial:
            self.pvz.plants.set_hp(d["id"], hp)
            extra = f"，血量 {hp}"
        inv = self.inv_var.get()
        if inv != self.inv_initial:
            self.pvz.plants.set_invincible(d["id"], inv)
            extra += "，无敌" if inv else "，无敌关闭"
        if self.is_potato:
            self.pvz.plants.set_arm(arm)
            extra += f"，发育 {arm/100:g}s"
        if self.is_snow:
            self.pvz.zombies.set_slow(slow)
            extra += f"，减速持续 {slow/100:g}s"
        if self.is_chomper:
            self.pvz.plants.set_chew(chew)
            extra += f"，咀嚼 {chew/100:g}s"

        self.page.log(
            f'{d["name"]}：花费 {cost}，冷却 {cd/100:g}s'
            + (f'，间隔 {iv/100:g}s' if self.has_interval else "")
            + extra_sync + extra)
        self.page.refresh()
        self.destroy()

    def _reset(self):
        d = self.d
        ok = self.pvz.defs.set_cost(d["id"], d["cost_default"])
        ok &= self.pvz.defs.set_refresh(d["id"], d["refresh_default"])
        ok &= self.pvz.defs.set_interval(d["id"], d["interval_default"])
        if not ok:
            self.page.log("写入失败：未附加游戏进程")
            return
        self.pvz.plants.clear_rate(d["id"])
        self.pvz.defs.apply_rate_live(d["id"], d["interval_default"])
        n = self.pvz.plants.clear_hp(d["id"])
        if self.is_potato:
            self.pvz.plants.set_arm(None)
        if self.is_snow:
            self.pvz.zombies.clear_slow()
        if self.is_chomper:
            self.pvz.plants.set_chew(None)
        self.page.log(
            f'{d["name"]} 已恢复默认属性，血量恢复默认（{n} 株）')
        self.page.refresh()
        self.destroy()


class PlantEditPage(Page):
    title = "植物编辑"

    def __init__(self, master, app):
        super().__init__(master, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        self.nc_btn = ttk.Button(bar, text="开启无冷却", width=12,
                                 command=self._toggle_no_cooldown)
        self.nc_btn.pack(side="left", padx=4)
        ttk.Button(bar, text="恢复全部默认", width=12,
                   command=self._reset).pack(side="left", padx=4)
        ttk.Label(bar, text="现场卡片：").pack(side="left", padx=(16, 0))
        self.cooling_var = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.cooling_var,
                  foreground=COLOR_WARN).pack(side="left", padx=10)

        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True, pady=10)
        cols = ("id", "plant", "cost", "cd", "interval", "live")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings",
                                 height=12, selectmode="browse")
        for cid, text, width, anchor in (
                ("id", "编号", 45, "center"),
                ("plant", "植物", 150, "w"),
                ("cost", "阳光花费", 70, "center"),
                ("cd", "冷却", 80, "center"),
                ("interval", "行动间隔", 80, "center"),
                ("live", "现场冷却", 200, "w")):
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=width, anchor=anchor)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.tag_configure("cooling", foreground=COLOR_WARN,
                                font=(UI_FONT, 9, "bold"))
        self.tree.tag_configure("ready", foreground=COLOR_OK)
        self.tree.bind("<Double-1>", self._on_double)

    # ---- 动作 ----
    def _on_double(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        defs = {d["id"]: d for d in self.pvz.defs.list()}
        d = defs.get(int(iid))
        if d:
            PlantEditDialog(self, d)

    def _toggle_no_cooldown(self):
        cards = self.pvz.cards
        if cards.no_cooldown:
            cards.stop_no_cooldown()
            self.log("已关闭无冷却")
        elif self.pvz.attached:
            cards.start_no_cooldown()
            self.log("已开启无冷却：所有植物卡片保持就绪（种植仍消耗阳光）")
        else:
            self.log("开启失败：未附加游戏进程")
        self._sync_nc_button()

    def _sync_nc_button(self):
        self.nc_btn.configure(
            text="关闭无冷却" if self.pvz.cards.no_cooldown else "开启无冷却")

    def _reset(self):
        overrides = self.pvz.plants.rate_targets
        defaults = {d["id"]: d["interval_default"]
                    for d in self.pvz.defs.list()}
        n = self.pvz.defs.reset_defaults()
        for pid in overrides:
            if pid in defaults:
                self.pvz.defs.apply_rate_live(pid, defaults[pid])
        self.pvz.plants.clear_all_rates()
        if n:
            self.log(f"已恢复 {n} 种植物的默认属性（花费/冷却/间隔）")
        else:
            self.log("恢复失败：未附加游戏进程或未读到默认值")

    # ---- 刷新 ----
    def refresh(self):
        self._sync_nc_button()
        defs = self.pvz.defs.list()
        if not defs:
            sync_tree(self.tree, [])
            self.cooling_var.set("")
            return
        cards = self.pvz.cards.list()
        cooling = {c["id"]: c for c in cards if not c["ready"]}
        in_bank = {c["id"] for c in cards}
        targets = self.pvz.plants.hp_targets
        invincible = self.pvz.plants.invincible_types
        self.cooling_var.set(
            f"冷却中 {len(cooling)} 张" if cooling else "全部就绪")
        rows = []
        for d in defs:
            pid = d["id"]
            c = cooling.get(pid)
            if c is not None and c["total"] > 0:
                pct = max(0, min(100, int(c["progress"] * 100 / c["total"])))
                bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
                remain = max(0.0, (c["total"] - c["progress"]) / 100)
                live, tag = f"{bar} {pct}% 剩{remain:.1f}s", "cooling"
            elif pid in in_bank:
                live, tag = "就绪", "ready"
            else:
                live, tag = "—", ""
            marks = []
            if pid in targets:
                marks.append("改血")
            if pid in invincible:
                marks.append("无敌")
            name = d["name"] + (f"（{'·'.join(marks)}）" if marks else "")
            rows.append((str(pid),
                         (pid, name, d["cost"],
                          f'{d["refresh"]/100:g}s',
                          f'{d["interval"]/100:g}s' if d["interval"] else "—",
                          live),
                         tag))
        sync_tree(self.tree, rows)