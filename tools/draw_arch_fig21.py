# -*- coding: utf-8 -*-
"""图2-1 总体架构图（精简版）：只保留分层、模块名与必要连线，说明文字放正文。
运行：python tools/draw_arch_fig21.py
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False

EDGE = "#2F5597"
BLUE = "#E8EFF9"
BLUE2 = "#DCE6F5"
GREEN = "#E7F0E3"
GREEN_EDGE = "#2E6B3E"
GREY = "#F4F4F4"
GREY_EDGE = "#808080"
TXT = "#1A1A1A"

W, H = 112, 70
fig, ax = plt.subplots(figsize=(11.2, 7.0))
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")


def box(x, y, w, h, fill, edge, lw=1.2, ls="-", r=0.8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=%s" % r,
                                facecolor=fill, edgecolor=edge, linewidth=lw,
                                linestyle=ls, zorder=2))


def text(x, y, s, size=10, color=TXT, weight="normal", ha="left", va="center"):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, zorder=3)


def arrow(x1, y1, x2, y2, label="", color=EDGE):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=13,
                                 color=color, linewidth=1.3, zorder=4, shrinkA=0, shrinkB=0))
    if label:
        text(x1 + 1.4, (y1 + y2) / 2, label, size=9, color=color)


X, BW = 6.0, 100.0
CX = X + BW / 2

# 用户
box(X, 61.0, BW, 6.4, "#FFFFFF", GREY_EDGE, lw=1.0, ls=(0, (4, 3)))
text(X + 3.0, 64.2, "老年用户　　社区助老员　　家属（只接收通知）", size=10)

arrow(CX, 60.9, CX, 58.4, "输入／输出")

# 交互层
box(X, 49.6, BW, 8.8, BLUE, EDGE)
text(X + 3.0, 56.2, "交互层　main.py", size=11.5, weight="bold", color=EDGE)
text(X + 3.0, 52.6, "banner　　converse　　demo　　chat", size=10)

arrow(CX, 49.5, CX, 46.6, "回调注入 say／ask／confirm")

# 智能体层
box(X, 34.4, BW, 12.2, BLUE2, EDGE)
text(X + 3.0, 44.4, "智能体层　agent.py", size=11.5, weight="bold", color=EDGE)
text(X + 3.0, 41.0, "understand　　check_boundary　　describe_slots", size=10)
text(X + 3.0, 37.6, "next_question　　fill　　show_plan　　adjust_plan　　run", size=10)

arrow(CX, 34.3, CX, 31.4, "调用工具")

# 工具层
box(X, 19.6, BW, 11.8, GREEN, GREEN_EDGE)
text(X + 3.0, 29.2, "工具层　tools.py", size=11.5, weight="bold", color=GREEN_EDGE)
text(X + BW - 3.0, 29.4, "唯一写数据出口，调用即记 TRACE_LOG", size=8.5, color="#4A4A4A", ha="right")
text(X + 3.0, 25.8, "appointment_search　　appointment_book　　schedule_query　　schedule_create", size=9.6)
text(X + 3.0, 22.4, "travel_plan　　notify_family　　profile_get　　docs_check", size=9.6)

arrow(CX, 19.5, CX, 16.6, "读写数据")

# 数据层
box(X, 6.0, BW, 10.6, GREY, GREY_EDGE)
text(X + 3.0, 14.2, "数据层　内存字典", size=11.5, weight="bold", color="#404040")
text(X + 3.0, 10.9, "HOSPITALS　DEPTS　MATERIAL_RULES　PROFILE　FAMILY　SCHEDULES", size=9.4)
text(X + 3.0, 8.2, "APPOINTMENTS　CREATED_SCHEDULES　NOTIFY_LOG　TRACE_LOG", size=9.4)

# 单向依赖
ax.annotate("", xy=(2.6, 6.4), xytext=(2.6, 64.0),
            arrowprops=dict(arrowstyle="-|>", color=EDGE, lw=1.1))
ax.text(1.4, 35.2, "单向依赖", rotation=90, fontsize=9, color=EDGE,
        ha="center", va="center")

out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "docs", "figs", "图2-1-总体架构图.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
plt.savefig(out, dpi=220, bbox_inches="tight", facecolor="white")
print("saved:", out)
