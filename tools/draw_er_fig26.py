# -*- coding: utf-8 -*-
"""生成图2-6 E-R 图（对应 2.3.1 数据实体清单 E1～E11）。

布局约定：自上而下四层，同一列内的关系用竖线，跨列用最短斜线；
连线端点按实体框边界裁剪，基数标注沿垂线偏移，避免压住框线。
实线＝代码中真实存在的外键；虚线＝逻辑关联但未落外键。
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

FIG_W, FIG_H = 16.0, 9.6
BW, BH = 2.1, 1.02          # 实体框宽高

fig, ax = plt.subplots(figsize=(FIG_W, FIG_H), dpi=200)
ax.set_xlim(0, FIG_W)
ax.set_ylim(0, FIG_H)
ax.axis("off")

POS = {}


def entity(x, y, code, name, fields, fill="#eef4fc", edge="#2f5c8f"):
    POS[code] = (x, y)
    ax.add_patch(FancyBboxPatch((x - BW / 2, y - BH / 2), BW, BH,
                                boxstyle="round,pad=0.03,rounding_size=0.07",
                                facecolor=fill, edgecolor=edge, lw=1.6, zorder=3))
    ax.text(x, y + BH / 2 - 0.19, f"{code} {name}", ha="center", va="center",
            fontsize=12.4, fontweight="bold", color="#12263f", zorder=4)
    ax.text(x, y - 0.16, "\n".join(fields), ha="center", va="center",
            fontsize=9.0, color="#33475b", linespacing=1.42, zorder=4)


def clip(code, toward):
    """从实体框中心朝 toward 方向射线，返回与框边界的交点。"""
    cx, cy = POS[code]
    dx, dy = toward[0] - cx, toward[1] - cy
    sx = (BW / 2) / abs(dx) if abs(dx) > 1e-9 else float("inf")
    sy = (BH / 2) / abs(dy) if abs(dy) > 1e-9 else float("inf")
    t = min(sx, sy)
    return cx + dx * t, cy + dy * t


def rel(a, b, ka="1", kb="N", dashed=False, rad=0.0):
    pa = clip(a, POS[b])
    pb = clip(b, POS[a])
    color = "#b5651d" if dashed else "#2f5c8f"
    ax.add_patch(FancyArrowPatch(pa, pb, arrowstyle="-", lw=1.2 if dashed else 1.7,
                                 linestyle="--" if dashed else "-", color=color,
                                 connectionstyle=f"arc3,rad={rad}", zorder=2))
    # 方向向量与垂线，用于把基数标注推到连线侧边
    vx, vy = pb[0] - pa[0], pb[1] - pa[1]
    norm = (vx ** 2 + vy ** 2) ** 0.5 or 1.0
    ux, uy = vx / norm, vy / norm
    nx, ny = -uy, ux
    for pt, sgn, lab in ((pa, 1, ka), (pb, -1, kb)):
        lx = pt[0] + ux * 0.30 * sgn + nx * 0.22
        ly = pt[1] + uy * 0.30 * sgn + ny * 0.22
        ax.text(lx, ly, lab, fontsize=10.5, color=color, ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.10", fc="white", ec="none", alpha=0.92),
                zorder=6)


# ---------- 实体（四层布局） ----------
entity(5.9, 8.75, "E1", "用户档案",
       ["user_id (PK)", "elder_name / phone", "address / history_dept"])

entity(1.6, 6.70, "E2", "家属联系人", ["family_id (PK)", "name / relation", "phone"])
entity(5.9, 6.70, "E8", "预约记录", ["appoint_id (PK)", "user_id / slot_id", "(user,slot 幂等)"])
entity(10.2, 6.70, "E7", "日程条目", ["schedule_id (PK)", "title / start / end", "remind_before_min"])

entity(1.6, 4.75, "E9", "通知记录", ["(无主键·追加序)", "family_id / content", "仅成功时落记录"])
entity(5.9, 4.75, "E6", "号源时段", ["slot_id (PK)", "start / end / doctor", "按需生成·不存储"])

entity(1.6, 2.85, "E3", "医院", ["hospital_id (PK)", "name / address", "alias[]"])
entity(5.9, 2.85, "E4", "科室", ["dept_id (PK)", "name / appoint_type", "alias[]"])
entity(10.2, 2.85, "E5", "材料规则", ["(dept_id, appoint_type)", "items[]", "缺失 → NO_RULE"])

# 右侧独立记录
entity(14.3, 6.70, "E10", "工具调用日志", ["(无主键·序号)", "tool / params / result", "at（缺 trace_id）"],
       fill="#f6f2ea", edge="#9a7b45")
entity(14.3, 4.75, "E11", "会话槽位", ["slots ×7（三态）", "step_status ×9", "result → 卡片"],
       fill="#f6f2ea", edge="#9a7b45")

# ---------- 关系 ----------
rel("E1", "E2")                 # 用户 1:N 家属
rel("E1", "E8")                 # 用户 1:N 预约
rel("E1", "E7")                 # 用户 1:N 日程（含新建提醒）
rel("E2", "E9")                 # 家属 1:N 通知记录
rel("E6", "E8")                 # 号源 1:N 预约（一次预约只落一个时段）
rel("E4", "E6")                 # 科室 1:N 号源（号源由科室＋星期几生成）
rel("E4", "E5")                 # 科室 1:N 材料规则
rel("E3", "E4", dashed=True)    # 医院↔科室：逻辑关联，未落外键
rel("E8", "E7", dashed=True)    # 预约↔新建提醒：缺 appoint_id

# ---------- 分组框：独立记录 ----------
ax.add_patch(FancyBboxPatch((12.95, 4.00), 2.95, 3.42,
                            boxstyle="round,pad=0.05,rounding_size=0.12",
                            facecolor="none", edgecolor="#c9b48a", lw=1.1,
                            linestyle=(0, (4, 3)), zorder=1))
ax.text(14.42, 3.72, "独立记录：不参与外键关联\n（按会话/追加序定位）",
        ha="center", va="center", fontsize=9.4, color="#8a6d3b")

# ---------- 图例 ----------
ax.add_patch(FancyBboxPatch((0.42, 0.55), 6.55, 0.98,
                            boxstyle="round,pad=0.05", facecolor="white",
                            edgecolor="#c8c8c8", lw=1.0, zorder=3))
ax.plot([0.72, 1.42], [1.20, 1.20], color="#2f5c8f", lw=1.7, zorder=4)
ax.text(1.55, 1.20, "实线：代码中真实存在的外键引用", fontsize=9.8, va="center", zorder=4)
ax.plot([0.72, 1.42], [0.88, 0.88], color="#b5651d", lw=1.2, ls="--", zorder=4)
ax.text(1.55, 0.88, "虚线：逻辑关联，未落外键（两类偏差见 2.3.3）", fontsize=9.8, va="center", zorder=4)
ax.text(7.25, 1.04, "PK＝主键；1／N＝关系基数；E1～E11 与 2.3.1 实体清单编号一一对应。",
        fontsize=9.6, color="#555", va="center")

ax.set_title("图2-6　复诊事项协同办理智能体 E-R 图（演示阶段内存数据模型）",
             fontsize=15.5, pad=16)

out_dir = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "..", "docs", "figs"))
os.makedirs(out_dir, exist_ok=True)
out = os.path.join(out_dir, "图2-6-E-R图.png")
fig.savefig(out, bbox_inches="tight", facecolor="white")
print("saved:", out)
