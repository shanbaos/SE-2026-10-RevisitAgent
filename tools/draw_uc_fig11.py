# -*- coding: utf-8 -*-
"""生成图1-1 用例图（第1.5节分析模型）。输出 docs/figs/图1-1-用例图.png"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, Rectangle, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

fig, ax = plt.subplots(figsize=(12.5, 7.2), dpi=220)
ax.set_xlim(0, 13.2)
ax.set_ylim(0, 7.6)
ax.axis("off")


def actor(x, y, label, s=1.0):
    ax.add_patch(plt.Circle((x, y + 0.70 * s), 0.14 * s, fill=False, lw=1.6))
    ax.plot([x, x], [y + 0.56 * s, y + 0.10 * s], lw=1.6, color="black")
    ax.plot([x - 0.24 * s, x + 0.24 * s], [y + 0.40 * s, y + 0.40 * s], lw=1.6, color="black")
    ax.plot([x, x - 0.21 * s], [y + 0.10 * s, y - 0.30 * s], lw=1.6, color="black")
    ax.plot([x, x + 0.21 * s], [y + 0.10 * s, y - 0.30 * s], lw=1.6, color="black")
    ax.text(x, y - 0.58 * s, label, ha="center", va="top", fontsize=12.5)


def uc(x, y, w, h, text, fs=12):
    ax.add_patch(Ellipse((x, y), w, h, facecolor="#f2f6fb", edgecolor="#2f5c8f", lw=1.4, zorder=3))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, linespacing=1.6, zorder=4)


def assoc(p1, p2):
    ax.plot([p1[0], p2[0]], [p1[1], p2[1]], lw=1.2, color="#333333", zorder=1)


def arrow(p1, p2, label=None, dx=0.0, dy=0.18, ha="center"):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=15,
                                 lw=1.35, linestyle=(0, (5.5, 3)), color="#8a3b3b", zorder=2))
    if label:
        mx, my = (p1[0] + p2[0]) / 2 + dx, (p1[1] + p2[1]) / 2 + dy
        ax.text(mx, my, label, ha=ha, va="center", fontsize=9.5, color="#8a3b3b", zorder=5,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.95))


# ---------- 系统边界 ----------
ax.add_patch(Rectangle((2.9, 0.45), 7.2, 6.25, fill=False, lw=1.8, ec="#1f4e79"))
ax.text(6.5, 6.78, "复诊事项协同办理智能体", ha="center", va="bottom", fontsize=13.5, color="#1f4e79")

# ---------- 用例 ----------
uc(4.95, 5.85, 2.75, 1.10, "UC-06\n服务边界与紧急中断", 11.5)
uc(8.55, 5.85, 2.85, 1.10, "UC-02\n信息补全", 12)
uc(4.95, 3.50, 2.75, 1.15, "UC-01\n发起复诊办理", 12)
uc(8.55, 4.10, 2.85, 1.10, "UC-03\n查看并修改任务计划", 11.5)
uc(8.55, 2.30, 2.85, 1.10, "UC-04\n无号源与日程冲突处理", 11.5)
uc(4.95, 1.45, 2.75, 1.05, "UC-05\n关键操作确认", 12)

# ---------- 参与者 ----------
actor(1.30, 5.30, "老年用户")
actor(1.30, 3.30, "社区助老员", 0.92)
actor(1.30, 1.25, "家属", 0.92)
actor(11.85, 4.20, "号源模拟工具", 0.92)
actor(11.85, 2.20, "日程模拟工具", 0.92)

# ---------- 关联 ----------
assoc((1.55, 5.45), (3.60, 5.90))     # 老年用户 - UC-06
assoc((1.55, 5.20), (3.58, 3.75))     # 老年用户 - UC-01
assoc((1.55, 3.35), (3.58, 3.35))     # 助老员 - UC-01（代发起）
assoc((1.55, 1.35), (3.58, 1.45))     # 家属 - UC-05（接收通知）
assoc((11.60, 4.15), (9.95, 2.45))    # 号源工具 - UC-04
assoc((11.60, 2.15), (9.98, 2.28))    # 日程工具 - UC-04

# ---------- 包含关系 ----------
arrow((5.65, 4.00), (7.45, 5.45), "«include»", dx=0.15, dy=0.05)
arrow((6.35, 3.90), (7.10, 4.05), "«include»", dx=0.0, dy=0.22)
arrow((4.95, 2.90), (4.95, 2.00), "«include»", dx=0.95, dy=0.0)
arrow((8.55, 3.52), (8.55, 2.88), "«include»", dx=0.95, dy=0.0)

# ---------- 图例 ----------
ax.plot([0.45, 1.10], [7.30, 7.30], lw=1.3, color="#333333")
ax.text(1.20, 7.30, "关联（参与者与用例）", va="center", fontsize=10)
ax.add_patch(FancyArrowPatch((0.45, 7.00), (1.10, 7.00), arrowstyle="-|>", mutation_scale=13,
                             lw=1.3, linestyle=(0, (5.5, 3)), color="#8a3b3b"))
ax.text(1.20, 7.00, "«include»（前置子流程）", va="center",
        fontsize=10, color="#8a3b3b")

out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "docs", "figs", "图1-1-用例图.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
fig.savefig(out, bbox_inches="tight", facecolor="white")
print("saved:", out)
