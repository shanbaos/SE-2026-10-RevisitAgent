# -*- coding: utf-8 -*-
"""图1-1 用例图 · 10 用例正式版（重排布局：横平竖直为主，外部系统贴边）
python tools\draw_uc_fig11_v11.py
输出：docs\figs\图1-1-用例图-10用例.png
"""
import os
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, Rectangle, FancyArrowPatch

plt.rcParams["font.family"] = "Microsoft YaHei"
plt.rcParams["axes.unicode_minus"] = False

C_FILL = "#f2f6fb"
C_EDGE = "#2f5c8f"
C_INC = "#8a3b3b"
C_EXT = "#1f6f5c"
C_ASSOC = "#3f3f3f"

UC_W, UC_H = 3.30, 1.24
HEAD = 0.30

W, H = 19.7, 13.5
fig, ax = plt.subplots(figsize=(19.3, 13.1), dpi=175)
ax.set_xlim(0, W)
ax.set_ylim(-0.35, H)
ax.axis("off")


def edge(cx, cy, tx, ty):
    dx, dy = tx - cx, ty - cy
    t = 1.0 / math.sqrt((dx / (UC_W / 2)) ** 2 + (dy / (UC_H / 2)) ** 2)
    return cx + dx * t, cy + dy * t


def unit(cx, cy, px, py):
    dx, dy = px - cx, py - cy
    n = math.hypot(dx, dy)
    return dx / n, dy / n


def uc(x, y, code, name):
    ax.add_patch(Ellipse((x, y), UC_W, UC_H, facecolor=C_FILL,
                         edgecolor=C_EDGE, lw=1.6, zorder=3))
    ax.text(x, y + 0.22, code, ha="center", va="center", fontsize=10.5, color="#6b6b6b", zorder=4)
    ax.text(x, y - 0.21, name, ha="center", va="center", fontsize=13, color="#1a1a1a", zorder=4)


def actor(x, y, label, note=None, s=1.0):
    ax.add_patch(plt.Circle((x, y + 0.70 * s), 0.14 * s, fill=False, lw=1.6, color="black"))
    ax.plot([x, x], [y + 0.56 * s, y + 0.10 * s], lw=1.6, color="black")
    ax.plot([x - 0.25 * s, x + 0.25 * s], [y + 0.40 * s, y + 0.40 * s], lw=1.6, color="black")
    ax.plot([x, x - 0.21 * s], [y + 0.10 * s, y - 0.32 * s], lw=1.6, color="black")
    ax.plot([x, x + 0.21 * s], [y + 0.10 * s, y - 0.32 * s], lw=1.6, color="black")
    ax.text(x, y - 0.52 * s, label, ha="center", va="top", fontsize=13, color="#1a1a1a")
    if note:
        ax.text(x, y - 0.90 * s, note, ha="center", va="top", fontsize=10, color="#6b6b6b")


def assoc(px, py, cx, cy, arrow=False):
    bx, by = edge(cx, cy, px, py)
    if not arrow:
        ux, uy = unit(cx, cy, bx, by)
        ax.plot([px, bx - ux * 0.10], [py, by - uy * 0.10], lw=1.85, color=C_ASSOC, zorder=1.4)
        return
    vx, vy = bx - px, by - py
    n = math.hypot(vx, vy)
    vx, vy = vx / n, vy / n
    tipx, tipy = bx + vx * 0.08, by + vy * 0.08
    sx, sy = tipx - vx * 0.26, tipy - vy * 0.26
    ax.plot([px, sx], [py, sy], lw=1.85, color=C_ASSOC, zorder=1.4)
    ax.add_patch(FancyArrowPatch((sx, sy), (tipx, tipy), arrowstyle="-|>", mutation_scale=18,
                                 lw=1.4, facecolor="white", edgecolor=C_ASSOC,
                                 shrinkA=0, shrinkB=0, zorder=3.6))


def rel(c1, c2, color, dash, label, side=1, offset=0.34, fs=10, tpos=0.5):
    bx1, by1 = edge(c1[0], c1[1], c2[0], c2[1])
    ux1, uy1 = unit(c1[0], c1[1], bx1, by1)
    bx2, by2 = edge(c2[0], c2[1], c1[0], c1[1])
    p1 = (bx1 - ux1 * 0.10, by1 - uy1 * 0.10)
    vx, vy = bx2 - p1[0], by2 - p1[1]
    n = math.hypot(vx, vy)
    vx, vy = vx / n, vy / n
    tipx, tipy = bx2 + vx * 0.06, by2 + vy * 0.06
    sx, sy = tipx - vx * HEAD, tipy - vy * HEAD
    ax.plot([p1[0], sx], [p1[1], sy], lw=1.5, color=color, linestyle=dash, zorder=1.4)
    ax.add_patch(FancyArrowPatch((sx, sy), (tipx, tipy), arrowstyle="-|>", mutation_scale=20,
                                 lw=1.5, facecolor="white", edgecolor=color,
                                 shrinkA=0, shrinkB=0, zorder=3.6))
    mx = bx1 + (bx2 - bx1) * tpos
    my = by1 + (by2 - by1) * tpos
    dx, dy = bx2 - bx1, by2 - by1
    nn = math.hypot(dx, dy)
    ax.text(mx - dy / nn * side * offset, my + dx / nn * side * offset, label,
            ha="center", va="center", fontsize=fs, color=color, zorder=5,
            bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.95))


# ---------- 标题与图例 ----------
ax.text(0.55, 12.95, "复诊事项协同办理智能体 · 用例图", ha="left", va="center",
        fontsize=23, color="#1f4e79")

LY = 12.22
ax.plot([0.62, 1.24], [LY, LY], lw=1.4, color=C_ASSOC)
ax.text(1.34, LY, "关联", va="center", fontsize=10.5, color="#333333")
ax.plot([2.40, 3.06], [LY, LY], lw=1.5, color=C_INC, linestyle=(0, (5.5, 3)))
ax.text(3.16, LY, "«include»", va="center", fontsize=10.5, color=C_INC)
ax.plot([5.05, 5.71], [LY, LY], lw=2.2, color=C_EXT, linestyle=(0, (1.8, 1.6)))
ax.text(5.81, LY, "«extend»", va="center", fontsize=10.5, color=C_EXT)
ax.annotate("", xy=(7.45, LY), xytext=(7.10, LY),
            arrowprops=dict(arrowstyle="-|>", lw=1.4, color=C_ASSOC,
                            shrinkA=0, shrinkB=0, mutation_scale=13))
ax.text(7.60, LY, "可导航关联（外部系统调用）", va="center", fontsize=10.5, color="#333333")

# ---------- 系统边界 ----------
BX, BY, BW, BH = 3.55, 0.70, 12.10, 11.10
ax.add_patch(Rectangle((BX, BY), BW, BH, fill=False, lw=1.8, ec=C_EDGE, zorder=0))
ax.text(BX + BW - 0.28, BY + BH - 0.38, "复诊事项协同办理智能体（系统边界）", ha="right",
        va="center", fontsize=12.5, color=C_EDGE)

# ---------- 用例坐标：左列入口与补全，中列计划与确认，右列执行 ----------
X1, X2, X3 = 5.40, 9.20, 13.20
C06 = (X1, 10.95)
C01 = (X1, 9.00)
C02 = (X1, 6.00)
C10 = (X1, 2.80)
C03 = (X2, 9.00)
C05 = (9.65, 4.40)
C04 = (X3, 9.00)
C07 = (X3, 6.60)
C08 = (X3, 4.00)
C09 = (X3, 1.60)

uc(*C06, "UC-06", "服务边界与紧急中断")
uc(*C01, "UC-01", "发起复诊办理")
uc(*C02, "UC-02", "信息补全")
uc(*C10, "UC-10", "生成复诊事项卡片")
uc(*C03, "UC-03", "查看并修改任务计划")
uc(*C05, "UC-05", "关键操作确认")
uc(*C04, "UC-04", "无号源与日程冲突处理")
uc(*C07, "UC-07", "提交复诊预约")
uc(*C08, "UC-08", "创建复诊与出发提醒")
uc(*C09, "UC-09", "通知家属")

# ---------- 参与者 ----------
A1 = (1.20, 9.00)
A2 = (1.20, 5.60)
A3 = (17.15, 7.80)
A4 = (17.15, 5.10)
A5 = (17.15, 2.60)
A6 = (17.15, 0.40)
actor(*A1, "老年用户")
actor(*A2, "社区助老员", s=0.95)
actor(*A3, "号源模拟工具", "（外部系统）", s=0.95)
actor(*A4, "日程模拟工具", "（外部系统）", s=0.95)
actor(*A5, "出行模拟工具", "（外部系统）", s=0.95)
actor(*A6, "家属", "（通知接收方）", s=0.95)

# ---------- 关联 ----------
assoc(A1[0] + 0.30, A1[1] + 0.50, *C06)
assoc(A1[0] + 0.30, A1[1] + 0.12, *C01)
assoc(A2[0] + 0.30, A2[1] - 0.16, *C10)
assoc(A2[0] + 0.30, A2[1] + 0.05, *C01)
assoc(A3[0] - 0.30, A3[1] + 0.10, *C04, arrow=True)
assoc(A3[0] - 0.30, A3[1] - 0.10, *C07, arrow=True)
assoc(A4[0] - 0.30, A4[1] + 0.05, *C08, arrow=True)
assoc(A5[0] - 0.30, A5[1], *C08, arrow=True)
assoc(A6[0] - 0.30, A6[1] + 0.10, *C09)

# ---------- include / extend ----------
rel(C01, C02, C_INC, (0, (5.5, 3)), "«include»", side=1)
rel(C01, C03, C_INC, (0, (5.5, 3)), "«include»", side=1)
rel(C03, C04, C_INC, (0, (5.5, 3)), "«include»", side=1, tpos=0.45)
rel(C07, C05, C_INC, (0, (5.5, 3)), "«include»", side=-1, tpos=0.34)
rel(C08, C05, C_INC, (0, (5.5, 3)), "«include»", side=1, tpos=0.60)
rel(C09, C05, C_INC, (0, (5.5, 3)), "«include»", side=1, tpos=0.50)
rel(C06, C01, C_EXT, (0, (1.4, 2.0)), "«extend»", side=1)

out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "docs", "figs", "图1-1-用例图-10用例.png")
fig.savefig(out, bbox_inches="tight", facecolor="white")
print("saved:", out)
