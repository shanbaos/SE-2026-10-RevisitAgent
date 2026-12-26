# -*- coding: utf-8 -*-
"""图2-1 总体架构图：单进程分层单体、四层单向依赖、命令行交互、模拟工具替代外部系统。
与图1-1、图2-2/2-3/2-4 同一套配色。运行：python tools/draw_arch_fig21.py
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False

BLUE_EDGE = "#1F4E79"
BLUE_FILL = "#DCE9F8"
BLUE_FILL2 = "#EAF2FB"
GREEN_EDGE = "#2E6B3E"
GREEN_FILL = "#E2EFDA"
GREY_EDGE = "#7F7F7F"
GREY_FILL = "#F2F2F2"
ORANGE_EDGE = "#B45F06"
TXT = "#1A1A1A"

W, H = 132, 88
fig, ax = plt.subplots(figsize=(13.2, 8.8))
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")


def box(x, y, w, h, fill, edge, lw=1.4, ls="-", radius=0.9):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.0,rounding_size=%s" % radius,
                       facecolor=fill, edgecolor=edge, linewidth=lw, linestyle=ls, zorder=2)
    ax.add_patch(p)


def text(x, y, s, size=9.2, color=TXT, weight="normal", ha="left", va="center", style="normal"):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va,
            zorder=3, style=style)


def arrow(x1, y1, x2, y2, color=BLUE_EDGE, lw=1.6):
    a = FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=14,
                        color=color, linewidth=lw, zorder=4, shrinkA=0, shrinkB=0)
    ax.add_patch(a)


LX, LW = 4.0, 92.0
RX, RW = 100.5, 28.0
CX = LX + LW / 2

# 标题
text(W / 2, 86.3, "图2-1 总体架构图", size=16, weight="bold", ha="center")
text(W / 2, 83.4, "单进程分层单体：四层单向依赖，外部系统一律用模拟工具替代（对应 2.1.1、2.1.2）",
     size=10, ha="center", color="#404040")

# ===== 用户侧 =====
box(LX, 72.2, LW, 10.0, "#FFFFFF", GREY_EDGE, lw=1.1, ls=(0, (4, 3)))
text(LX + 2.2, 81.0, "用户侧（命令行终端）", size=10.5, weight="bold", color=GREY_EDGE)
text(LX + 2.2, 79.0, "老年用户：文字输入／快捷选项（同一屏≤2个）／模拟语音入口（点按钮出预设话术，可编辑）",
     size=9.0)
text(LX + 2.2, 74.4, "社区助老员：代本人办理（须先获本人同意）　｜　家属：只接收通知，不操作系统",
     size=9.0)

arrow(CX, 72.5, CX, 70.4)
text(CX + 1.2, 71.7, "用户原话↑　输出与确认文案↓", size=8.8)

# ===== 交互层 =====
box(LX, 61.6, LW, 8.6, BLUE_FILL, BLUE_EDGE)
text(LX + 2.2, 68.4, "交互层　main.py", size=11.5, weight="bold", color=BLUE_EDGE)
text(LX + 2.2, 65.9, "四个入口：banner（说明）／converse（对话）／demo（演示）／chat（单轮）", size=9.2)
text(LX + 2.2, 63.4, "只做输入输出与场景编排；注入 say／ask／confirm 三个回调（换实现即换界面）", size=9.2)

arrow(CX, 61.5, CX, 57.5)
text(CX + 1.2, 59.5, "回调注入：say／ask／confirm", size=8.8, color=BLUE_EDGE)

# ===== 智能体层 =====
box(LX, 40.4, LW, 16.8, BLUE_FILL2, BLUE_EDGE, lw=1.8)
text(LX + 2.2, 54.9, "智能体层　agent.py", size=11.5, weight="bold", color=BLUE_EDGE)
text(LX + 44.0, 54.9, "规则解析：自研有限状态机 + 规则匹配，不调用大模型",
     size=8.8, color="#404040", style="italic")
rows = [
    ("understand()", "意图识别与日期抽取（下周三→具体日期）"),
    ("next_question()／fill()", "槽位逐项补全，一次只问一个问题"),
    ("show_plan()／adjust_plan()", "九步计划展示与调整，参数一变即作废重算"),
    ("check_boundary()", "医学越界拒答与急性症状中断，优先于待确认项"),
    ("run()", "九步编排：理解→补全→查询→计划→确认→执行"),
    ("_judge_confirm()", "确认判定（先否后肯，不命中视为未确认）"),
]
y = 52.3
for fn, desc in rows:
    text(LX + 2.6, y, fn, size=8.9, weight="bold")
    text(LX + 33.0, y, "— " + desc, size=8.9)
    y -= 2.25

arrow(CX, 40.3, CX, 37.1)
text(CX + 1.2, 38.7, "只允许本层调工具，返回带 ok 的字典", size=8.8, color=GREEN_EDGE)

# ===== 工具层 =====
box(LX, 19.4, LW, 17.4, GREEN_FILL, GREEN_EDGE, lw=1.8)
text(LX + 2.2, 34.8, "工具层　tools.py", size=11.5, weight="bold", color=GREEN_EDGE)
text(LX + 30.0, 34.8, "八个模拟工具：本系统唯一的副作用出口，调用即写 TRACE_LOG",
     size=8.8, color="#404040", style="italic")
tools = [
    ("appointment_search()", "查号源（只读）"), ("appointment_book()", "提交预约（幂等）"),
    ("schedule_query()", "查日程冲突"), ("schedule_create()", "建提醒／出发提醒"),
    ("travel_plan()", "算出发时间"), ("notify_family()", "通知家属"),
    ("profile_get()", "读用户档案"), ("docs_check()", "生成材料清单"),
]
for i, (fn, desc) in enumerate(tools):
    col, row = i % 2, i // 2
    x = LX + 3.0 + col * 45.0
    yy = 31.9 - row * 2.5
    text(x, yy, fn, size=8.6, weight="bold")
    text(x + 19.6, yy, desc, size=8.6)
text(LX + 2.2, 22.0, "医院号源、地图路径、短信通知在演示环境中全部由上述工具模拟，不接任何真实系统",
     size=8.8, color=ORANGE_EDGE)

arrow(CX, 19.3, CX, 16.5)
text(CX + 1.2, 17.9, "读写数据与日志，禁止反向跨层调用", size=8.8, color=GREY_EDGE)

# ===== 数据层 =====
box(LX, 4.6, LW, 11.6, GREY_FILL, GREY_EDGE, lw=1.4)
text(LX + 2.2, 14.4, "数据层　内存字典（进程结束即释放，无数据库）", size=11.5, weight="bold", color="#404040")
text(LX + 2.2, 12.0, "固定数据（只读）：HOSPITALS·DEPTS·MATERIAL_RULES·PROFILE·FAMILY·SCHEDULES", size=8.9)
text(LX + 2.2, 9.8, "运行期写入：APPOINTMENTS·CREATED_SCHEDULES·NOTIFY_LOG", size=8.9)
text(LX + 2.2, 7.4, "调用轨迹：TRACE_LOG（记录 tool／params／result／at，可重放排查）", size=8.9)

# ===== 左侧依赖方向 =====
ax.annotate("", xy=(1.6, 5.6), xytext=(1.6, 72.0),
            arrowprops=dict(arrowstyle="-|>", color=BLUE_EDGE, lw=1.4))
ax.text(0.9, 38.0, "单向依赖", rotation=90, fontsize=9.0, color=BLUE_EDGE,
        ha="center", va="center", fontweight="bold")

# ===== 右栏：规划未落地 =====
box(RX, 4.6, RW, 78.4, "#FFFFFF", ORANGE_EDGE, lw=1.2, ls=(0, (4, 3)))
text(RX + RW / 2, 80.6, "规划中，本期不实现", size=10.5, weight="bold",
     ha="center", color=ORANGE_EDGE)
planned = [
    ("HTTP 接口 api.py", "POST /api/chat\n字段见《接口约定》"),
    ("Vue3 + Vite 前端", "C 单独开发，未联调"),
    ("大模型接入", "hook 预留\nunderstand() 现为纯规则"),
    ("持久化存储", "现为内存字典\n交付版不接数据库"),
    ("Docker Compose", "现为本机 python 运行"),
]
yy = 74.0
for name, note in planned:
    text(RX + 2.0, yy, name, size=9.2, weight="bold", color=ORANGE_EDGE)
    text(RX + 2.0, yy - 2.6, note, size=8.5, color="#404040")
    yy -= 13.0

# ===== 底部技术栈条 =====
text(1.0, 2.2,
     "技术栈：Python 3.9+ 标准库｜单进程分层单体｜无线程池、无数据库、无消息队列、无容器；"
     "部署=本机 python main.py（选型理由见 2.1.1）", size=8.9, color="#404040")

out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "docs", "figs", "图2-1-总体架构图.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
plt.savefig(out, dpi=220, bbox_inches="tight", facecolor="white")
print("saved:", out)
