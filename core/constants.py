# -*- coding: utf-8 -*-
"""游戏内存布局常量：地址、偏移、默认值与名称表。

全部数值均于本机改版实测（2026-12-25）；修改游戏版本后需重新定位。
业务逻辑见 core 下的各功能模块，本文件不含任何代码逻辑。
"""
from __future__ import annotations

EXE_NAME = "PlantsVsZombies.exe"

# ---- 指针链 ----
# (App 静态 RVA, App→Board 偏移, Board→阳光 偏移)
# 前三条为静态点的相邻副本，主链失效时依次回退。
APP_CHAINS: list[tuple[int, int, int]] = [
    (0x2A9EC0, 0x768, 0x5560),
    (0x2A9F38, 0x768, 0x5560),
    (0x2A9F78, 0x768, 0x5560),
    (0x2AA00C, 0x768, 0x5560),
]

SUN_MIN, SUN_MAX = 0, 99999          # 阳光写入保护范围
PTR_MIN = 0x10000                    # 低于此值的“指针”视为无效

# ---- 游戏变速（2026-12-27 实测）----
# 0x4526D2  B8 14 00 00 00   ; 快速模式每次循环执行 N 次更新（默认 20）
# 0x4526AE  83 F9 04         ; 慢速模式 1/M（默认 1/4）
# 0x6A9EAA = 慢速标志；0x6A9EAB = 快速标志；0x6A9EC4 = 慢速计数
# 两种标志同时为 0 即正常 1×；慢速标志优先。
SPEED_SLOW_FLAG_RVA = 0x2A9EAA
SPEED_FAST_FLAG_RVA = 0x2A9EAB
SPEED_SLOW_COUNTER_RVA = 0x2A9EC4
SPEED_FAST_IMM_RVA = 0x526D3       # mov eax,20 的立即数
SPEED_SLOW_MOD_RVA = 0x526B0       # cmp ecx,4 的立即数
SPEED_FAST_DEFAULT = 20
SPEED_SLOW_MOD_DEFAULT = 4
SPEED_MAX = 20                      # 快速倍率上限

# ---- 失焦暂停（2026-12-28 实测）----
# 窗口失去焦点时，游戏调用 0x004502C0（RVA 0x502C0）处的函数：
# 冻结关卡并弹出“游戏暂停 / 点击返回游戏”面板。
# 入口字节 55 8B EC 83 E4 F8（push ebp; mov ebp, esp; and esp, -8），
# 首字节改成 C3（ret）即整段失效，写回 55 恢复原功能。
# ESC/菜单暂停走的是另一段代码，不受影响（实测）。
FOCUS_PAUSE_RVA = 0x502C0
FOCUS_PAUSE_SIGNATURE = b"\x55\x8B\xEC\x83\xE4\xF8"
FOCUS_PAUSE_ORIG_BYTE = 0x55
FOCUS_PAUSE_PATCH_BYTE = 0xC3

# ---- 玩家资料 / 金币 ----
# App + 0x82C → PlayerInfo；PlayerInfo + 0x28 = 金币内部值
# 游戏内显示的金币数 = 内部值 × 10（写入 1234 显示 $12,340，实测）
PLAYERINFO_OFF = 0x82C
COIN_OFF = 0x28
COIN_UNIT = 10
COIN_MAX_DISPLAY = 2_000_000_000    # 写入保护（内部值不超过 int32）

# ---- 卡片栏 / 种子银行（SeedBank）----
# Board+0x144 → SeedBank；SeedBank+0x28 → 卡片数组（数量在 +0x08），每张 0x50 字节
# 卡片+0x24 = 冷却进度（正计时 0→总量，涨满归 0 即就绪）
# 卡片+0x28 = 冷却总时长（厘秒）；+0x2C = 槽位号；+0x34 = 植物 ID
# 普通关植物 ID 恰好等于槽位号，自定义卡序下不再成立，统一读 +0x34
SEEDBANK_OFF = 0x144
CARDS_OFF = 0x28
CARD_STRIDE = 0x50
CARD_PROGRESS = 0x24
CARD_TOTAL = 0x28
CARD_STATE = 0x4C
MAX_CARDS = 12

# ---- 坚果保龄球 / 传送带 ----
# 保龄球复用 SeedBank 卡片数组，每个槽位一个包裹：
#   +0x30 = 包裹计数器，约 26/秒递减，归 0 时包裹离场/移位，
#           新包裹从右侧补入（初值约 150~260）
#   +0x34 = 包裹植物类型（3=坚果 49=爆炸坚果 50=巨型坚果，0xFFFFFFFF=空槽）
#   +0x4C = 状态，传送带恒为 0（普通关为 1=就绪/3=冷却），以此识别模式
BELT_COUNTER = 0x30
BELT_TYPE = 0x34
BELT_EMPTY = 0xFFFFFFFF
NUT_PLANT_ID = 3            # 普通坚果
BOMB_PLANT_ID = 49          # 爆炸坚果
GIANT_NUT_ID = 50           # 巨型坚果
BELT_NUT_TYPES = frozenset({NUT_PLANT_ID, BOMB_PLANT_ID, GIANT_NUT_ID})

# ---- 植物运行时对象 ----
# Board+0xAC → 植物数组（数量 Board+0xB0），每株 0x14C 字节
# +0x24 类型，+0x40 血量，+0x44 最大血量，+0x54 状态倒计时，+0x5C 运行时射速
PLANT_ARRAY_OFF = 0xAC
PLANT_COUNT_OFF = 0xB0
PLANT_STRIDE = 0x14C
PLANT_TYPE_OFF = 0x24
PLANT_HP_OFF = 0x40
PLANT_MAXHP_OFF = 0x44
PLANT_COUNTDOWN_OFF = 0x54
# +0x58 = 行动/产出倒计时（0→rate 循环），+0x5C = 行动/产出间隔（运行时）
# 两者同时用于射手开火与向日葵等的产出；改定义表后新种下的植物偶尔会带
# 异常大的倒计时初值，需要按间隔钳回，否则几乎永远不产出
PLANT_LAUNCH_OFF = 0x58
PLANT_RATE_OFF = 0x5C
PLANT_OBJECTS_MAX = 1024            # 植物数组读取上限（游戏数组容量）
PLANT_HP_MAX = 999999

POTATO_ID = 4                       # 土豆地雷
# 土豆 +0x54 为发育倒计时 1500→0（100/秒），发育完成后恒 0
POTATO_ARM_DEFAULT = 1500           # 默认发育 15 秒（厘秒）

# 大嘴花：吞噬僵尸后的咀嚼时长存放在同一个状态倒计时 +0x54，
# 吞噬结束时写入 4000（40 秒），100/秒递减；啃咬动画另有约 70 的短倒计时。
# 写入更小值立即缩短咀嚼；在 “刚开始咀嚼”（≈4000）窗口内写入更大值可延长。
CHOMPER_ID = 6
CHOMPER_CHEW_DEFAULT = 4000         # 默认咀嚼 40 秒（厘秒）
CHOMPER_CHEW_FRESH = 3900           # 视为“新一次咀嚼”的倒计时下界（4000-100）
CHEW_MIN_WRITE = 100                # 缩短时不触碰啃咬动画（约 70）的阈值

SHOOT_MIN_CS = 60                   # 射击动画约 0.6 秒，更短会导致不出弹（实测）

# ---- 僵尸运行时对象 ----
# Board+0x90 → 僵尸数组（数量 Board+0x94），每只 0x15C 字节
# +0xC8 血量 / +0xCC 最大血量；+0xAC 寒冰减速倒计时：
# 被寒冰命中复位到 1000，100/秒递减，再命中刷新
ZOMBIE_ARRAY_OFF = 0x90
ZOMBIE_COUNT_OFF = 0x94
ZOMBIE_STRIDE = 0x15C
ZOMBIE_HP_OFF = 0xC8
ZOMBIE_MAXHP_OFF = 0xCC
# 护甲层：头盔（路障 370 / 铁桶 1100 等）当前值在 +0xD0、最大值 +0xD4；
# 护盾（铁栅栏/梯子等）当前值在 +0xD8、最大值 +0xDC
ZOMBIE_HELM_OFF = 0xD0
ZOMBIE_HELM_MAX_OFF = 0xD4
ZOMBIE_SHIELD_OFF = 0xD8
ZOMBIE_SHIELD_MAX_OFF = 0xDC
ZOMBIE_SLOW_OFF = 0xAC
ZOMBIE_OBJECTS_MAX = 1024
SLOW_DEFAULT_CS = 1000
SNOW_PEA_ID = 5

# ---- 植物属性定义表 ----
# exe+0x29F2C0 → 定义数组（静态，启动即加载），每项 0x24 字节
#   +0x00 阳光花费，+0x04 冷却(厘秒)，+0x08 射手标志，+0x0C 行动间隔(厘秒)
#   +0x10 名称指针，+0x14 内部编号，+0x1C/+0x20 动画/贴图索引（不可改）
# 位于镜像的写时复制页，写入即生效，重启游戏自动还原
PLANT_DEFS_RVA = 0x29F2C0
PLANT_DEF_STRIDE = 0x24
DEF_COST_OFF = 0x00
DEF_REFRESH_OFF = 0x04
DEF_SHOOTER_OFF = 0x08
DEF_INTERVAL_OFF = 0x0C
PLANT_COUNT = 53                    # 0~48 常规 + 49~52 隐藏（★标注）
REFRESH_MAX = 60000                 # 冷却/间隔写入保护：最长 600 秒（厘秒）
COST_MAX = 99999                    # 阳光花费写入保护

# 原版已知默认血量（其余植物 300）；场上有该植物时以实测最大血量为准
DEFAULT_HP = {3: 4000, 23: 8000, 30: 4000, 36: 400, 46: 450}

PLANT_NAMES = {
    0: "豌豆射手", 1: "向日葵", 2: "樱桃炸弹", 3: "坚果墙", 4: "土豆地雷",
    5: "寒冰射手", 6: "大嘴花", 7: "双发射手", 8: "小喷菇", 9: "阳光菇",
    10: "大喷菇", 11: "墓碑吞噬者", 12: "魅惑菇", 13: "胆小菇", 14: "寒冰菇",
    15: "毁灭菇", 16: "睡莲", 17: "窝瓜", 18: "三线射手", 19: "缠绕水草",
    20: "火爆辣椒", 21: "地刺", 22: "火炬树桩", 23: "高坚果", 24: "海蘑菇",
    25: "路灯花", 26: "仙人掌", 27: "三叶草", 28: "裂荚射手", 29: "杨桃",
    30: "南瓜头", 31: "磁力菇", 32: "卷心菜投手", 33: "花盆", 34: "玉米投手",
    35: "咖啡豆", 36: "大蒜", 37: "叶子保护伞", 38: "金盏花", 39: "西瓜投手",
    40: "机枪射手", 41: "双子向日葵", 42: "忧郁蘑菇", 43: "香蒲",
    44: "冰西瓜投手", 45: "吸金磁", 46: "地刺王", 47: "玉米加农炮", 48: "模仿者",
    49: "爆炸坚果★", 50: "巨型坚果★", 51: "花苗★", 52: "反向裂荚★",
}


def plant_name(plant_id: int) -> str:
    """按植物编号取中文名，未知编号返回占位名。"""
    return PLANT_NAMES.get(plant_id, f"植物{plant_id}")