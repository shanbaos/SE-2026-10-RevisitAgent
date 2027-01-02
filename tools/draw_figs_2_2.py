# -*- coding: utf-8 -*-
"""生成第 2.2 节设计图：图2-2 模块结构图、图2-3 模块协作图（顺序图）、图2-4 关键模块程序逻辑图、图2-5 会话状态机图。

图号按 A 在 PR #9 的定案（四类必做图连号：2-2/2-3/2-4，状态机图作附加图放 2-5）。
用法：python tools/draw_figs_2_2.py [22|23|24|25|all]
输出：docs/figs/图2-2-模块结构图.png 等（与图1-1 同套配色：浅蓝底 #f2f6fb / 深蓝框 #2f5c8f）
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle, Circle, Polygon

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "figs")

INK = "#1f2d3d"
BLUE = "#2f5c8f"
BLUE_FILL = "#f2f6fb"
BAND = "#eef3f8"
ORANGE = "#a1642a"
ORANGE_FILL = "#fbf4ea"
GREEN = "#2c6e57"
GREEN_FILL = "#eff7f3"
RED = "#9e3838"
RED_FILL = "#fbf0ee"
GREY = "#5a6672"


def box(ax, x, y, w, h, text, fc=BLUE_FILL, ec=BLUE, fs=10, lw=1.4, bold=False, rounding=0.12, tc=INK):
    """以 (x, y) 为左下角画圆角框，文字居中。"""
    ax.add_patch(FancyBboxPatch((x + rounding, y + rounding), w - 2 * rounding, h - 2 * rounding,
                                boxstyle="round,pad=%.2f,rounding_size=%.2f" % (rounding, rounding),
                                facecolor=fc, edgecolor=ec, lw=lw, zorder=3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=tc,
            fontweight="bold" if bold else "normal", linespacing=1.45, zorder=4)


def arrow(ax, p1, p2, text=None, color=INK, ls="-", lw=1.5, rad=0.0, fs=9.5, style="-|>",
          tx=0.0, ty=0.0, ha="center", va="center", ms=14):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=ms, lw=lw,
                                 linestyle=ls, color=color,
                                 connectionstyle="arc3,rad=%.2f" % rad, zorder=2,
                                 shrinkA=0, shrinkB=0))
    if text:
        mx, my = (p1[0] + p2[0]) / 2 + tx, (p1[1] + p2[1]) / 2 + ty
        ax.text(mx, my, text, ha=ha, va=va, fontsize=fs, color=color, zorder=5,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.92))


def save(fig, name):
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, name)
    fig.savefig(out, bbox_inches="tight", facecolor="white", dpi=200)
    plt.close(fig)
    print("saved:", out)


# ======================= 图2-2 模块结构图 =======================
def fig22():
    fig, ax = plt.subplots(figsize=(14.2, 9.4))
    ax.set_xlim(0, 14.2)
    ax.set_ylim(0, 10.2)
    ax.axis("off")

    L, R = 0.35, 14.05          # 各层外框左右
    # ---- 四个层外框 ----
    bands = [
        (8.35, 1.45, "交互层", "main.py"),
        (5.05, 2.80, "智能体层", "agent.py"),
        (2.45, 2.05, "工具层", "tools.py"),
        (0.20, 1.65, "数据层", "tools.py 内"),
    ]
    for y, h, name, fname in bands:
        ax.add_patch(Rectangle((L, y), R - L, h, facecolor=BAND, edgecolor="#b9c9d8", lw=1.1, zorder=1))
        ax.text(1.05, y + h / 2, name + "\n" + fname, ha="center", va="center", fontsize=11.5,
                color=BLUE, fontweight="bold", linespacing=1.6, zorder=5)

    # ---- 交互层 ----
    box(ax, 1.90, 8.58, 4.20, 1.00, "交互模块（banner / converse / demo / chat）", fs=9.6)
    ax.text(11.0, 9.08, "只做输入输出与场景编排；注入 say / ask / confirm 三个回调", ha="center",
            va="center", fontsize=9.6, color=GREY, zorder=5)

    # ---- 智能体层：五个模块 ----
    mods = [
        ("需求理解模块\nunderstand()\n_parse_date()", 2.93, BLUE_FILL, BLUE),
        ("槽位补全模块\nnext_question()\nfill()", 5.21, BLUE_FILL, BLUE),
        ("计划管理模块\nshow_plan()\nadjust_plan()", 7.49, BLUE_FILL, BLUE),
        ("任务编排模块\nrun()\n（九步顺序执行）", 9.77, BLUE_FILL, BLUE),
        ("确认与安全模块\n_do_confirm()\n_judge_confirm()\ncheck_boundary()", 12.05, ORANGE_FILL, ORANGE),
    ]
    w, h = 2.06, 1.55
    for text, cx, fc, ec in mods:
        box(ax, cx - w / 2, 5.42, w, h, text, fs=9.0, fc=fc, ec=ec)
    ax.text(7.2, 5.235,
            "run() 按「理解 → 补全 → 计划 → 确认 → 执行」推进；确认与安全模块在每个写操作前介入，是唯一能阻断流程的模块",
            ha="center", va="center", fontsize=9.2, color=GREY, zorder=5)

    # ---- 工具层：工具适配模块 ----
    box(ax, 1.90, 2.60, 11.25, 1.75, "", fc=GREEN_FILL, ec=GREEN)
    ax.text(7.5, 4.14, "工具适配模块：八个模拟工具（唯一产生副作用的出口，调用即写 TRACE_LOG）",
            ha="center", va="center", fontsize=9.6, color=INK, zorder=5)
    tools = ["appointment_search", "appointment_book", "schedule_query", "schedule_create",
             "travel_plan", "notify_family", "profile_get", "docs_check"]
    for i, t in enumerate(tools):
        row, col = divmod(i, 4)
        tx = 2.18 + col * 2.78
        ty = 3.62 - row * 0.50
        ax.text(tx, ty, t + "()", fontsize=9.0, family="Consolas", color=INK, ha="left", va="center", zorder=5)

    # ---- 数据层：两个模块 ----
    box(ax, 1.90, 0.36, 7.45, 1.32,
        "演示数据模块（固定数据只读）\nHOSPITALS · DEPTS · MATERIAL_RULES · PROFILE · FAMILY · SCHEDULES\n运行期追加：APPOINTMENTS · CREATED_SCHEDULES · NOTIFY_LOG（工具适配模块写入）",
        fs=8.2)
    box(ax, 9.55, 0.36, 3.60, 1.32,
        "日志与重放模块\nTRACE_LOG · _log() · dump_trace()", fs=9.0)

    # ---- 层间调用箭头（画在层与层的空隙里） ----
    ax.annotate("", xy=(3.05, 8.38), xytext=(3.05, 7.82),
                arrowprops=dict(arrowstyle="<|-|>", color=INK, lw=1.5, mutation_scale=14))
    ax.text(3.30, 8.10, "用户原话 → 回调注入；say / ask / confirm 由交互层提供（换回调即可脚本化重放）",
            fontsize=9.3, color=INK, ha="left", va="center", zorder=6,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.95))

    ax.annotate("", xy=(7.20, 4.53), xytext=(7.20, 5.02),
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.5, mutation_scale=14))
    ax.text(7.45, 4.775, "只能从智能体层调工具：入参用 ID，返回带 ok 的字典", fontsize=9.3, color=INK,
            ha="left", va="center", zorder=6,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.95))

    ax.annotate("", xy=(7.20, 1.88), xytext=(7.20, 2.42),
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.5, mutation_scale=14))
    ax.text(7.45, 2.15, "工具读写演示数据、追加 TRACE_LOG；禁止反向与跨层调用（交互层不得直接调工具）",
            fontsize=9.3, color=INK, ha="left", va="center", zorder=6,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.95))

    save(fig, "图2-2-模块结构图.png")


# ======================= 图2-5 会话状态机图 =======================
def state_box(ax, cx, cy, en, cn, w=1.72, h=0.86, fc=BLUE_FILL, ec=BLUE):
    box(ax, cx - w / 2, cy - h / 2, w, h, "", fs=9.0, fc=fc, ec=ec, lw=1.5)
    ax.text(cx, cy + 0.19, en, ha="center", va="center", fontsize=9.2, color=ec,
            fontweight="bold", zorder=5)
    if "\n" in cn:
        ax.text(cx, cy - 0.21, cn, ha="center", va="center", fontsize=7.8, color=INK, zorder=5, linespacing=1.2)
    else:
        ax.text(cx, cy - 0.20, cn, ha="center", va="center", fontsize=8.6, color=INK, zorder=5)


def trans_label(ax, x, y, text, fs=8.2, color=INK, ha="center", va="center", style="normal"):
    ax.text(x, y, text, ha=ha, va=va, fontsize=fs, color=color, style=style, zorder=6,
            linespacing=1.25, bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.92))


def fig25():
    fig, ax = plt.subplots(figsize=(15.6, 9.8))
    fig.subplots_adjust(left=0.005, right=0.995, top=0.925, bottom=0.01)
    ax.set_xlim(0, 16.0)
    ax.set_ylim(0.0, 9.75)
    ax.axis("off")
    ROW = 8.0
    xs = {"COLLECTING": 1.50, "PLANNING": 4.12, "CHECKING": 6.74,
          "CONFIRMING": 9.36, "EXECUTING": 11.98, "COMPLETED": 14.60}
    HW = 0.86  # 半宽

    # ---- 一行六个状态 ----
    state_box(ax, xs["COLLECTING"], ROW, "COLLECTING", "收集信息")
    state_box(ax, xs["PLANNING"], ROW, "PLANNING", "展示/调整计划")
    state_box(ax, xs["CHECKING"], ROW, "CHECKING", "查询与检查")
    state_box(ax, xs["CONFIRMING"], ROW, "CONFIRMING", "等待明确确认", fc=ORANGE_FILL, ec=ORANGE)
    state_box(ax, xs["EXECUTING"], ROW, "EXECUTING", "执行单次操作")
    state_box(ax, xs["COMPLETED"], ROW, "COMPLETED", "办理完成", fc=GREEN_FILL, ec=GREEN)

    # 初态
    ax.add_patch(Circle((0.33, ROW), 0.105, facecolor=INK, edgecolor=INK, zorder=5))
    ax.annotate("", xy=(xs["COLLECTING"] - HW - 0.01, ROW), xytext=(0.44, ROW),
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.5, mutation_scale=13))
    trans_label(ax, 0.55, ROW + 0.58, "T01\n首条消息", fs=7.6)

    # 主干迁移（同一行相邻状态）
    main = [("COLLECTING", "PLANNING", "T04\n收齐必填"),
            ("PLANNING", "CHECKING", "T06\n接受计划"),
            ("CHECKING", "CONFIRMING", "T08\n选定时段"),
            ("CONFIRMING", "EXECUTING", "T12\n明确同意"),
            ("EXECUTING", "COMPLETED", "T14\n全部完成")]
    for a, b, lab in main:
        x1, x2 = xs[a] + HW, xs[b] - HW
        ax.add_patch(FancyArrowPatch((x1, ROW), (x2, ROW), arrowstyle="-|>", mutation_scale=13,
                                     lw=1.5, color=INK, zorder=2, shrinkA=0, shrinkB=0))
        trans_label(ax, (x1 + x2) / 2, ROW + 0.33, lab, fs=7.5)

    # 终态标记
    ax.add_patch(FancyArrowPatch((xs["COMPLETED"] + HW, ROW), (15.66, ROW), arrowstyle="-|>",
                                 mutation_scale=13, lw=1.5, color=INK, zorder=2, shrinkA=0, shrinkB=0))
    trans_label(ax, 15.48, ROW + 0.40, "T20", fs=7.8)
    ax.add_patch(Circle((15.80, ROW), 0.12, facecolor="white", edgecolor=INK, lw=1.4, zorder=5))
    ax.add_patch(Circle((15.80, ROW), 0.06, facecolor=INK, edgecolor=INK, zorder=6))

    # ---- 自环（状态内重问/等待） ----
    loops = [("COLLECTING", "T03 仍缺项\n或有歧义", 1.06),
             ("PLANNING", "T05 要求改计划", 0.94),
             ("CHECKING", "T07 无号或冲突\n→给≤3个备选", 1.06),
             ("CONFIRMING", "T09 拒绝提醒或通知\n（跳过该项，留本状态）", 1.06),
             ("COMPLETED", "T21 取消已约／T22 改约（先出确认页）\nT23 改约撞号→原预约不动，仍留本状态", 1.06)]
    for st, lab, dy in loops:
        cx = xs[st]
        top = ROW + 0.43
        ax.add_patch(FancyArrowPatch((cx - 0.20, top), (cx + 0.20, top),
                                     arrowstyle="-|>", mutation_scale=11, lw=1.3, color=GREY,
                                     connectionstyle="arc3,rad=-1.15", zorder=2, shrinkA=0, shrinkB=0))
        trans_label(ax, cx, ROW + dy, lab, fs=7.6, color=GREY)

    # ---- T13：EXECUTING 成功且仍有待确认项 → 回 CONFIRMING ----
    xa, xb = xs["EXECUTING"] - 0.34, xs["CONFIRMING"] + 0.30
    ax.add_patch(FancyArrowPatch((xa, ROW + 0.43), (xb, ROW + 0.43), arrowstyle="-|>",
                                 mutation_scale=12, lw=1.4, color=ORANGE,
                                 connectionstyle="arc3,rad=-0.42", zorder=2, shrinkA=0, shrinkB=0))
    trans_label(ax, (xa + xb) / 2 - 0.15, ROW + 1.40,
                "T13 成功且仍有待确认项\n（生成下一确认标识）", fs=7.7, color=ORANGE)

    # ---- T11：CONFIRMING 确认环节改参数 → 回 PLANNING ----
    xa, xb = xs["CONFIRMING"] - 0.22, xs["PLANNING"] + 0.22
    ax.add_patch(FancyArrowPatch((xa, ROW - 0.43), (xb, ROW - 0.43), arrowstyle="-|>",
                                 mutation_scale=13, lw=1.5, color=ORANGE,
                                 connectionstyle="arc3,rad=0.30", zorder=2, shrinkA=0, shrinkB=0))
    trans_label(ax, (xa + xb) / 2 - 0.05, ROW - 1.38,
                "T11 确认环节改参数 → 旧 confirmation_id 作废，按 T05 重算",
                fs=7.9, color=ORANGE)

    # ---- T10：CONFIRMING 拒绝提交预约 → COMPLETED（v0.4：三步记已跳过，出卡后结束，不回 PLANNING）----
    t10y = 6.15
    tx = [xs["CONFIRMING"], xs["CONFIRMING"], xs["COMPLETED"], xs["COMPLETED"]]
    ty = [ROW - 0.43, t10y, t10y, ROW - 0.43]
    ax.plot(tx, ty, color="white", lw=5.0, zorder=3.4, solid_capstyle="butt")   # 白色衬底：穿过 T15 红线处像跳线
    ax.plot(tx[:3], ty[:3], color=ORANGE, lw=1.5, zorder=3.5, solid_capstyle="butt")
    ax.add_patch(FancyArrowPatch((tx[2], ty[2]), (tx[3], ty[3]), arrowstyle="-|>", mutation_scale=13,
                                 lw=1.5, color=ORANGE, zorder=3.5, shrinkA=0, shrinkB=0))
    trans_label(ax, 10.10, 5.90, "T10 拒绝提交预约（三步记已跳过，出卡片后结束）", fs=7.9, color=ORANGE)

    # ---- FAILED 及其往返 ----
    FY = 5.15
    state_box(ax, xs["EXECUTING"], FY, "FAILED", "执行失败\n（T16 待查证）", fc=RED_FILL, ec=RED)
    ax.add_patch(FancyArrowPatch((xs["EXECUTING"] + 0.20, ROW - 0.43), (xs["EXECUTING"] + 0.20, FY + 0.43),
                                 arrowstyle="-|>", mutation_scale=13, lw=1.5, color=RED,
                                 zorder=2, shrinkA=0, shrinkB=0))
    trans_label(ax, xs["EXECUTING"] + 0.42, (ROW + FY) / 2 + 0.12,
                "T15 工具明确返回失败\nT16 结果不明（待查证，\n禁止自动重试）", fs=7.7, color=RED, ha="left")
    ax.add_patch(FancyArrowPatch((xs["EXECUTING"] - 0.20, FY + 0.43), (xs["EXECUTING"] - 0.20, ROW - 0.43),
                                 arrowstyle="-|>", mutation_scale=13, lw=1.5, color=RED,
                                 zorder=2, shrinkA=0, shrinkB=0))
    trans_label(ax, xs["EXECUTING"] - 0.42, (ROW + FY) / 2, "T17 重试\n（仅 T15；一次）",
                fs=7.7, color=RED, ha="right")

    # T18：FAILED 改方案 → PLANNING（折线：向左再向上进 PLANNING 底部）
    ax.add_patch(FancyArrowPatch((xs["EXECUTING"] - HW, FY), (xs["PLANNING"], ROW - 0.43),
                                 arrowstyle="-|>", mutation_scale=13, lw=1.4, color=RED,
                                 connectionstyle="angle,angleA=180,angleB=90,rad=14",
                                 zorder=2, shrinkA=0, shrinkB=0))
    trans_label(ax, 5.55, FY + 0.34, "T18 改方案（按 T05 作废失效项）", fs=7.9, color=RED)

    # ---- 任意非终态：T02 紧急中断 / T19 取消 ----
    GX, GY = 4.30, 3.55
    box(ax, GX - 1.28, GY - 0.36, 2.56, 0.72, "任意非终态\n（含 CONFIRMING、FAILED）", fs=8.6, fc="#f4f4f4", ec=GREY)
    state_box(ax, 8.55, GY, "EMERGENCY", "紧急中断", fc=RED_FILL, ec=RED)
    state_box(ax, 12.05, GY, "CANCELLED", "用户终止", fc=GREEN_FILL, ec=GREEN)
    ax.add_patch(FancyArrowPatch((GX + 1.28, GY), (8.55 - HW, GY), arrowstyle="-|>", mutation_scale=13,
                                 lw=1.5, color=RED, linestyle=(0, (5, 3)), zorder=2, shrinkA=0, shrinkB=0))
    trans_label(ax, (GX + 1.28 + 8.55 - HW) / 2, GY - 0.36, "T02 命中紧急识别\n（优先于一切待确认项）", fs=7.5, color=RED)

    # T19 折线：G 底部 → 下 → 右 → 上进入 CANCELLED 底部
    yline = GY - 0.80
    ax.plot([GX, GX], [GY - 0.36, yline], color=GREEN, lw=1.5, linestyle=(0, (5, 3)), zorder=2)
    ax.plot([GX, 12.05], [yline, yline], color=GREEN, lw=1.5, linestyle=(0, (5, 3)), zorder=2)
    ax.add_patch(FancyArrowPatch((12.05, yline), (12.05, GY - 0.43), arrowstyle="-|>", mutation_scale=13,
                                 lw=1.5, color=GREEN, linestyle=(0, (5, 3)), zorder=2, shrinkA=0, shrinkB=0))
    trans_label(ax, 8.30, yline - 0.40,
                "T19 用户明确表示「不办了／取消整个办理」\n（不能由「不想通知家属」推出；已成功的写操作不回滚但须告知）",
                fs=7.8, color=GREEN)

    # 终态标记（EMERGENCY / CANCELLED）
    for cx in (8.55, 12.05):
        ax.add_patch(Circle((cx + HW + 0.15, GY), 0.10, facecolor="white", edgecolor=INK, lw=1.4, zorder=5))
        ax.add_patch(Circle((cx + HW + 0.15, GY), 0.05, facecolor=INK, edgecolor=INK, zorder=6))

    # 图例
    ax.text(0.45, 1.62,
            "● 初态　◎ 终态（COMPLETED / CANCELLED / EMERGENCY）　→ 迁移，标注为《状态与业务规则说明 v0.5》第三节 T 编号与触发事件；自环＝状态内重问、等待或办完后重新发起（T21～T23）；T10 指向 COMPLETED（出卡后结束），T11 仍回 PLANNING。",
            fontsize=8.6, color=GREY, ha="left", va="center")
    ax.text(0.45, 1.18,
            "约束：未获明确同意不得由 CONFIRMING 直入 EXECUTING（硬约束 1）；不可由终态直接回到 EXECUTING（硬约束 2）；T16 结果不明不得走 T17 重试（硬约束 3）。",
            fontsize=8.6, color=GREY, ha="left", va="center")
    ax.text(0.45, 0.74,
            "现状（GAP-02）：上述迁移目前由 agent.py 的九步顺序流程隐含实现，尚无 state 变量；随 api.py 落地后，接口返回的 state 只取图中九个值之一。",
            fontsize=8.6, color=GREY, ha="left", va="center")

    save(fig, "图2-5-会话状态机图.png")


# ======================= 图2-3 模块协作图（顺序图） =======================
def fig23():
    fig, ax = plt.subplots(figsize=(15.4, 13.6))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.94, bottom=0.01)
    ax.set_xlim(0, 15.4)
    ax.set_ylim(0, 13.5)
    ax.axis("off")

    # 六条生命线的横坐标
    X = {"用户": 1.05, "交互层": 3.55, "确认模块": 6.35, "任务编排": 9.05, "工具适配": 11.60, "数据层": 14.05}
    heads = [
        ("用户", "老年用户", 1.75),
        ("交互层", "main.py：say / confirm 回调", 2.30),
        ("确认模块", "确认与安全模块 _do_confirm / _judge_confirm", 2.75),
        ("任务编排", "任务编排模块 Agent.run（步骤6 提交预约）", 2.75),
        ("工具适配", "工具适配模块 tools.appointment_book", 2.45),
        ("数据层", "APPOINTMENTS · TRACE_LOG", 2.05),
    ]
    TOP, BOT = 12.48, 1.72
    for key, sub, w in heads:
        cx = X[key]
        box(ax, cx - w / 2, TOP + 0.06, w, 0.78, "", fs=8.3,
            fc=ORANGE_FILL if key == "确认模块" else (GREEN_FILL if key in ("工具适配", "数据层") else BLUE_FILL),
            ec=ORANGE if key == "确认模块" else (GREEN if key in ("工具适配", "数据层") else BLUE), lw=1.5)
        ax.text(cx, TOP + 0.64, key, ha="center", va="center", fontsize=10.2, fontweight="bold", color=INK, zorder=5)
        ax.text(cx, TOP + 0.29, sub, ha="center", va="center", fontsize=7.4, color=GREY, zorder=5)
        ax.plot([cx, cx], [BOT, TOP + 0.05], color="#8a97a5", lw=1.0, linestyle=(0, (4, 3)), zorder=1)

    def msg(y, a, b, text, kind="call", fs=8.3, ty=0.16, color=None, lx=None):
        x1, x2 = X[a], X[b]
        c = color or (INK if kind == "call" else GREY)
        ax.add_patch(FancyArrowPatch((x1, y), (x2, y), arrowstyle="-|>", mutation_scale=12, lw=1.4,
                                     color=c, linestyle="-" if kind == "call" else (0, (5, 3)),
                                     zorder=3, shrinkA=0, shrinkB=0))
        mx = lx if lx is not None else (x1 + x2) / 2
        ax.text(mx, y + ty, text, ha="center", va="bottom", fontsize=fs, color=c, zorder=6,
                linespacing=1.3, bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.95))

    def note(x, y, text, w, fs=8.0, fc="#fbf7ec", ec="#b08a4a", ha="left"):
        box(ax, x if ha == "left" else x - w, y - 0.16, w, 0.36, "", fs=fs, fc=fc, ec=ec, lw=0.9)
        ax.text((x if ha == "left" else x - w) + w / 2, y, text, ha="center", va="center",
                fontsize=fs, color=INK, zorder=6)

    # ---------- 确认前的调用 ----------
    msg(11.86, "任务编排", "确认模块", "1: _do_confirm(标题, [谁 / 什么时间 / 有什么影响])")
    msg(11.36, "确认模块", "交互层", "2: say(\"【请您确认】马上要办的事 …\")")
    msg(10.86, "交互层", "用户", "3: 确认页文案（做什么 / 对谁 / 时间 / 影响）")
    msg(10.36, "用户", "交互层", "4: 回答「确认」/「先不办」/ 听不懂的话")
    msg(9.86, "交互层", "确认模块", "5: confirm(提示语) 取回原话")

    # 自调用：_judge_confirm
    y0 = 9.88
    ax.plot([X["确认模块"], X["确认模块"] + 0.45], [y0 - 0.10, y0 - 0.10], color=INK, lw=1.3, zorder=3)
    ax.plot([X["确认模块"] + 0.45, X["确认模块"] + 0.45], [y0 - 0.10, y0 - 0.58], color=INK, lw=1.3, zorder=3)
    ax.add_patch(FancyArrowPatch((X["确认模块"] + 0.45, y0 - 0.58), (X["确认模块"] + 0.02, y0 - 0.58),
                                 arrowstyle="-|>", mutation_scale=11, lw=1.3, color=INK, zorder=3, shrinkA=0, shrinkB=0))
    ax.text(X["确认模块"] + 0.55, y0 - 0.34,
            "_judge_confirm(ans)：先否后肯 → True / False / None\nNone：复述重问一次；两次都听不懂按拒绝（False）",
            ha="left", va="center", fontsize=7.8, color=INK, zorder=6, linespacing=1.35)

    # ---------- alt 框 ----------
    FX1, FX2, FY1, FY2 = 0.30, 15.15, 9.05, 1.78
    ax.add_patch(Rectangle((FX1, FY2), FX2 - FX1, FY1 - FY2, fill=False, edgecolor="#7a8694", lw=1.3, zorder=4))
    ax.add_patch(FancyBboxPatch((FX1, FY1 - 0.34), 0.62, 0.34, boxstyle="square,pad=0", facecolor="#e9eef3",
                                edgecolor="#7a8694", lw=1.0, zorder=5))
    ax.text(FX1 + 0.31, FY1 - 0.17, "alt", ha="center", va="center", fontsize=8.6, fontweight="bold",
            color=INK, zorder=6)

    # 分支一：同意
    ax.text(FX1 + 0.72, FY1 - 0.17, "[同意：_judge_confirm 返回 True]", ha="left", va="center",
            fontsize=8.6, color=INK, zorder=6)
    msg(8.42, "确认模块", "任务编排", "6: 返回 True", color=INK)
    msg(7.94, "任务编排", "工具适配", "7: appointment_book(\"U01\", slot_id)", color=INK)
    msg(7.44, "工具适配", "数据层", "8: 查 APPOINTMENTS：(U01, slot_id) 是否已有记录？", color=INK)
    msg(6.96, "数据层", "工具适配", "9: 无重复 → 追加预约记录 AP001；_log() 追加 TRACE_LOG", kind="ret")
    msg(6.46, "工具适配", "任务编排", "10: {ok: true, appoint_id: \"AP001\", dup: false}", kind="ret")
    msg(5.96, "任务编排", "交互层", "11: say(\"约上了，预约号AP001\")；步骤置「已完成」", color=INK)
    note(9.18, 5.48, "随后进入步骤7：创建提醒再次 _do_confirm（图2-5 的 T13 回到 CONFIRMING → T12），\n再经步骤8 通知家属、步骤9 生成事项卡片（本图略，见 2.2.3 与 run() 步骤7～9）", 5.55, fs=7.6)

    # 分隔线一
    ax.plot([FX1, FX2], [5.02, 5.02], color="#7a8694", lw=1.0, linestyle=(0, (6, 3)), zorder=4)
    ax.text(FX1 + 0.72, 4.86, "[拒绝：返回 False（含连续两次听不懂）]", ha="left", va="center", fontsize=8.6, color=ORANGE, zorder=6)
    msg(4.50, "确认模块", "任务编排", "12: 返回 False", color=ORANGE)
    msg(4.02, "任务编排", "交互层", "13: say(\"好，那这个号先不约了\")；预约 / 提醒 / 通知三项 step_status 置「已跳过」", color=ORANGE)
    msg(3.54, "任务编排", "用户", "14: 事项卡：预约号「未预约」、提醒「用户已取消」、家属「未发送」，随后结束", kind="ret", color=ORANGE)
    ax.text(4.60, 3.20, "全程未调用 appointment_book / schedule_create / notify_family —— TC-08 断言三类记录均为 0（BUG-005 回归通过）",
            ha="center", va="center", fontsize=7.8, color=GREY, zorder=6)

    # 分隔线二
    ax.plot([FX1, FX2], [2.96, 2.96], color="#7a8694", lw=1.0, linestyle=(0, (6, 3)), zorder=4)
    ax.text(FX1 + 0.72, 2.80, "[提交失败：appointment_book 返回 ok: false]", ha="left", va="center", fontsize=8.6, color=RED, zorder=6)
    msg(2.44, "工具适配", "任务编排", "15: {ok: false, error: \"SLOT_TAKEN\", msg: \"该时段刚被他人约满\"}", kind="ret", color=RED)
    msg(1.98, "任务编排", "交互层", "16: say(\"预约没成功（该时段刚被他人约满），要不要换一个时间？\")；步骤置「失败」并结束", color=RED)

    # 图下注
    ax.text(0.35, 1.22,
            "读法：实线箭头＝调用，虚线箭头＝返回；编号即调用先后。参与者按 2.1.3 的模块划分，括号内为 agent.py 的实际函数；步骤 6～8 三条写操作各自独立确认。",
            ha="left", va="center", fontsize=8.2, color=GREY, zorder=6)
    ax.text(0.35, 0.78,
            "现状：命令行版本里「交互层」是 main.py 的 say / confirm 回调；api.py 落地后交互层换成 HTTP 接口，上图调用关系与判定顺序不变，另新增 session_id / confirmation_id 字段。",
            ha="left", va="center", fontsize=8.2, color=GREY, zorder=6)

    save(fig, "图2-3-模块协作图.png")


# ======================= 图2-4 关键模块程序逻辑图 =======================
def diamond(ax, cx, cy, w, h, text, fc=ORANGE_FILL, ec=ORANGE, fs=8.4):
    """以 (cx, cy) 为中心画菱形判定框。"""
    pts = [(cx, cy + h / 2), (cx + w / 2, cy), (cx, cy - h / 2), (cx - w / 2, cy)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=fc, edgecolor=ec, lw=1.4, zorder=3))
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fs, color=INK, zorder=4,
            linespacing=1.35, fontweight="bold")


def flow(ax, pts, color=INK, lw=1.5, ls="-", head=True):
    """按折线坐标连画箭头（最后一小段带箭头），节点转弯处为直角。"""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    if head:
        ax.plot(xs[:-1] + [xs[-1]], ys[:-1] + [ys[-1]], color=color, lw=lw, linestyle=ls,
                zorder=2, solid_capstyle="butt")
        ax.add_patch(FancyArrowPatch((xs[-2], ys[-2]), (xs[-1], ys[-1]), arrowstyle="-|>",
                                     mutation_scale=12, lw=lw, linestyle=ls, color=color,
                                     zorder=2, shrinkA=0, shrinkB=0))
    else:
        ax.plot(xs, ys, color=color, lw=lw, linestyle=ls, zorder=2, solid_capstyle="butt")


def fig24():
    fig, ax = plt.subplots(figsize=(15.4, 11.4))
    fig.subplots_adjust(left=0.005, right=0.995, top=0.945, bottom=0.005)
    ax.set_xlim(0, 15.3)
    ax.set_ylim(0, 11.2)
    ax.axis("off")

    # ---------- 中间主干 ----------
    MX = 6.5
    box(ax, MX - 2.45, 9.84, 4.9, 0.62, "开始：进入确认节点 _do_confirm(标题, 文案行)", fs=8.8, bold=False)
    box(ax, MX - 2.65, 9.13, 5.3, 0.58, "say 打印确认页：做什么 / 对谁 / 什么时间 / 有什么影响", fs=8.6)
    box(ax, MX - 2.15, 8.41, 4.3, 0.54, "confirm 回调取回用户回答 ans（原话）", fs=8.6)
    flow(ax, [(MX, 9.84), (MX, 9.71)])
    flow(ax, [(MX, 9.13), (MX, 8.95)])

    diamond(ax, MX, 7.66, 3.5, 1.26, "先否后肯\n_judge_confirm(ans)", fs=8.3)
    flow(ax, [(MX, 8.41), (MX, 8.29)])

    diamond(ax, MX, 5.92, 3.0, 1.02, "已重问过一次？", fs=8.2)
    flow(ax, [(MX, 7.03), (MX, 6.43)])
    ax.text(MX - 0.14, 6.80, "都不命中 → None（没听明白）", ha="right", va="center",
            fontsize=8.0, color=INK, zorder=6,
            bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.92))

    box(ax, MX - 2.15, 4.20, 4.3, 0.74, "复述重问一次\n「同意就回'确认'，不同意就回'先不办'」", fs=8.2)
    flow(ax, [(MX, 5.41), (MX, 4.94)])
    ax.text(MX + 0.14, 5.17, "否（第 1 次没听明白）", ha="left", va="center",
            fontsize=8.0, color=INK, zorder=6,
            bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.92))

    # 重问后回到判定：从 N 右侧绕上去，汇入 D1→D2 的连线
    flow(ax, [(MX + 2.15, 4.57), (9.15, 4.57), (9.15, 6.70), (MX + 0.04, 6.70)])
    ax.text(9.27, 5.60, "重问后重新回答、再判定", ha="center", va="center", fontsize=7.8,
            color=GREY, rotation=90, zorder=6)

    # ---------- 左列：拒绝（False） ----------
    LX, LW = 1.85, 3.1
    box(ax, LX - 1.35, 7.38, 2.7, 0.58, "拒绝（False）", fs=9.0, fc=RED_FILL, ec=RED, bold=True)
    flow(ax, [(MX - 1.75, 7.66), (LX + 1.35, 7.66)], color=RED)
    ax.text(4.0, 7.86, "命中否定词", ha="center", va="center", fontsize=8.0, color=RED, zorder=6)
    # D2「是」→ 按拒绝处理，并入 R2→R3 的连线
    flow(ax, [(MX - 1.5, 5.92), (LX + 0.03, 5.92)], color=RED)
    ax.text(4.38, 6.38, "是：两次都听不懂\n→ 按拒绝处理", ha="center", va="center", fontsize=7.4,
            color=RED, zorder=6, linespacing=1.25)

    box(ax, LX - LW / 2, 6.12, LW, 0.84, "不调用任何写工具\n（预约、提醒、通知均不执行）", fs=8.2, fc=RED_FILL, ec=RED)
    flow(ax, [(LX, 7.38), (LX, 6.96)], color=RED)
    box(ax, LX - LW / 2, 4.88, LW, 0.86, "出事项卡并结束本次办理\n预约号「未预约」· 提醒「用户已取消」", fs=8.0, fc=RED_FILL, ec=RED)
    flow(ax, [(LX, 6.12), (LX, 5.74)], color=RED)
    box(ax, LX - LW / 2, 4.12, LW, 0.50, "TC-08：三类记录均为 0（BUG-005）", fs=7.4, fc="#f4f4f4", ec=GREY)

    # ---------- 右列：同意（True）→ 执行 → 幂等查重 → 成功 / 失败 ----------
    RX = 11.5
    box(ax, RX - 1.4, 7.38, 2.8, 0.58, "同意（True）", fs=9.0, fc=GREEN_FILL, ec=GREEN, bold=True)
    flow(ax, [(MX + 1.75, 7.66), (RX - 1.4, 7.66)], color=GREEN)
    ax.text(9.15, 7.86, "命中肯定词", ha="center", va="center", fontsize=8.0, color=GREEN, zorder=6)

    diamond(ax, RX, 6.16, 4.0, 1.42, "幂等查重\nAPPOINTMENTS 已有\n（user_id, slot_id）记录？", fs=8.0)
    flow(ax, [(RX, 7.38), (RX, 6.87)], color=GREEN)
    ax.text(RX + 0.14, 7.12, "appointment_book(user_id, slot_id)", ha="left", va="center",
            fontsize=7.6, color=INK, zorder=6)

    box(ax, RX - 1.7, 4.38, 3.4, 0.72, "追加一条预约记录 AP001\n_log() 追加 TRACE_LOG", fs=8.2, fc=GREEN_FILL, ec=GREEN)
    flow(ax, [(RX, 5.45), (RX, 5.10)], color=GREEN)
    ax.text(RX + 0.14, 5.27, "否：无重复", ha="left", va="center", fontsize=8.0, color=GREEN, zorder=6)

    diamond(ax, RX, 3.38, 2.5, 1.0, "写入成功？", fs=8.4)
    flow(ax, [(RX, 4.38), (RX, 3.88)], color=GREEN)

    # 成功（右下）
    SX = 11.55
    box(ax, SX - 1.75, 1.32, 3.5, 1.26,
        "成功：ok:true · appoint_id=AP001\ndup:false（新预约）\nsay(「约上了，预约号AP001」)\n→ 进入步骤 7（创建提醒，再次确认）",
        fs=7.4, fc=GREEN_FILL, ec=GREEN)
    flow(ax, [(RX, 2.88), (RX, 2.58)], color=GREEN)
    ax.text(RX + 0.14, 2.73, "是", ha="left", va="center", fontsize=8.4, color=GREEN, zorder=6)

    # 幂等命中（dup）：绕过写入，直接回原预约号
    flow(ax, [(RX + 2.0, 6.16), (14.1, 6.16), (14.1, 1.95), (SX + 1.75, 1.95)], color=GREEN, ls=(0, (6, 3)))
    ax.text(14.26, 4.05, "是：已约过 → 返回原预约号（dup=true）", ha="center", va="center", fontsize=7.8,
            color=GREEN, rotation=90, zorder=6)

    # 失败（左下）
    FX = 7.75
    box(ax, FX - 1.9, 1.32, 3.8, 1.26,
        "失败：ok:false（如 SLOT_TAKEN）\nsay(「预约没成功…要不要换一个时间？」)\n步骤置「失败」并结束\n（差距：未走 T17 重试 / T18 改方案）",
        fs=7.4, fc=RED_FILL, ec=RED)
    flow(ax, [(RX - 1.25, 3.38), (FX, 3.38), (FX, 2.58)], color=RED)
    ax.text(9.30, 3.56, "否：返回 ok:false", ha="center", va="center", fontsize=8.0, color=RED, zorder=6)

    # ---------- 图下注 ----------
    ax.text(0.3, 0.94,
            "读法：圆角框＝处理步骤，菱形＝判定；橙色＝判定与条件，绿色＝同意与成功，红色＝拒绝与失败，虚线＝幂等命中时跳过写入。",
            ha="left", va="center", fontsize=7.9, color=GREY, zorder=6)
    ax.text(0.3, 0.58,
            "判定词表（《接口约定》第三节）：否定 不可以 / 不确认 / 不行 / 不对 / 不用 / 不要 / 先不 / 不办 / 取消 / 算了 / 不了 / 不 / 别；"
            "肯定 确认 / 好 / 可以 / 行 / 对；先查否定、再查肯定，都不命中视为没听明白（None）。",
            ha="left", va="center", fontsize=7.9, color=GREY, zorder=6)
    ax.text(0.3, 0.22,
            "对应实现：agent.py 的 _do_confirm() 调 _judge_confirm()；tools.py 的 appointment_book() 按 (user_id, slot_id) 幂等。"
            "api.py 落地后在判定前另加 confirmation_id 校验（2.4.2），分支去向不变。",
            ha="left", va="center", fontsize=7.9, color=GREY, zorder=6)

    save(fig, "图2-4-关键模块程序逻辑图.png")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("22", "all"):
        fig22()
    if which in ("23", "all"):
        fig23()
    if which in ("24", "all"):
        fig24()
    if which in ("25", "all"):
        fig25()
