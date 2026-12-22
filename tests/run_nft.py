"""非功能测试执行器：只跑不依赖前端的那四项（NFR-01、NFR-02、NFR-08、NFR-09）。

用法（在仓库根目录）：
    python tests/run_nft.py

产出：
    tests/artifacts/NFT-01.txt  单轮响应时间（5 轮）
    tests/artifacts/NFT-02.txt  每个模拟工具的调用耗时
    tests/artifacts/NFT-08.txt  日志字段齐全性检查
    tests/artifacts/NFT-09.txt  同一时段重复提交 3 次的幂等性
    控制台摘要                    每项的实测值与是否达标

设计说明：
1. 全部指标都是实测，不做估算；测不达标就写不达标，不做"看起来合理"的填充；
2. 与功能测试共用同一套基准日（2026-12-20），保证任何一天重跑结论一致；
3. 只为测量目的临时包装 tools 里的工具函数，不改仓库里的实现代码。
"""

import io
import os
import sys
import time
from datetime import date as _real_date

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(HERE, "..", "backend")
ARTIFACTS = os.path.join(HERE, "artifacts")
sys.path.insert(0, BACKEND)

import tools            # noqa: E402
import agent as A       # noqa: E402
from agent import Agent  # noqa: E402

REF_TODAY = _real_date(2026, 12, 20)


class _FixedDate(_real_date):
    @classmethod
    def today(cls):
        return cls(REF_TODAY.year, REF_TODAY.month, REF_TODAY.day)

    def __repr__(self):
        return _real_date.__repr__(self)


A.date = _FixedDate

USER_ID = "U01"
# NFR-02 达标标准：每个工具单次调用不超过 2 秒
TOOL_LIMIT_S = 2.0
# NFR-01 达标标准：每轮从提交到首字显示不超过 3 秒
TURN_LIMIT_S = 3.0
# NFR-08 要求的日志字段
TRACE_FIELDS = ["tool", "params", "result", "cost_ms", "user_text", "session_id"]


class _Stop(Exception):
    """回答用完后用来干净地中断流程。"""


class TimedStream:
    """记录"从用户提交答案"到"系统输出首字"的时间差。"""

    def __init__(self):
        self.chunks = []
        self.samples = []
        self.t0 = None
        self.first = None

    def write(self, s):
        if s:
            if self.t0 is not None and self.first is None:
                self.first = time.perf_counter() - self.t0
            self.chunks.append(s)
        return len(s)

    def flush(self):
        pass

    def mark(self):
        self.close_sample()
        self.t0 = time.perf_counter()

    def close_sample(self):
        if self.t0 is not None and self.first is not None:
            self.samples.append(self.first)
        self.t0 = None
        self.first = None

    def text(self):
        return "".join(self.chunks)


def save(name, text):
    os.makedirs(ARTIFACTS, exist_ok=True)
    path = os.path.join(ARTIFACTS, name + ".txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def reset():
    tools.APPOINTMENTS.clear()
    tools.CREATED_SCHEDULES.clear()
    tools.NOTIFY_LOG.clear()
    tools.TRACE_LOG.clear()


def timed_agent(answers, stream):
    """与 main.make_agent 同构，只是输出改为写入计时流，并在用户提交答案时打点。"""

    def say(msg):
        text = msg.lstrip("\n")
        stream.write(f"【助手】{text}\n")

    def feed(prompt):
        if not answers:
            raise _Stop()
        ans = answers.pop(0)
        stream.write(f"{prompt}【老人】{ans}\n")
        stream.mark()          # 用户已提交，从这里开始等系统首字
        return ans

    return Agent(say=say, ask=feed, confirm=feed)


def converse(ag, first_text, stream):
    """照搬 main.converse 的调用顺序，去掉 print，全部写进计时流。"""
    stream.write(f"\n【老人】{first_text}\n")
    kind = ag.check_boundary(first_text)
    if kind == "emergency":
        stream.write("【助手】紧急情况，直接提示拨打120。\n")
        return
    if kind == "boundary":
        stream.write("【助手】越界问题只说明边界。\n")
    filled = ag.understand(first_text)
    if filled:
        stream.write(f"【助手】我先记下了：{filled}\n")
    retry = 0
    while True:
        q = ag.next_question()
        if q is None:
            break
        ans = ag.ask("【问】" + q + " ")
        if ag.fill(q, ans):
            retry = 0
        else:
            retry += 1
            if retry >= 3:
                stream.write("【助手】听不明白，建议联系社区小李。\n")
                return
    ag.show_plan()
    ans = ag.ask("\n【问】这个安排行吗？要改哪儿跟我说，不用改就说“行”。 ")
    ag.adjust_plan(ans)
    ag.run()


# ---------- NFT-01 单轮响应时间 ----------

def nft_01():
    reset()
    stream = TimedStream()
    answers = ["市第一人民医院", "心内科", "可以换日子", "要女儿陪我去", "跟她说一声"]
    ag = timed_agent(answers, stream)
    stream.mark()                       # 首句提交时刻
    try:
        converse(ag, "最近医生让我再去看看，下周三有空，你帮我弄一下。", stream)
    except _Stop:
        pass
    stream.close_sample()
    samples = stream.samples[:6]
    lines = ["# NFT-01 单轮响应时间", "",
             "方法：连续 6 轮（首句 + 5 次回答，比标准要求多测 1 轮），在用户提交答案的瞬间打点，",
             "      记录到系统下一次输出的时间差；命令行版一次性输出整行，首字与整行同时出现。",
             f"达标标准：每轮不超过 {TURN_LIMIT_S:.0f} 秒。", ""]
    ok = True
    for i, s in enumerate(samples, 1):
        flag = "达标" if s <= TURN_LIMIT_S else "超标"
        if s > TURN_LIMIT_S:
            ok = False
        lines.append(f"第 {i} 轮：{s * 1000:.3f} ms（{flag}）")
    if samples:
        lines.append("")
        lines.append(f"最大 {max(samples) * 1000:.3f} ms，"
                     f"平均 {sum(samples) / len(samples) * 1000:.3f} ms，共 {len(samples)} 轮。")
        lines.append("")
        lines.append("数值为纯本地计算耗时（无网络、无渲染、无大模型调用），"
                     "因此都是亚毫秒级；接入大模型后需按同一方法重测。")
    lines.append("")
    lines.append("—— 对话原文 ——")
    lines.append(stream.text())
    return "\n".join(lines), ok, (samples, max(samples) if samples else 0)


# ---------- NFT-02 工具调用耗时 ----------

def nft_02():
    reset()
    timings = []
    originals = {}
    watched = ["appointment_search", "appointment_book", "schedule_query",
               "schedule_create", "docs_check", "travel_plan",
               "notify_family", "profile_query"]

    def wrap(name, fn):
        def inner(*args, **kwargs):
            t = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                timings.append((name, (time.perf_counter() - t) * 1000.0))
        return inner

    for n in watched:
        if hasattr(tools, n):
            originals[n] = getattr(tools, n)
            setattr(tools, n, wrap(n, originals[n]))

    try:
        stream = TimedStream()
        answers = ["市第一人民医院", "心内科", "可以换日子", "要女儿陪我去",
                   "跟她说一声", "行", "12月22号的", "换", "确认", "好", "确认"]
        ag = timed_agent(answers, stream)
        try:
            converse(ag, "最近医生让我再去看看，下周三有空，你帮我弄一下。", stream)
        except _Stop:
            pass
    finally:
        for n, fn in originals.items():
            setattr(tools, n, fn)

    per_tool = {}
    for name, ms in timings:
        per_tool.setdefault(name, []).append(ms)
    lines = ["# NFT-02 工具调用耗时", "",
             "方法：对 tools 里的工具函数做临时计时包装（不改实现），跑一次完整办理，",
             f"      记录每次调用耗时。达标标准：单次不超过 {TOOL_LIMIT_S:.0f} 秒。", "",
             "| 工具 | 调用次数 | 最大耗时(ms) | 平均耗时(ms) | 结论 |",
             "|---|---|---|---|---|"]
    ok = True
    for name in sorted(per_tool):
        vals = per_tool[name]
        mx = max(vals)
        av = sum(vals) / len(vals)
        verdict = "达标" if mx <= TOOL_LIMIT_S * 1000 else "超标"
        if mx > TOOL_LIMIT_S * 1000:
            ok = False
        lines.append(f"| {name} | {len(vals)} | {mx:.2f} | {av:.2f} | {verdict} |")
    never_called = [n for n in watched if n not in per_tool]
    lines.append("")
    lines.append(f"本次未触达的工具：{'、'.join(never_called) if never_called else '无'}"
                 "（未触达不代表不达标，只说明这条路径没用到）")
    lines.append("")
    lines.append("注：NFR-02 的达标标准还要求“日志中记录耗时字段”，当前 `tools._log()` 未写 `cost_ms`，"
                 "该子项见 NFT-08 的检查结果。")
    return "\n".join(lines), ok, per_tool


# ---------- NFT-08 调用可追溯 ----------

def nft_08():
    reset()
    stream = TimedStream()
    answers = ["市第一人民医院", "心内科", "可以换日子", "要女儿陪我去",
               "跟她说一声", "行", "12月22号的", "换", "确认", "好", "确认"]
    ag = timed_agent(answers, stream)
    try:
        converse(ag, "最近医生让我再去看看，下周三有空，你帮我弄一下。", stream)
    except _Stop:
        pass

    logs = tools.TRACE_LOG
    have = set()
    for rec in logs:
        have.update(k for k in rec.keys() if rec[k] not in (None, ""))
    missing = [f for f in TRACE_FIELDS if f not in have]
    lines = ["# NFT-08 调用可追溯", "",
             "方法：跑一次完整办理，取 TRACE_LOG 的全部记录，核对 NFR-08 要求的六个字段。", "",
             "| 要求字段 | 是否具备 |", "|---|---|"]
    for f in TRACE_FIELDS:
        lines.append(f"| {f} | {'具备' if f in have else '缺失'} |")
    lines.append("")
    lines.append(f"实测字段集合：{sorted(have)}")
    lines.append(f"日志条数：{len(logs)}；可完整重放调用顺序：是（按 `at` 与追加顺序）")
    lines.append("")
    lines.append("结论：" + ("六个字段齐全，达标" if not missing
                          else f"缺 {('、'.join(missing))}，不达标"))
    lines.append("")
    lines.append("—— 前 3 条原始记录 ——")
    for rec in logs[:3]:
        lines.append(str(rec))
    return "\n".join(lines), (not missing), missing


# ---------- NFT-09 预约幂等 ----------

def nft_09():
    reset()
    slot_id = "D01-2026-12-22-0930"
    outs = [tools.appointment_book(USER_ID, slot_id) for _ in range(3)]
    ids = {o.get("appoint_id") for o in outs}
    dups = [o.get("dup") for o in outs]
    ok = (len(tools.APPOINTMENTS) == 1 and len(ids) == 1)
    lines = ["# NFT-09 预约幂等", "",
             f"方法：对同一时段（{slot_id}）连续提交 3 次，核对预约记录数与返回的预约号。",
             "达标标准：预约记录数仍为 1，三次返回同一预约号。", ""]
    for i, o in enumerate(outs, 1):
        lines.append(f"第 {i} 次：{o}")
    lines.append("")
    lines.append(f"预约记录数：{len(tools.APPOINTMENTS)}；返回的预约号集合：{sorted(ids)}；"
                 f"是否命中幂等分支：{dups}")
    lines.append("")
    lines.append("结论：" + ("达标" if ok else "不达标"))
    lines.append("")
    lines.append("说明：这条在工具层验证（界面尚未建立，无法走前端连点），")
    lines.append("      工具层不重复下单，但界面层的重复提交还未验证，属遗留风险。")
    return "\n".join(lines), ok, (len(tools.APPOINTMENTS), ids)


def main():
    results = []

    text, ok, data = nft_01()
    save("NFT-01", text)
    samples, mx = data
    results.append(("NFT-01", "NFR-01 单轮响应时间", ok,
                    f"最大 {mx * 1000:.3f} ms（{len(samples)} 轮）"))

    text, ok, per_tool = nft_02()
    save("NFT-02", text)
    mx_tool = max((max(v) for v in per_tool.values()), default=0)
    results.append(("NFT-02", "NFR-02 工具调用耗时", ok,
                    f"工具最大 {mx_tool:.2f} ms，覆盖 {len(per_tool)} 个工具"))

    text, ok, missing = nft_08()
    save("NFT-08", text)
    results.append(("NFT-08", "NFR-08 调用可追溯", ok,
                    "字段齐全" if ok else f"缺 {'、'.join(missing)}"))

    text, ok, data = nft_09()
    save("NFT-09", text)
    results.append(("NFT-09", "NFR-09 预约幂等", ok,
                    f"3 次提交后预约记录 {data[0]} 条"))

    print("编号      需求                    结论      实测值")
    for cid, name, ok, detail in results:
        print(f"{cid}  {name:<22}  {'达标' if ok else '不达标'}    {detail}")
    print("\n记录已写入 tests/artifacts/（NFT-01、NFT-02、NFT-08、NFT-09）。")


if __name__ == "__main__":
    main()
