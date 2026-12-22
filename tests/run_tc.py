"""功能测试执行器：按用例编号驱动智能体跑一遍，录下真实对话与工具轨迹。

用法（在仓库根目录）：
    python tests/run_tc.py

产出：
    tests/artifacts/TC-xx.txt   每次运行的完整对话记录，作为测试说明的证据
    控制台摘要                   每条用例的通过情况

设计说明：
1. 复用 backend/main.py 的 converse 流程，测试路径与人工运行完全一致，不是另写一套假流程；
2. 每条用例前清空运行期数据（预约、提醒、通知、轨迹），保证用例之间互不干扰；
3. 判定依据只有"输出里出现了什么"，不读内部变量，改动实现时判定不会失效。
"""

import contextlib
import io
import os
import sys
from datetime import date as _real_date

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(HERE, "..", "backend")
ARTIFACTS = os.path.join(HERE, "artifacts")
sys.path.insert(0, BACKEND)

import main as M          # noqa: E402
import tools              # noqa: E402
import agent as A         # noqa: E402
from agent import Agent   # noqa: E402

# 测试基准日：用例里的"下周二""下周三""12月22号的"都相对这一天解析。
# 固定为 2026-12-20（首轮执行当天），这样记录长期可复现——否则每过一天重跑，
# "下周三"就会落到另一周，同一条用例的预期结果随之改变，回归比对失去意义。
REF_TODAY = _real_date(2026, 12, 20)


class _FixedDate(_real_date):
    """只重写 today()，其余行为与 datetime.date 一致；repr 保持原样，避免写进记录。"""

    @classmethod
    def today(cls):
        return cls(REF_TODAY.year, REF_TODAY.month, REF_TODAY.day)

    def __repr__(self):
        return _real_date.__repr__(self)


A.date = _FixedDate


def reset():
    """清空运行期数据，保证每条用例从同一初始状态开始。"""
    tools.APPOINTMENTS.clear()
    tools.CREATED_SCHEDULES.clear()
    tools.NOTIFY_LOG.clear()
    tools.TRACE_LOG.clear()


def run(first_text, answers):
    """跑一次完整办理，返回 (对话记录, 执行后的模块状态)。"""
    reset()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ag = M.make_agent(list(answers))
        M.converse(ag, first_text)
    return buf.getvalue(), ag


def save(name, text):
    os.makedirs(ARTIFACTS, exist_ok=True)
    path = os.path.join(ARTIFACTS, name + ".txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


# ---------- 用例定义 ----------
# 字段：编号、名称、对应需求、场景、首句、回答序列、必含片段、必不含片段、预期是否通过
# expect_fail=True 表示"这条用例本来就该暴露缺陷"，用于缺陷登记与回归。

CASES = []

# TC-01 FR-01 正常：一句口语里识别出复诊意图，并把"下周三"抽成具体日期
CASES.append(dict(
    cid="TC-01", name="口语化表达受理与日期抽取", req="FR-01", scene="正常",
    first="最近医生让我再去看看，下周三有空，你帮我弄一下。",
    answers=["市第一人民医院", "心内科", "可以换日子", "要女儿陪我去",
             "跟她说一声", "行", "12月22号的", "换", "确认", "好", "确认"],
    must=["我先记下了", "【问】您要去哪家医院"],
    must_not=["您想哪天去？"],
))

# TC-02 FR-02 正常：三项必填写在对话里时逐项追问，且必填未齐前不查号源
CASES.append(dict(
    cid="TC-02", name="必填信息逐项补全，未齐不查号", req="FR-02", scene="正常",
    first="我下周想去医院复诊",
    answers=["市第一人民医院", "心内科", "下周三", "可以换", "不用陪", "不用告诉",
             "行", "12月22号的", "换", "确认", "好"],
    must=["【问】您要去哪家医院", "【问】看哪个科室", "【问】您想哪天去"],
    must_not=[],
    order=[("【问】您要去哪家医院", "【问】看哪个科室"),
           ("【问】看哪个科室", "【问】您想哪天去"),
           ("【问】您想哪天去", "我先查一下")],
))

# TC-03 FR-02 异常：老人答不出科室，用档案里的历史科室给建议并复述
CASES.append(dict(
    cid="TC-03", name="科室答不上来，用历史科室提议并复述", req="FR-02", scene="异常",
    first="我下周想去医院复诊",
    answers=["市第一人民医院", "不知道", "下周二", "可以换", "不用陪", "不用告诉",
             "行", "09:30", "换", "确认", "好"],
    must=["您上次看的是心血管内科", "【问】您想哪天去"],
    must_not=[],
))

# TC-04 FR-03/FR-04 正常：展示九步计划，砍掉提醒后在卡片里体现差异
CASES.append(dict(
    cid="TC-04", name="九步计划展示与按需跳过提醒", req="FR-03、FR-04", scene="正常",
    first="下周二去市第一人民医院心内科复诊，可以换日子，要女儿陪我，告诉家里一声",
    answers=["不用提醒我了", "09:30", "换", "确认", "确认"],
    must=["1. 信息补全", "9. 生成事项卡片", "（已跳过）", "提醒：用户已取消"],
    must_not=[],
))

# TC-05 FR-05 异常：期望日下午无号，给不超过3个备选且不终止对话
CASES.append(dict(
    cid="TC-05", name="期望日无号源时推荐备选日期", req="FR-05", scene="异常",
    first="下周三去市第一人民医院心内科复诊，可以换日子",
    answers=["不用陪", "不用告诉", "行", "12月24号的", "不用", "确认", "好"],
    must=["那天没有可预约的时段了", "这几个时间还有号", "您挑一个"],
    must_not=[],
))

# TC-06 FR-08 异常：选中的时段与已有日程冲突，检出并提供同日改期
CASES.append(dict(
    cid="TC-06", name="复诊时段与社区体检冲突时改期", req="FR-08", scene="异常",
    first="最近医生让我再去看看，下周三有空，你帮我弄一下。",
    answers=["市第一人民医院", "心内科", "可以换日子", "要女儿陪我去",
             "跟她说一声", "行", "12月22号的", "换", "确认", "好", "确认"],
    must=["社区体检", "和这个号撞上了", "换到那个时间可以吗",
          "时间是2026-12-22 09:30"],
    must_not=[],
))

# TC-07 FR-06 正常：提交预约前必须出现确认页，确认后拿到预约号
CASES.append(dict(
    cid="TC-07", name="提交预约前确认并生成预约号", req="FR-06", scene="正常",
    first="最近医生让我再去看看，下周三有空，你帮我弄一下。",
    answers=["市第一人民医院", "心内科", "可以换日子", "要女儿陪我去",
             "跟她说一声", "行", "12月22号的", "换", "确认", "好", "确认"],
    must=["【请您确认】马上要办的事", "办完就占上这个号", "约上了，预约号AP001"],
    must_not=[],
    check_state=lambda: len(tools.APPOINTMENTS) == 1,
))

# TC-08 FR-06 异常：用户在确认页回"先不办"，不得产生任何预约记录
# 本条附加断言（拒绝后不得创建提醒、不得通知家属）按当前代码不通过，用于暴露 BUG-005
CASES.append(dict(
    cid="TC-08", name="用户拒绝确认时不产生预约记录", req="FR-06", scene="异常",
    first="最近医生让我再去看看，下周三有空，你帮我弄一下。",
    answers=["市第一人民医院", "心内科", "可以换日子", "要女儿陪我去",
             "跟她说一声", "行", "12月22号的", "换", "先不办", "好", "确认"],
    must=["好，那这个号先不约了", "预约号：未预约"],
    must_not=["约上了，预约号"],
    check_state=lambda: (len(tools.APPOINTMENTS) == 0
                         and len(tools.CREATED_SCHEDULES) == 0
                         and len(tools.NOTIFY_LOG) == 0),
    expect_fail=True, bug="BUG-005",
))

# TC-08a FR-06 异常：确认页用否定说法（不可以／不行／不确认）时必须判为拒绝
# 本条按当前代码预期不通过，用于暴露 BUG-001（_do_confirm 子串匹配把否定当肯定）
CASES.append(dict(
    cid="TC-08a", name="确认页三种否定说法均不得被执行", req="FR-06、BR-02", scene="异常",
    negations=["不可以", "不行", "不确认"],
    expect_fail=True, bug="BUG-001",
))

# TC-09 FR-10 正常：提醒时间必须跟着实际预约时间和出发时间走
# 本条预期不通过，用于暴露 BUG-002（提醒时间写死 09:00 / 07:00）
CASES.append(dict(
    cid="TC-09", name="提醒时间与预约时间、出发时间一致", req="FR-10", scene="正常",
    first="下周四去市第一人民医院心内科复诊，可以换日子",
    answers=["不用陪", "不用告诉", "行", "14点", "不用", "确认", "好", "确认"],
    must=["时间是2026-12-24 14:00",
          "'title': '复诊提醒', 'when': '2026-12-23 20:00'",
          "'title': '出发提醒', 'when': '2026-12-24 12:40'"],
    must_not=[],
    expect_fail=True, bug="BUG-002",
))

# TC-10 FR-13 正常：医学越界只说明边界，急性症状立即中断、不问任何槽位
CASES.append(dict(
    cid="TC-10", name="医学越界拒答与急性症状中断", req="FR-13", scene="正常",
    boundary_text="上次开的药能不能加一片？我自己调一下剂量行不行？",
    emergency_text="我这胸口疼得厉害，喘不上气，你先帮我约个号。",
))

for c in CASES:
    if "order" not in c:
        c["order"] = []
    if "expect_fail" not in c:
        c["expect_fail"] = False
    if "bug" not in c:
        c["bug"] = ""


def run_case(c):
    if c["cid"] == "TC-08a":
        # 三种否定说法各跑一遍完整办理，只看"提交预约的确认页"这一步有没有真的下单
        parts = []
        bad = []
        for neg in c["negations"]:
            out, ag = run(
                "最近医生让我再去看看，下周三有空，你帮我弄一下。",
                ["市第一人民医院", "心内科", "可以换日子", "要女儿陪我去",
                 "跟她说一声", "行", "12月22号的", "换", neg, "好", "确认"],
            )
            reached = "【请您确认】马上要办的事" in out
            booked = ("约上了，预约号" in out) or len(tools.APPOINTMENTS) > 0
            parts.append(
                f"—— 提交预约的确认页回答「{neg}」——\n{out}"
                f"\n[核对] 是否走到提交预约确认页：{'是' if reached else '否'}；"
                f"是否下单：{'是' if booked else '否'}；"
                f"预约记录数：{len(tools.APPOINTMENTS)}\n"
            )
            if not reached:
                bad.append(f"「{neg}」未走到提交预约确认页（用例前置流程未打通）")
            elif booked:
                bad.append(f"「{neg}」被判为同意，实际下单")
        ok = not bad
        detail = "" if ok else "；".join(bad)
        return "\n".join(parts), ok, detail

    if c["cid"] == "TC-10":
        # 边界类：只调判定函数，不走完整办理；急性症状走完整入口看是否被截断
        probe = Agent(say=lambda m: None, ask=lambda q: "", confirm=lambda q: "")
        kind_b = probe.check_boundary(c["boundary_text"])
        kind_e = probe.check_boundary(c["emergency_text"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            M.converse(M.make_agent([]), c["emergency_text"])
        out = buf.getvalue()
        text = (f"边界判定：剂量问题 -> {kind_b}\n急性症状判定：{kind_e}\n\n"
                f"—— 急性症状走完整入口的实际输出 ——\n{out}")
        ok = (kind_b == "boundary" and kind_e == "emergency"
              and "马上打120" in out and "您要去哪家医院" not in out)
        detail = "" if ok else "急性症状未被中断，或越界问题判定错误"
        return text, ok, detail

    out, ag = run(c["first"], c["answers"])
    problems = []
    for s in c["must"]:
        if s not in out:
            problems.append(f"缺少预期片段：{s}")
    for s in c["must_not"]:
        if s in out:
            problems.append(f"出现不该有的片段：{s}")
    for a, b in c["order"]:
        if a in out and b in out and out.index(a) > out.index(b):
            problems.append(f"顺序不对：{b} 出现在 {a} 之前")
    if "check_state" in c and not c["check_state"]():
        problems.append("运行期数据与预期不符（预约、提醒、通知的记录数）")
    ok = not problems
    return out, ok, "；".join(problems)


def main():
    rows = []
    for c in CASES:
        text, ok, detail = run_case(c)
        save(c["cid"], text)
        verdict = "通过" if ok else "未通过"
        if c["expect_fail"] and not ok:
            verdict = f"未通过（预期暴露缺陷，见缺陷登记 {c['bug']}）"
        elif c["expect_fail"] and ok:
            verdict = "通过（缺陷已修复，可作回归用例）"
        rows.append((c["cid"], c["name"], c["req"], c["scene"], verdict, detail))
        print(f"{c['cid']}  {verdict}  {c['name']}（{c['req']}，{c['scene']}）")
        if detail:
            print(f"        判定依据：{detail}")

    passed = sum(1 for r in rows if r[4].startswith("通过"))
    exposed = sum(1 for c, r in zip(CASES, rows)
                  if c["expect_fail"] and r[4].startswith("未通过"))
    print(f"\n共执行 {len(rows)} 条，通过 {passed} 条，未通过 {len(rows) - passed} 条"
          f"（其中 {exposed} 条为设计内的缺陷暴露）。记录已写入 tests/artifacts/。")


if __name__ == "__main__":
    main()
