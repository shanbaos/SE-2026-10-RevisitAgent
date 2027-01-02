"""POST /api/chat 的会话核心：会话对象 + 九个会话状态机（T01～T20）+ 内存会话存储 + 标准库 HTTP 服务。

对应 docs/02 第 2.4 节与《状态与业务规则说明》第三节（GAP-02）。分三段落地：
- 第一段（12-29）：Session、九状态迁移与 T01～T20 记账、每轮先判边界
  （T02 紧急中断 / T19 整体取消 / 医学越界只答边界）、SessionStore（Q1 暂定内存字典）。
- 第二段（12-30，本文件现状）：标准库 http.server 的 POST /api/chat、422/404/409 错误码、
  card 十一字段、confirmation_id 与当前待确认项的绑定校验（过期/复用回 409）。
- 第三段（12-31）：联调验收（三轮保留信息、否定不写、过期 409、两会话不串话）。
- 未接：T21～T23（取消/改约）。文档称工具层 `appointment_cancel`/`appointment_change`
  已实现于 `feature/tools-change-cancel` 分支，但远端查无此分支，工具到位后再接。

为什么用工作线程：`Agent.run()` 是阻塞式的九步流程，`ask`/`confirm` 回调阻塞等输入。
为了不改写 Agent 的顺序流程、又能按 HTTP 的“一问一答”随时暂停和恢复，每个会话起一个
工作线程跑 Agent：回调把待答问题挂到 `Session.pending` 并阻塞在 `answers` 队列上；
请求线程投递回答后，等工作线程走到下一处挂起点或结束。紧急中断（T02）、整体取消（T19）、
确认环节改参数（T11）向队列投 `_CLOSED`，工作线程在挂起点抛 `_Closed` 展开退出，
不会继续执行任何写操作。

状态迁移自测（含 HTTP 冒烟）：python backend/api.py selftest
启动服务（POST http://127.0.0.1:8000/api/chat）：python backend/api.py serve [端口]
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import queue
import re
import threading
import time
from datetime import date
from urllib.parse import urlsplit

import agent as A
import tools

# ---------- 九个会话状态（《状态与业务规则说明》第二节） ----------

COLLECTING = "COLLECTING"
PLANNING = "PLANNING"
CHECKING = "CHECKING"
CONFIRMING = "CONFIRMING"
EXECUTING = "EXECUTING"
FAILED = "FAILED"
COMPLETED = "COMPLETED"
CANCELLED = "CANCELLED"
EMERGENCY = "EMERGENCY"
TERMINAL = (COMPLETED, CANCELLED, EMERGENCY)

EMERGENCY_REPLY = "您这个情况比较急，先别管预约了。请马上打120，或者让家里人立刻送您去最近的急诊。"
BOUNDARY_REPLY = "这个问题得由医生来判断，我不能替您看。不过复诊的事我可以帮您办。"

# 协议异常返回体（《接口约定》第四节、docs/02 2.4.4）：业务异常仍走 200，协议异常走 4xx
ERR_BAD_REQUEST = {"code": "BAD_REQUEST", "reply": "请求格式有误，请重新输入。"}
ERR_SESSION_NOT_FOUND = {"code": "SESSION_NOT_FOUND", "reply": "会话已结束，请重新开始。"}
ERR_STALE_CONFIRMATION = {"code": "STALE_CONFIRMATION", "reply": "计划已变化，请重新核对。"}

# 响应固定八字段（《接口约定》第二节）与事项卡片十一字段（docs/02 2.4.2，P7-5）
RESP_FIELDS = ("session_id", "state", "reply", "options", "need_confirmation",
               "confirmation_id", "plan", "card")
CARD_FIELDS = ("hospital", "dept", "appoint_date", "appoint_time", "appoint_id",
               "materials", "depart_time", "transport", "duration_min", "remind", "notify_status")

# 迁移表允许的来源状态（《状态与业务规则说明》v0.3 第三节 T01～T20）
_ANY_NONTERMINAL = object()
_TRANSITION_FROM = {
    "T01": {None},
    "T02": _ANY_NONTERMINAL,
    "T03": {COLLECTING},
    "T04": {COLLECTING},
    "T05": {PLANNING},
    "T06": {PLANNING},
    "T07": {CHECKING},
    "T08": {CHECKING},
    "T09": {CONFIRMING},
    "T10": {CONFIRMING},
    "T11": {CONFIRMING},
    "T12": {CONFIRMING},
    "T13": {EXECUTING},
    "T14": {EXECUTING, CONFIRMING},
    "T15": {EXECUTING},
    "T16": {EXECUTING},
    "T17": {FAILED},
    "T18": {FAILED},
    "T19": _ANY_NONTERMINAL,
    "T20": set(TERMINAL),
}

# Agent._do_confirm 的标题（agent.py 步骤 6～8）→ 操作标识，用区分 T09（单项拒绝）与 T10（拒绝提交预约）
_CONFIRM_OP = {"马上要办的事": "book", "要建两个提醒": "remind", "要发消息给家里人": "notify"}

# T19 整体取消：只认明确的“不办了/取消整个办理”，不能由“不想通知家属”推出来（硬约束 4）；
# 只在非确认页生效，确认页上的否定词按拒绝本项处理（见 Session.handle）
_CANCEL_WORDS = ("不办了", "不约了", "不做了", "不想办了", "不想约了", "不弄了",
                 "取消整个", "整个取消", "全都取消", "全部取消", "取消办理",
                 "取消这次", "取消本次", "取消预约")

# T11 确认环节改参数：只认明确的改期/改院说法，且排除“不用换/不改”这类否定
_CHANGE_AT_CONFIRM = ("换一个时间", "换个时间", "换时间", "改时间", "改个时间",
                      "换个日子", "换日子", "换一天", "改天", "换到", "改到",
                      "换医院", "换科室", "换个医院", "换个科室", "改日期", "换日期", "重新选")
_CHANGE_NEG = ("不用换", "不换", "不改", "不要换", "别换", "先不换", "不用改")


def _clean(text):
    """把 Agent.say 的一条文案整理成接口 reply 里的一行/多行文本。"""
    lines = [ln.strip() for ln in str(text).splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _clean_prompt(prompt):
    """ask 的提示语去掉交互层前缀“【问】”。"""
    p = str(prompt or "").strip()
    if p.startswith("【问】"):
        p = p[len("【问】"):].strip()
    return p


def _collect_options(prompt):
    """根据信息补全阶段的问题给出快捷选项（最多 3 个，按原文回传即可被 Agent.fill 识别）。"""
    if "医院" in prompt:
        return ["市第一人民医院", "协和医院"]
    if "科室" in prompt:
        return ["心血管内科", "内分泌科"]
    if "换个日子" in prompt:
        return ["可以换日子", "不能换"]
    if "陪" in prompt:
        return ["需要", "不用"]
    if "告诉" in prompt:
        return ["要告诉", "不用告诉"]
    return []


def _date_options(out):
    """从无号提示的“  2026-12-22：09:00（张医生）”里取出备选日期，转成“12月22号”。"""
    opts = []
    for msg in out:
        m = re.search(r"(\d{4}-\d{2}-\d{2})：", msg)
        if m:
            d = date.fromisoformat(m.group(1))
            opts.append(f"{d.month}月{d.day}号")
    return opts[:3]


def _is_cancel(text):
    t = (text or "").strip()
    return any(w in t for w in _CANCEL_WORDS)


def _is_change_at_confirm(text):
    t = (text or "").strip()
    if any(w in t for w in _CHANGE_NEG):
        return False
    return any(w in t for w in _CHANGE_AT_CONFIRM)


def _wants_change(text):
    """FAILED 状态下用户是否选择“改一个时间”（T18）。"""
    t = (text or "").strip()
    if any(w in t for w in ("不换", "不改", "不用换", "不用改", "再试", "重试", "再约", "试一次")):
        return False
    return any(w in t for w in ("换", "改", "另选", "别的", "别的时间"))


class _Closed(Exception):
    """会话在挂起点被终止（紧急中断/整体取消/确认环节改参数），工作线程就此展开。"""


_CLOSED = object()  # 放进回答队列的哨兵：唤醒阻塞的 ask/confirm 并抛 _Closed


class _ApiAgent(A.Agent):
    """Agent 上加一个记录点：记住当前确认的是哪一项操作（供状态机区分 T09/T10）。"""

    confirm_title = None

    def _do_confirm(self, title, lines):
        self.confirm_title = title
        return super()._do_confirm(title, lines)


class Session:
    """一次复诊办理会话：一个 Agent 实例 + 一个工作线程 + 当前状态与挂起问题。"""

    def __init__(self, sid):
        self.sid = sid
        self.state = None
        self.cond = threading.Condition()
        self.answers = queue.Queue()
        self.out = []               # 本轮已说、尚未随响应发出的文案
        self.pending = None         # 当前挂起的问题：{kind, prompt, options, op, confirmation_id}
        self.turn = 0               # 每挂起一次 +1，请求线程靠它判断“已走到下一处暂停”
        self.finished = False       # 工作线程已结束
        self.worker_exc = None
        self.transitions = []       # 迁移台账：[{t, from, to, note}]，T01～T20
        self.history = []           # 对话留痕：[{role, text}]
        self.plan_shown = False
        self._cid_seq = 0
        self._t20 = False
        self._thread = None
        self._last_user_text = ""   # 最近一条用户原话：换新工作线程时补设追踪上下文（NFR-08）
        self.agent = _ApiAgent(say=self._say, ask=self._ask, confirm=self._confirm)
        self.agent.session_id = self.sid

    # ---------- 状态迁移记账 ----------

    def _transition(self, tcode, target, note=""):
        """记一次迁移并按 T01～T20 校验来源状态；不合法的迁移直接报错，便于自测发现。"""
        with self.cond:
            src = self.state
            allowed = _TRANSITION_FROM[tcode]
            if allowed is _ANY_NONTERMINAL:
                if src in TERMINAL:
                    raise AssertionError(f"{tcode} 不能从终态 {src} 触发")
            elif src not in allowed:
                raise AssertionError(f"{tcode} 不允许从 {src} 迁移")
            self.transitions.append({"t": tcode, "from": src, "to": target, "note": note})
            self.state = target
            if tcode == "T04":
                self.plan_shown = True

    def _record(self, role, text):
        self.history.append({"role": role, "text": text})

    def codes(self):
        return [tr["t"] for tr in self.transitions]

    # ---------- 工作线程用的三个回调（由 Agent 调用，阻塞在挂起点） ----------

    def _say(self, msg):
        with self.cond:
            self.out.append(msg)

    def _ask(self, prompt):
        return self._wait_answer("ask", prompt)

    def _confirm(self, prompt):
        return self._wait_answer("confirm", prompt)

    def _wait_answer(self, kind, prompt, options=None):
        p = self._make_pending(kind, prompt, options)
        with self.cond:
            self.pending = p
            self.turn += 1
            self.cond.notify_all()
        ans = self.answers.get()
        if ans is _CLOSED:
            raise _Closed()
        tools.set_trace_context(session_id=self.sid, user_text=ans)
        return ans

    def _new_cid(self):
        self._cid_seq += 1
        return f"C{self._cid_seq:02d}"

    def _make_pending(self, kind, prompt, options=None):
        """在工作线程挂起时定下：状态迁移、快捷选项、confirmation_id。"""
        p = {"kind": kind, "prompt": prompt, "options": list(options or []),
             "op": None, "confirmation_id": None}
        if kind == "confirm":
            op = _CONFIRM_OP.get(self.agent.confirm_title, self.agent.confirm_title)
            p["op"] = op
            p["options"] = ["确认", "先不办"]
            if self.state == CHECKING:
                self._transition("T08", CONFIRMING, note="选定时段后给出确认页，生成 confirmation_id 绑定当前参数")
                p["confirmation_id"] = self._new_cid()
            elif self.state == EXECUTING:
                self._transition("T13", CONFIRMING, note="上一项写操作成功，仍有待确认项，生成下一个 confirmation_id")
                p["confirmation_id"] = self._new_cid()
            else:
                prev = self.pending
                if prev and prev.get("kind") == "confirm" and prev.get("op") == op and prev.get("confirmation_id"):
                    p["confirmation_id"] = prev["confirmation_id"]   # 同一项没听明白后重问，沿用标识
                else:
                    p["confirmation_id"] = self._new_cid()           # 上一项被拒后进入下一项（T09）
            return p
        if options is not None:
            return p
        if self.state == COLLECTING:
            p["options"] = _collect_options(prompt)
        elif self.state == PLANNING:
            p["options"] = ["行", "不用提醒", "不用告诉"]
        elif self.state == CHECKING:
            if "您选哪个" in prompt:
                p["options"] = [s["start"] for s in getattr(self.agent, "current_day_slots", [])[:3]]
            elif "您挑一个" in prompt:
                self._transition("T07", CHECKING, note="当天无号，给不超过 3 个备选日期")
                p["options"] = _date_options(self.out)
            elif "换" in prompt:
                self._transition("T07", CHECKING, note="与已有日程冲突，给同日改期或换日子的选择")
                p["options"] = ["换", "不用"]
        return p

    # ---------- 请求线程侧：等下一处暂停 ----------

    def _wait_turn(self, old_turn, timeout=15):
        """等工作线程走到下一处挂起点（turn 变化）或结束（finished）。"""
        deadline = time.time() + timeout
        with self.cond:
            while self.turn == old_turn and not self.finished:
                remain = deadline - time.time()
                if remain <= 0:
                    raise TimeoutError(f"会话 {self.sid} 等待工作线程超时")
                self.cond.wait(timeout=remain)

    # ---------- 对外两入口：start（T01）/ handle（每轮） ----------

    def start(self, first_text):
        """首条消息建立会话（T01）。紧急症状直接 T02，不建单、不预约。"""
        self._last_user_text = first_text
        self._transition("T01", COLLECTING, note="收到首条消息，建立会话；不生成计划")
        self._record("user", first_text)
        if self.agent.check_boundary(first_text) == "emergency":
            with self.cond:
                self.out.append(EMERGENCY_REPLY)
            self._transition("T02", EMERGENCY, note="首条消息即命中紧急识别，优先于一切：不执行任何写操作")
            with self.cond:
                self.pending = None
                self.finished = True
            return self._response()
        self._spawn(first_text, resume=False)
        self._wait_turn(0)
        return self._response()

    def handle(self, message, confirmation_id=None):
        """推进一轮：每轮先判紧急（T02），再判整体取消（T19，仅非确认页），最后交给当前挂起的问题。

        返回固定八字段的响应字典（《接口约定》第二节）。
        确认页上（CONFIRMING 且挂起的是确认项）的否定说法一律按“拒绝本项”处理（提交预约→T10 出卡，
        其余→T09 跳过），不触发 T19：确认页只回答“做不做这一项”，整体取消请在非确认页说。口径与
        `Agent._do_confirm` 一致（12-30 定 T10 口径后的补充，A 评审 01-02 提出、B 定为方案一）。
        confirmation_id 与当前待确认项绑定：回传的标识不等于当前挂起确认页的标识
        （已用过、参数改了作废、乱填），抛 StaleConfirmation（HTTP 层回 409）。
        未带标识（None）时照常判定，兼容命令行/自测直接调用。
        """
        if self.state in TERMINAL:
            raise SessionNotFound(self.sid)
        message = (message or "").strip()
        self._last_user_text = message
        kind = self.agent.check_boundary(message)
        if kind == "emergency":
            self._record("user", message)
            return self._interrupt("T02")
        with self.cond:
            pending = self.pending
            state = self.state
        at_confirm = (state == CONFIRMING and pending is not None and pending.get("kind") == "confirm")
        if _is_cancel(message) and not at_confirm:
            self._record("user", message)
            return self._interrupt("T19")
        if confirmation_id is not None:
            current = (pending.get("confirmation_id")
                       if pending and pending.get("kind") == "confirm" and state == CONFIRMING else None)
            if confirmation_id != current:
                raise StaleConfirmation(confirmation_id)
        if kind == "boundary":
            # 医学越界提问：只说明边界，不把它当作对当前问题的回答；把待答问题再复述一遍
            self._record("user", message)
            reply = BOUNDARY_REPLY
            if pending and pending.get("prompt"):
                reply += "\n" + _clean_prompt(pending["prompt"])
            return self._response(reply_override=reply,
                                  options_override=list(pending.get("options", [])) if pending else [])
        self._record("user", message)
        if pending is None:
            return self._response()
        # ---- 确认节点的判定与迁移记账（判定函数与 Agent._do_confirm 完全一致） ----
        if state == CONFIRMING and pending["kind"] == "confirm":
            op = pending.get("op")
            if op == "book" and _is_change_at_confirm(message):
                return self._replan()
            verdict = A._judge_confirm(message)
            if verdict is None:
                pending["unheard"] = pending.get("unheard", 0) + 1
                if pending["unheard"] >= 2:
                    verdict = False     # 连续两次没听明白，按拒绝处理（同 Agent._do_confirm）
            if verdict is True:
                self._transition("T12", EXECUTING, note=f"明确同意“{op}”：一次只执行这一项写操作")
            elif verdict is False:
                if op == "book":
                    self._transition("T10", COMPLETED,
                                     note="按《状态与业务规则说明》v0.4：拒绝提交预约 → 不建预约，"
                                          "提醒/通知置已跳过，直接出卡结束（不回 PLANNING）")
                else:
                    self._transition("T09", CONFIRMING, note=f"拒绝的是“{op}”，跳过该项，继续下一项")
        with self.cond:
            old_turn = self.turn
        self.answers.put(message)
        self._wait_turn(old_turn)
        with self.cond:
            new_state = self.state
            new_pending = self.pending
            done = self.finished
        if state == COLLECTING and new_state == COLLECTING and new_pending is not None and not done:
            self._transition("T03", COLLECTING, note="必填项仍缺，只问一个问题，不查号源")
        return self._response()

    # ---------- 中断：T02 / T19 / T11 ----------

    def _interrupt(self, tcode):
        """紧急中断或整体取消：挂起的确认作废，工作线程展开退出，不再进入下一次写操作。

        只在挂起点生效：若工作线程已进入某个工具函数内部，该次写操作仍会完成（2.2.3 已记的已知限制）。
        """
        with self.cond:
            if self.state in TERMINAL:
                return self._response()
            self.out = []
            self.pending = None
        if tcode == "T02":
            self._transition("T02", EMERGENCY, note="命中紧急识别：优先于一切待确认项，不执行写操作，挂起确认作废")
            reply = EMERGENCY_REPLY
        else:
            self._transition("T19", CANCELLED, note="用户明确表示不办了：停止后续操作；已成功的不回滚，告知已办事项")
            reply = self._cancel_reply()
        if self._thread is not None and self._thread.is_alive():
            self.answers.put(_CLOSED)
            self._thread.join(timeout=2)
        with self.cond:
            self.out = []
        return self._response(reply_override=reply)

    def _cancel_reply(self):
        ag = self.agent
        done = []
        if ag.result.get("appoint_id"):
            done.append(f"预约（预约号{ag.result['appoint_id']}）")
        if ag.step_status.get("创建提醒（需确认）") == "已完成":
            done.append("提醒")
        if ag.step_status.get("通知家属（需确认）") == "已完成":
            done.append("给家属的通知")
        if done:
            return "好的，那这次就不办了。已经办好的" + "、".join(done) + "不会自动撤销，需要的话您再告诉我。"
        return "好的，那这次就不办了，您想好了再叫我。"

    def _replan(self):
        """T11：确认环节要求改参数。旧 confirmation_id 作废，回 PLANNING，重新确认后重走 CHECKING。"""
        self._transition("T11", PLANNING, note="确认环节要求改参数：旧 confirmation_id 作废，回 PLANNING，须重新走 CHECKING")
        with self.cond:
            old_turn = self.turn
            self.out = []
            self.pending = None
        if self._thread is not None and self._thread.is_alive():
            self.answers.put(_CLOSED)
            self._thread.join(timeout=2)
        with self.cond:
            self.finished = False
        self._invalidate_after_change(self.agent)
        self._spawn(None, resume=True)      # 新线程从计划环节继续：T06 → CHECKING → 重跑九步
        self._wait_turn(old_turn)
        return self._response()

    # ---------- 响应构造 ----------

    def _response(self, reply_override=None, options_override=None):
        with self.cond:
            texts = self.out
            self.out = []
            pending = self.pending
            state = self.state
            if state in TERMINAL and not self._t20:
                self._t20 = True
                self.transitions.append({"t": "T20", "from": state, "to": state,
                                         "note": "会话结束（终态）；后续修改须重新发起并重新确认"})
            plan = self._plan_view(state)
        if reply_override is not None:
            reply = reply_override
        else:
            parts = [x for x in (_clean(t) for t in texts) if x]
            if pending and pending.get("prompt"):
                parts.append(_clean_prompt(pending["prompt"]))
            reply = "\n".join(parts)
        options = (list(options_override) if options_override is not None
                   else (list(pending.get("options", [])) if pending else []))
        need_conf = (state == CONFIRMING and pending is not None and pending.get("kind") == "confirm")
        resp = {
            "session_id": self.sid,
            "state": state,
            "reply": reply,
            "options": options,
            "need_confirmation": need_conf,
            "confirmation_id": pending.get("confirmation_id") if need_conf else None,
            "plan": plan,
            "card": self._card_view(),
        }
        self._record("assistant", reply)
        return resp

    def _plan_view(self, state):
        if not self.plan_shown:
            return []
        return [{"name": name, "status": status} for name, status in self.agent.step_status.items()]

    def _card_view(self):
        """每轮全量返回事项卡片（十一字段，docs/02 2.4.2）；尚未走到“生成事项卡片”时为 None。"""
        ag = self.agent
        if ag.step_status.get("生成事项卡片") != "已完成":
            return None
        r = ag.result
        return {
            "hospital": tools.HOSPITALS[ag.slots["hospital_id"]]["name"],
            "dept": tools.DEPTS[ag.slots["dept_id"]]["name"],
            "appoint_date": r.get("appoint_date"),
            "appoint_time": r.get("appoint_time"),
            "appoint_id": r.get("appoint_id"),
            "materials": list(r.get("materials", [])),
            "depart_time": r.get("depart_time"),
            "transport": r.get("transport"),
            "duration_min": r.get("duration_min"),
            "remind": r.get("remind"),
            "notify_status": r.get("notify_status"),
        }

    # ---------- 工作线程 ----------

    def _spawn(self, first_text, resume):
        self._thread = threading.Thread(target=self._run_worker, args=(first_text, resume), daemon=True)
        self._thread.start()

    def _run_worker(self, first_text, resume):
        ag = self.agent
        tools.set_trace_context(session_id=self.sid, user_text=self._last_user_text)
        try:
            if resume:
                self._plan_loop(ag)
            else:
                if ag.check_boundary(first_text) == "boundary":
                    ag.say(BOUNDARY_REPLY)
                filled = ag.understand(first_text)
                if filled:
                    ag.say(f"我先记下了：{ag.describe_slots(filled)}。")
                self._collect_loop(ag)
                self._transition("T04", PLANNING, note="医院、科室、期望日期、可否换日子等槽位齐全，展示九步计划")
                self._plan_loop(ag)
            self._execute_loop(ag)
        except _Closed:
            return
        except Exception as e:      # 兜底：线程异常也要落到确定状态，避免会话悬空
            self.worker_exc = e
            if self.state not in TERMINAL:
                try:
                    if self.state == EXECUTING:
                        self._transition("T16", FAILED, note=f"工作线程异常：{type(e).__name__}: {e}")
                    else:
                        self._transition("T19", CANCELLED, note=f"工作线程异常：{type(e).__name__}: {e}")
                except AssertionError:
                    pass
            with self.cond:
                self.out.append("办理过程出了点问题，这次先停在这里，您重新发起一次试试。")
        finally:
            with self.cond:
                self.pending = None
                self.finished = True
                self.cond.notify_all()

    def _collect_loop(self, ag):
        """信息补全：一次只问一个问题，必填项未齐不查号源（T03）。"""
        retry = 0
        while True:
            q = ag.next_question()
            if q is None:
                return
            ans = ag.ask("【问】" + q + " ")
            if ag.fill(q, ans):
                retry = 0
            else:
                retry += 1
                if retry >= 3:
                    ag.say("这个我实在没听明白，要不您给社区的小李打个电话，让她帮您弄？")
                    self._transition("T19", CANCELLED, note="连续三次没听明白，转人工，终止本次办理")
                    raise _Closed()

    def _plan_loop(self, ag):
        """计划展示与调整：改动 → T05 留 PLANNING；接受 → T06 进 CHECKING。"""
        ag.show_plan()
        while True:
            ans = ag.ask("\n【问】这个安排行吗？要改哪儿跟我说，不用改就说“行”。 ")
            if ag.adjust_plan(ans):
                self._transition("T05", PLANNING, note="用户要求改计划：按要求标记跳过项，留在 PLANNING")
                continue
            if _looks_like_unsupported_change(ans):
                ag.say("现在能改的是：要不要提醒、要不要告诉女儿。"
                       "您说“不用提醒”或“不用告诉”就行；不改就说“行”。")
                self._transition("T05", PLANNING, note="用户要求改计划但未识别出支持的改动项，留在 PLANNING")
                continue
            self._transition("T06", CHECKING, note="接受计划且未改动，开始查号源（只读）")
            return

    def _execute_loop(self, ag):
        """CHECKING → CONFIRMING → EXECUTING → …；明确失败按 T15～T18 处理。"""
        retried = False
        while True:
            uncertain = False
            try:
                ag.run()
            except _Closed:             # 会话在挂起点被终止（T02/T11/T19）：直接上抛，不算写操作异常
                raise
            except Exception as e:      # 写操作抛异常：无法判定是否已写入 → T16，禁止自动重试
                self.worker_exc = e
                uncertain = True
                self._transition("T16", FAILED, note=f"提交结果不明（{type(e).__name__}），禁止自动重试，先查证")
            else:
                st = ag.step_status
                if st.get("生成事项卡片") == "已完成":
                    if self.state in (EXECUTING, CONFIRMING):
                        self._transition("T14", COMPLETED, note="全部必需操作已完成或已跳过，输出事项卡片")
                    return
                if st.get("提交预约（需确认）") != "失败":
                    if self.state not in TERMINAL:
                        self._transition("T19", CANCELLED, note="未选定时段或备选不可用，流程终止（未产生任何写入）")
                    return
                self._transition("T15", FAILED, note="预约工具明确返回失败：该项置失败，不建提醒、不通知家属")
            # ---------- FAILED：先查证（仅 T16）→ 重试（T17，一次）/ 改方案（T18） ----------
            while True:
                if uncertain:
                    ans = self._wait_answer(
                        "ask",
                        "刚才提交预约时出了点问题，结果还不确定，先别重复提交。要不要我帮您查一下有没有约上？",
                        options=["帮我查一下", "先不办了"])
                    if not any(w in ans for w in ("查", "看", "核对")):
                        ag.say("好的，那先别重复提交。您要是想查一下，就说“帮我查一下”。")
                        continue
                    booked = next((a for a in tools.APPOINTMENTS
                                   if a.get("slot_id") == ag.result.get("slot_id")
                                   and a.get("user_id") == A.USER_ID), None)
                    if not booked:
                        ag.say("我查了预约记录，没有这一条，没约上，您可以放心。")
                        uncertain = False
                        continue
                    ag.say(f"查到了，这一条已经约上了，预约号{booked['appoint_id']}。")
                    ag.result["appoint_id"] = booked["appoint_id"]
                    ag.step_status["提交预约（需确认）"] = "已完成"
                    self._transition("T17", EXECUTING, note="T16 查证确认已写入：恢复执行后续步骤（未重复提交）")
                    ag._after_booking(self._chosen(ag))
                    self._finish_after_booking()
                    return
                if retried:
                    prompt = "刚才重试过一次还是没成功。您想换一个时间，还是先不办了？"
                    opts = ["换一个时间", "先不办了"]
                else:
                    prompt = "您想怎么办？可以回“再试一次”，也可以回“换一个时间”，不想约了就回“先不办了”。"
                    opts = ["再试一次", "换一个时间", "先不办了"]
                ans = self._wait_answer("ask", prompt, options=opts)
                if not retried and any(w in ans for w in ("再试", "重试", "再约", "试一次")):
                    retried = True
                    self._transition("T17", EXECUTING, note="明确失败且用户选择重试：只重试一次")
                    br = tools.appointment_book(A.USER_ID, ag.result.get("slot_id"))
                    if br.get("ok"):
                        ag.result["appoint_id"] = br["appoint_id"]
                        ag.say(f"约上了，预约号{br['appoint_id']}。")
                        ag.step_status["提交预约（需确认）"] = "已完成"
                        ag._after_booking(self._chosen(ag))
                        self._finish_after_booking()
                        return
                    ag.say(f"又没成功（{br.get('msg', '预约失败')}）。")
                    ag.step_status["提交预约（需确认）"] = "失败"
                    self._transition("T15", FAILED, note="重试仍失败：降级说明，改为可换时间或停止")
                    continue
                if _wants_change(ans):
                    self._transition("T18", PLANNING, note="失败后用户选择改方案：作废失效项，回 PLANNING 重新确认")
                    self._invalidate_after_change(ag)
                    retried = False
                    self._plan_loop(ag)     # 以 T06 → CHECKING 结束，随后外层循环重跑 ag.run()
                    break
                ag.say("没听明白。您可以回“再试一次”、“换一个时间”，或者“先不办了”。")

    def _finish_after_booking(self):
        """重试/查证成功后走完步骤 7～9，按状态记 T14。"""
        if self.state in (EXECUTING, CONFIRMING):
            self._transition("T14", COMPLETED, note="全部必需操作已完成或已跳过，输出事项卡片")

    @staticmethod
    def _chosen(ag):
        return {"date": ag.result["appoint_date"], "start": ag.result["appoint_time"],
                "slot_id": ag.result["slot_id"]}

    @staticmethod
    def _invalidate_after_change(ag):
        """改方案/改参数的失效规则（《状态与业务规则说明》第六节）：已选时段、冲突结果、出发时间等全部作废。"""
        for k in ("appoint_id", "appoint_date", "appoint_time", "slot_id", "materials",
                  "depart_time", "transport", "duration_min", "remind", "notify_status"):
            ag.result.pop(k, None)
        for s in A.Agent.STEPS[1:]:
            ag.step_status[s] = "待执行"
        ag.current_day_slots = []

    def close(self):
        """丢弃会话时唤醒可能挂起的工作线程（不改变已定状态）。"""
        if self._thread is not None and self._thread.is_alive():
            self.answers.put(_CLOSED)
            self._thread.join(timeout=2)


def _looks_like_unsupported_change(ans):
    """计划确认环节：用户表达了要改，但不是 adjust_plan 能识别的两种改动（提醒/通知）。"""
    a = (ans or "").strip()
    if any(w in a for w in ("不用改", "不改", "没什么改", "没什么要改", "没要改")):
        return False
    return any(w in a for w in ("改", "换", "不要提醒", "不要告诉", "别提醒", "别通知", "别告诉"))


# ---------- 内存会话存储（《接口约定》Q1 暂定内存字典） ----------

class SessionNotFound(LookupError):
    """会话不存在、已过期或已结束（HTTP 层映射为 404 SESSION_NOT_FOUND）。"""


class StaleConfirmation(LookupError):
    """confirmation_id 与当前待确认项不匹配：已用过、改参数后作废或乱填（HTTP 层映射为 409）。"""


class SessionStore:
    """线程安全的内存会话表：sid → (Session, 最后活跃时间)；终态或超时即不可再用。"""

    def __init__(self, ttl_seconds=1800):
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._sessions = {}
        self._seq = 0

    def create(self):
        dead = []
        with self._lock:
            now = time.time()
            for sid in [k for k, (s, at) in self._sessions.items()
                        if s.state in TERMINAL or now - at > self.ttl_seconds]:
                dead.append(self._sessions.pop(sid)[0])
            self._seq += 1
            sid = f"S{self._seq:03d}"
            s = Session(sid)
            self._sessions[sid] = (s, now)
        for d in dead:
            d.close()
        return s

    def get(self, sid):
        with self._lock:
            item = self._sessions.get(sid)
            if item is None:
                return None
            s, at = item
            if s.state in TERMINAL or time.time() - at > self.ttl_seconds:
                self._sessions.pop(sid, None)
                s.close()
                return None
            self._sessions[sid] = (s, time.time())      # 活跃时间顺延（空闲超时才过期）
            return s

    def remove(self, sid):
        with self._lock:
            item = self._sessions.pop(sid, None)
        return item[0] if item else None


STORE = SessionStore()


def chat(session_id, message, confirmation_id=None):
    """POST /api/chat 的核心入口：session_id 为 None 表示新会话。

    参数不合法抛 ValueError（HTTP 422 BAD_REQUEST）；会话不存在/已结束抛 SessionNotFound（404）；
    confirmation_id 过期或复用抛 StaleConfirmation（409）。业务失败（无号、冲突、工具失败）
    不抛异常，照常返回 200 与 state/reply。
    """
    if not isinstance(message, str) or not message.strip():
        raise ValueError("message 必须是非空字符串")
    if session_id is not None and (not isinstance(session_id, str) or not session_id.strip()):
        raise ValueError("session_id 必须是 null 或非空字符串")
    if confirmation_id is not None and (not isinstance(confirmation_id, str) or not confirmation_id.strip()):
        raise ValueError("confirmation_id 必须是 null 或非空字符串")
    if session_id is None and confirmation_id is not None:
        raise ValueError("首轮请求不应带 confirmation_id")
    if session_id is None:
        s = STORE.create()
        resp = s.start(message.strip())
    else:
        s = STORE.get(session_id.strip())
        if s is None:
            raise SessionNotFound(session_id)
        resp = s.handle(message.strip(), confirmation_id=confirmation_id.strip() if confirmation_id else None)
    if resp["state"] in TERMINAL:
        STORE.remove(s.sid)     # T20：终态会话即结束，后续请求按 404 处理，须重新发起
    return resp


# ---------- HTTP 层：标准库 http.server，POST /api/chat（《接口约定》第二、四节） ----------

def _parse_request(raw):
    """请求体 → (session_id, message, confirmation_id)；不合约定即 ValueError（→ 422）。"""
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("请求体不是 UTF-8 JSON")
    if not isinstance(body, dict):
        raise ValueError("请求体必须是 JSON 对象")
    return body.get("session_id"), body.get("message"), body.get("confirmation_id")


class ChatHandler(BaseHTTPRequestHandler):
    """POST /api/chat：200 返回会话八字段响应；422/404/409 返回 {code, reply}。"""

    def _send(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if urlsplit(self.path).path.rstrip("/") != "/api/chat":
            return self._send(404, {"code": "NOT_FOUND", "reply": "接口不存在。"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length <= 0 or length > 65536:
            return self._send(422, ERR_BAD_REQUEST)
        try:
            sid, message, cid = _parse_request(self.rfile.read(length))
            resp = chat(sid, message, cid)
        except ValueError:
            return self._send(422, ERR_BAD_REQUEST)
        except SessionNotFound:
            return self._send(404, ERR_SESSION_NOT_FOUND)
        except StaleConfirmation:
            return self._send(409, ERR_STALE_CONFIRMATION)
        except Exception:       # noqa: BLE001 —— 兜底，避免工作线程/逻辑异常让连接直接断掉
            return self._send(500, {"code": "INTERNAL_ERROR", "reply": "服务出了点问题，请稍后再试。"})
        return self._send(200, resp)


def _make_server(host="127.0.0.1", port=8000):
    return ThreadingHTTPServer((host, port), ChatHandler)


def _post_json(url, payload):
    """自测/冒烟用：POST 一段 JSON（或原始字节），返回 (HTTP 状态码, 响应字典)。"""
    import urllib.error
    import urllib.request
    data = payload if isinstance(payload, (bytes, bytearray)) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=bytes(data), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def serve(port=8000, host="127.0.0.1"):
    """启动 HTTP 服务：POST http://<host>:<port>/api/chat（单进程多线程，会话存内存）。"""
    srv = _make_server(host, port)
    print(f"POST http://{host}:{port}/api/chat （Ctrl+C 停止）")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


# ---------- 状态迁移自测（T01～T20 主路径） ----------

def _selftest():
    """固定基准日 2026-12-20，把 T01～T20 主路径各走一遍并核对状态、选项与写操作次数。

    运行：python backend/api.py selftest
    """
    import traceback
    from datetime import date as _d

    real_date = A.date
    ref = _d(2026, 12, 20)

    class _Fixed(_d):
        @classmethod
        def today(cls):
            return cls(ref.year, ref.month, ref.day)

    A.date = _Fixed
    seen = {}
    checks = []

    def reset():
        tools.APPOINTMENTS.clear()
        tools.CREATED_SCHEDULES.clear()
        tools.NOTIFY_LOG.clear()
        tools.TRACE_LOG.clear()

    def finish(s):
        for tr in s.transitions:
            seen.setdefault(tr["t"], tr)
        STORE.remove(s.sid)
        s.close()

    def expect(cond, msg):
        if not cond:
            raise AssertionError(msg)

    def go_book_confirm():
        """走到“提交预约”确认页（T08）：下周二 12-22，选 09:30（无冲突）。"""
        reset()
        s = STORE.create()
        r = s.start("下周二去市第一人民医院心内科复诊，可以换日子")
        expect(r["state"] == COLLECTING, f"首轮应在 COLLECTING，实际 {r['state']}")
        for ans in ("不用陪", "不用告诉"):
            r = s.handle(ans)
        expect(r["state"] == PLANNING, f"槽位齐后应进 PLANNING，实际 {r['state']}")
        r = s.handle("行")
        expect(r["state"] == CHECKING and r["options"] == ["09:00", "09:30"],
               f"接受计划后应进 CHECKING 并给出时段，实际 {r['state']} {r['options']}")
        r = s.handle("09:30")
        expect(r["state"] == CONFIRMING and r["need_confirmation"] and r["confirmation_id"] == "C01",
               f"选定时段后应进 CONFIRMING 并给 confirmation_id，实际 {r['state']} {r['confirmation_id']}")
        return s, r

    def sc_full():
        """T01/T03/T04/T06/T07/T08/T12/T13/T14/T20：无号 → 备选 → 冲突改期 → 三项确认 → 出卡。"""
        reset()
        s = STORE.create()
        r = s.start("最近医生让我再去看看，下周三有空，你帮我弄一下。")
        expect(r["state"] == COLLECTING and r["options"] == ["市第一人民医院", "协和医院"], f"T01 首轮不对：{r['state']} {r['options']}")
        expect("我先记下了" in r["reply"] and r["plan"] == [], "首轮应复述已识别信息，且尚未生成计划")
        r = s.handle("市第一人民医院")
        expect(r["state"] == COLLECTING and r["options"] == ["心血管内科", "内分泌科"], f"问科室不对：{r['state']} {r['options']}")
        r = s.handle("心内科")
        expect(r["state"] == COLLECTING and "换个日子" in r["reply"] and r["options"] == ["可以换日子", "不能换"], f"问可否换日子不对：{r['options']}")
        r = s.handle("可以换日子")
        expect(r["state"] == COLLECTING and r["options"] == ["需要", "不用"], f"问陪同不对：{r['options']}")
        r = s.handle("要女儿陪我去")
        expect(r["state"] == COLLECTING and r["options"] == ["要告诉", "不用告诉"], f"问通知不对：{r['options']}")
        r = s.handle("跟她说一声")
        expect(r["state"] == PLANNING and len(r["plan"]) == 9, f"T04 后应在 PLANNING 并给出九步计划：{r['state']} {len(r['plan'])}")
        expect(all(p["status"] == "待执行" for p in r["plan"]), "计划刚生成时九步都应为待执行")
        expect(r["options"] == ["行", "不用提醒", "不用告诉"], f"计划确认选项不对：{r['options']}")
        r = s.handle("行")
        expect(r["state"] == CHECKING and r["options"] == ["12月22号", "12月24号", "12月25号"], f"T07 无号备选不对：{r['state']} {r['options']}")
        r = s.handle("12月22号的")
        expect(r["state"] == CHECKING and r["options"] == ["换", "不用"] and "社区体检" in r["reply"], f"T07 冲突改期不对：{r['state']} {r['options']}")
        r = s.handle("换")
        expect(r["state"] == CONFIRMING and r["need_confirmation"] and r["confirmation_id"] == "C01", f"T08 不对：{r['state']} {r['confirmation_id']}")
        expect("【请您确认】马上要办的事" in r["reply"] and r["options"] == ["确认", "先不办"], f"确认页不对：{r['reply'][:80]}")
        r = s.handle("确认")
        expect(r["state"] == CONFIRMING and r["confirmation_id"] == "C02" and "要建两个提醒" in r["reply"], f"T12→T13 提醒确认不对：{r['state']} {r['confirmation_id']}")
        expect(any(p["name"] == "提交预约（需确认）" and p["status"] == "已完成" for p in r["plan"]), "提交预约步骤应为已完成")
        r = s.handle("好")
        expect(r["state"] == CONFIRMING and r["confirmation_id"] == "C03" and "要发消息给家里人" in r["reply"], f"T12→T13 通知确认不对：{r['state']} {r['confirmation_id']}")
        r = s.handle("确认")
        expect(r["state"] == COMPLETED, f"T14 应在 COMPLETED，实际 {r['state']}")
        expect("复 诊 事 项 卡 片" in r["reply"] and "预约号：AP001" in r["reply"], "卡片未输出")
        card = r["card"]
        expect(card is not None and set(card) == set(CARD_FIELDS), f"完成后 card 应含十一字段：{card}")
        expect(card["hospital"] == "市第一人民医院" and card["dept"] == "心血管内科", f"卡片医院/科室不对：{card}")
        expect(card["appoint_date"] == "2026-12-22" and card["appoint_time"] == "09:30" and card["appoint_id"] == "AP001", f"卡片预约信息不对：{card}")
        expect(bool(card["materials"]) and bool(card["depart_time"]) and card["transport"] == "公交" and isinstance(card["duration_min"], int), f"卡片材料/出行字段不对：{card}")
        expect(card["remind"] == "已创建" and card["notify_status"] == "已发送", f"卡片提醒/通知字段不对：{card}")
        expect(len(tools.APPOINTMENTS) == 1 and len(tools.CREATED_SCHEDULES) == 2 and len(tools.NOTIFY_LOG) == 1, "三项写操作次数不对")
        expect(any(tr["t"] == "T20" for tr in s.transitions), "终态应记 T20")
        finish(s)

    def sc_skip():
        """T05/T09：计划阶段改“不用告诉”留在 PLANNING；提醒确认被拒只跳过该项，不整体取消。"""
        reset()
        s = STORE.create()
        s.start("下周二去市第一人民医院心内科复诊，可以换日子")
        s.handle("不用陪")
        s.handle("不用告诉")
        r = s.handle("不用告诉")        # 计划确认环节说“不用告诉”→ T05
        expect(r["state"] == PLANNING and "（已跳过）" in r["reply"], f"T05 应留在 PLANNING 并重印计划：{r['state']}")
        expect(r["options"] == ["行", "不用提醒", "不用告诉"], f"T05 后选项不对：{r['options']}")
        r = s.handle("行")
        expect(r["state"] == CHECKING and r["options"] == ["09:00", "09:30"], f"T06 后不对：{r['state']} {r['options']}")
        r = s.handle("09:30")
        expect(r["state"] == CONFIRMING and r["confirmation_id"] == "C01", f"T08 不对：{r['state']} {r['confirmation_id']}")
        r = s.handle("确认")
        expect(r["state"] == CONFIRMING and "要建两个提醒" in r["reply"] and r["confirmation_id"] == "C02", f"T12→T13 不对：{r['state']} {r['confirmation_id']}")
        r = s.handle("先不办")          # 拒绝“创建提醒”→ T09：留 CONFIRMING，跳过提醒，通知已按计划跳过
        expect(r["state"] == COMPLETED, f"拒绝提醒后应继续出卡完成（不得整体取消）：{r['state']}")
        expect("提醒：用户已取消" in r["reply"] and "家属：未通知" in r["reply"] and "预约号：AP001" in r["reply"], "卡片应如实标注跳过项")
        expect(len(tools.APPOINTMENTS) == 1 and len(tools.CREATED_SCHEDULES) == 0 and len(tools.NOTIFY_LOG) == 0, "拒绝提醒后不得创建提醒")
        expect("T09" in s.codes() and "T19" not in s.codes(), f"应记 T09 而不是 T19：{s.codes()}")
        finish(s)

    def sc_reject_book():
        """T10：拒绝提交预约 → 不建任何记录、直接出卡结束（现行口径）。"""
        s, r = go_book_confirm()
        r = s.handle("先不办")
        expect(r["state"] == COMPLETED, f"T10 现行口径出卡后应在 COMPLETED，实际 {r['state']}")
        expect("好，那这个号先不约了" in r["reply"] and "预约号：未预约" in r["reply"], "应输出拒绝话术与未预约卡片")
        card = r["card"]
        expect(card is not None and set(card) == set(CARD_FIELDS), f"T10 出卡后 card 应含十一字段：{card}")
        expect(card["appoint_id"] is None and card["appoint_date"] == "2026-12-22" and card["appoint_time"] == "09:30", f"T10 卡片预约号应为空：{card}")
        expect(card["remind"] == "用户已取消" and card["notify_status"] == "未发送", f"T10 卡片应如实标注跳过项：{card}")
        expect(len(tools.APPOINTMENTS) == 0 and len(tools.CREATED_SCHEDULES) == 0 and len(tools.NOTIFY_LOG) == 0, "拒绝提交预约不得产生任何写记录")
        expect("T10" in s.codes(), f"应记 T10：{s.codes()}")
        finish(s)

    def sc_emergency_in_confirm():
        """T02：确认页上命中紧急识别 → 立即中断，挂起确认作废，不执行任何写操作。"""
        s, r = go_book_confirm()
        r = s.handle("我胸口疼得厉害，喘不上气")
        expect(r["state"] == EMERGENCY and "马上打120" in r["reply"], f"T02 应中断到 EMERGENCY：{r['state']} {r['reply'][:40]}")
        expect(r["need_confirmation"] is False and r["confirmation_id"] is None and r["options"] == [], "中断后挂起确认应作废")
        expect(len(tools.APPOINTMENTS) == 0 and len(tools.CREATED_SCHEDULES) == 0 and len(tools.NOTIFY_LOG) == 0, "紧急中断不得执行写操作")
        try:
            s.handle("确认")
            raise AssertionError("终态会话不应再推进")
        except SessionNotFound:
            pass
        finish(s)

    def sc_cancel():
        """T19：任意非终态可整体取消；“不想通知家属”不得当成整体取消。"""
        expect(_is_cancel("不想通知家属") is False, "“不想通知家属”不能当整体取消（硬约束 4）")
        expect(_is_cancel("先不办") is False, "确认页的“先不办”是单项拒绝，不是整体取消")
        reset()
        s = STORE.create()
        s.start("下周二去市第一人民医院心内科复诊，可以换日子")
        s.handle("不用陪")
        s.handle("不用告诉")
        s.handle("行")                  # 进入 CHECKING，暂停在“您选哪个？”
        r = s.handle("算了不办了")
        expect(r["state"] == CANCELLED and "不办了" in r["reply"], f"T19 应在 CANCELLED：{r['state']} {r['reply'][:40]}")
        expect(r["options"] == [] and r["confirmation_id"] is None and r["card"] is None, "取消后不应再有选项、确认标识或卡片")
        expect(len(tools.APPOINTMENTS) == 0, "取消前未确认，不得有写入")
        finish(s)

    def sc_cancel_at_confirm():
        """确认页上的“不办了”按拒绝提交预约处理（T10）：出卡、三步已跳过，不触发 T19。"""
        s, r = go_book_confirm()
        r = s.handle("不办了")
        expect(r["state"] == COMPLETED, f"确认页“不办了”应走 T10 到 COMPLETED：{r['state']}")
        expect(r["need_confirmation"] is False and r["confirmation_id"] is None and r["options"] == [],
               "出卡后挂起确认应作废")
        expect(r["card"] is not None and r["card"]["appoint_id"] is None, "拒绝提交预约要出卡片（预约号未预约）")
        expect(r["card"]["remind"] == "用户已取消" and r["card"]["notify_status"] == "未发送",
               "卡片应如实标注提醒/通知已跳过")
        expect(len(tools.APPOINTMENTS) == 0 and len(tools.CREATED_SCHEDULES) == 0 and len(tools.NOTIFY_LOG) == 0,
               "拒绝提交预约不得执行任何写操作")
        expect("T10" in s.codes() and "T19" not in s.codes() and "T12" not in s.codes(),
               f"应记 T10，不得记 T19/T12：{s.codes()}")
        finish(s)

    def sc_cid():
        """409：confirmation_id 与当前待确认项绑定；复用、乱填、改参数作废后回传旧值 → StaleConfirmation。"""
        s, r = go_book_confirm()
        expect(r["confirmation_id"] == "C01", f"首个确认标识应为 C01：{r['confirmation_id']}")
        r = s.handle("确认", confirmation_id="C01")
        expect(r["state"] == CONFIRMING and r["confirmation_id"] == "C02", f"带当前标识应正常推进到提醒确认：{r['state']} {r['confirmation_id']}")
        for bad in ("C01", "C99"):
            try:
                s.handle("确认", confirmation_id=bad)
                raise AssertionError(f"回传 {bad} 应抛 StaleConfirmation")
            except StaleConfirmation:
                pass
        expect(s.state == CONFIRMING and s.pending["confirmation_id"] == "C02" and len(tools.CREATED_SCHEDULES) == 0,
               "409 不得推进状态或执行写操作")
        r = s.handle("先不办", confirmation_id="C02")
        expect(r["state"] == COMPLETED and r["card"] is not None and r["card"]["remind"] == "用户已取消",
               f"带有效标识拒绝提醒：通知已按计划跳过，应直接出卡完成：{r['state']}")
        expect("T09" in s.codes(), f"拒绝提醒应记 T09：{s.codes()}")
        finish(s)
        # T11 改参数作废旧标识：回 PLANNING 重走 CHECKING 后，旧标识回传 → 409
        s, r = go_book_confirm()
        r = s.handle("换一个时间", confirmation_id="C01")
        expect(r["state"] == PLANNING and r["confirmation_id"] is None, f"确认页带有效标识改参数应 T11 回 PLANNING：{r['state']}")
        r = s.handle("行")
        r = s.handle("09:30")
        expect(r["state"] == CONFIRMING and r["confirmation_id"] == "C02", f"改参数重选时段后应发新标识：{r['state']} {r['confirmation_id']}")
        try:
            s.handle("确认", confirmation_id="C01")
            raise AssertionError("改参数后旧标识不应再生效")
        except StaleConfirmation:
            pass
        expect(len(tools.APPOINTMENTS) == 0, "旧标识被拒时不得下单")
        finish(s)

    def sc_t11():
        """T11：确认页上要求换时间 → 旧标识作废，回 PLANNING，重新确认后重走 CHECKING。"""
        s, r = go_book_confirm()
        old_cid = r["confirmation_id"]
        r = s.handle("换一个时间")
        expect(r["state"] == PLANNING and r["confirmation_id"] is None and not r["need_confirmation"], f"T11 应回 PLANNING 且作废旧标识：{r['state']} {r['confirmation_id']}")
        expect("我给您排了这么几步" in r["reply"], "回 PLANNING 应重新展示计划")
        r = s.handle("行")
        expect(r["state"] == CHECKING and r["options"] == ["09:00", "09:30"], f"T11→T06 后应重走 CHECKING：{r['state']} {r['options']}")
        expect(old_cid == "C01" and "T11" in s.codes(), "应记 T11")
        finish(s)

    def sc_t15_t17():
        """T15/T17：预约工具明确失败 → FAILED；重试一次成功 → 继续提醒/通知并完成。"""
        orig_book = tools.appointment_book
        calls = {"n": 0}

        def flaky(user_id, slot_id, fail=None):
            calls["n"] += 1
            if calls["n"] == 1:
                return orig_book(user_id, slot_id, fail="taken")
            return orig_book(user_id, slot_id, fail=fail)

        tools.appointment_book = flaky
        try:
            s, r = go_book_confirm()
            r = s.handle("确认")
            expect(r["state"] == FAILED and r["options"] == ["再试一次", "换一个时间", "先不办了"], f"T15 后应在 FAILED 并给三个选项：{r['state']} {r['options']}")
            expect("预约没成功" in r["reply"] and len(tools.APPOINTMENTS) == 0, "失败时不得建预约")
            expect(r["card"] is None, "未出卡时 card 应为 None")
            r = s.handle("再试一次")
            expect(r["state"] == CONFIRMING and "要建两个提醒" in r["reply"] and r["confirmation_id"] == "C02", f"T17 重试成功应继续到提醒确认：{r['state']} {r['confirmation_id']}")
            expect(len(tools.APPOINTMENTS) == 1, "重试后应只有一条预约记录")
            r = s.handle("确认")
            expect(r["state"] == COMPLETED and len(tools.CREATED_SCHEDULES) == 2, f"重试后续流程应完成：{r['state']}")
            expect("T15" in s.codes() and "T17" in s.codes(), f"应记 T15、T17：{s.codes()}")
        finally:
            tools.appointment_book = orig_book
        finish(s)

    def sc_t18():
        """T18：失败后选择改方案 → 作废已选时段等 → 回 PLANNING → 重新查号。"""
        orig_book = tools.appointment_book
        tools.appointment_book = lambda user_id, slot_id, fail=None: {
            "ok": False, "error": "SLOT_TAKEN", "msg": "该时段刚被他人约满"}
        try:
            s, r = go_book_confirm()
            r = s.handle("确认")
            expect(r["state"] == FAILED, f"应先进 FAILED：{r['state']}")
            r = s.handle("换一个时间")
            expect(r["state"] == PLANNING and "我给您排了这么几步" in r["reply"], f"T18 应回 PLANNING：{r['state']}")
            expect([p["status"] for p in r["plan"]] == ["已完成"] + ["待执行"] * 8, f"改方案应作废已选时段与后续步骤：{r['plan']}")
            r = s.handle("行")
            expect(r["state"] == CHECKING and r["options"] == ["09:00", "09:30"], f"应重新查号选时段：{r['state']} {r['options']}")
            r = s.handle("算了不办了")
            expect(r["state"] == CANCELLED, f"T18 后可整体取消：{r['state']}")
            expect("T18" in s.codes(), f"应记 T18：{s.codes()}")
        finally:
            tools.appointment_book = orig_book
        finish(s)

    def sc_t16():
        """T16：写操作抛异常（结果不明）→ FAILED 且不给重试；查证确认未写入后才可重试。"""
        orig_book = tools.appointment_book

        def boom(user_id, slot_id, fail=None):
            raise RuntimeError("预约接口超时，结果不明")

        tools.appointment_book = boom
        try:
            s, r = go_book_confirm()
            r = s.handle("确认")
            expect(r["state"] == FAILED and r["options"] == ["帮我查一下", "先不办了"], f"T16 后应 FAILED 且禁止重试：{r['state']} {r['options']}")
            expect("结果还不确定" in r["reply"] and "再试一次" not in r["reply"], "T16 应先查证、不得自动重试")
            r = s.handle("帮我查一下")
            expect(r["state"] == FAILED and "没有这一条" in r["reply"] and r["options"] == ["再试一次", "换一个时间", "先不办了"], f"查证后应告知结果并给选项：{r['state']} {r['options']}")
            r = s.handle("先不办了")
            expect(r["state"] == CANCELLED, f"应可取消：{r['state']}")
            expect("T16" in s.codes(), f"应记 T16：{s.codes()}")
        finally:
            tools.appointment_book = orig_book
        finish(s)

    def sc_http():
        """HTTP 层：真起一个本地服务走 POST /api/chat，核对 200（八字段 + card 十一字段）/422/404/409。"""
        srv = _make_server("127.0.0.1", 0)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{port}/api/chat"
        try:
            reset()
            st, r = _post_json(url, {"session_id": None, "message": "下周二去市第一人民医院心内科复诊，可以换日子", "confirmation_id": None})
            expect(st == 200 and set(r) == set(RESP_FIELDS), f"首轮应 200 且固定八字段：{st} {sorted(r)}")
            expect(r["state"] == COLLECTING and r["session_id"] and r["card"] is None and r["plan"] == [], f"首轮响应不对：{r}")
            sid = r["session_id"]
            for ans in ("不用陪", "不用告诉", "行", "09:30"):
                st, r = _post_json(url, {"session_id": sid, "message": ans, "confirmation_id": None})
                expect(st == 200, f"“{ans}” 应返回 200：{st} {r}")
            expect(r["state"] == CONFIRMING and r["need_confirmation"] and r["confirmation_id"] == "C01", f"选完时段应到确认页：{r['state']} {r['confirmation_id']}")
            st, r = _post_json(url, {"session_id": sid, "message": "确认", "confirmation_id": "C01"})
            expect(st == 200 and r["state"] == CONFIRMING and r["confirmation_id"] == "C02", f"带 C01 确认应到提醒确认：{st} {r}")
            st, r = _post_json(url, {"session_id": sid, "message": "确认", "confirmation_id": "C01"})
            expect(st == 409 and r == ERR_STALE_CONFIRMATION, f"复用 C01 应 409 STALE_CONFIRMATION：{st} {r}")
            st, r = _post_json(url, {"session_id": sid, "message": "确认", "confirmation_id": "C02"})
            expect(st == 200 and r["state"] == COMPLETED, f"带 C02 确认应完成（通知已按计划跳过）：{st} {r}")
            expect(r["card"] is not None and set(r["card"]) == set(CARD_FIELDS) and r["card"]["appoint_id"] == "AP001", f"完成响应应带十一字段卡片：{r['card']}")
            expect(r["card"]["remind"] == "已创建" and r["card"]["notify_status"] == "未通知", f"卡片提醒/通知不对：{r['card']}")
            expect(len(r["plan"]) == 9 and all(p["status"] in ("已完成", "已跳过") for p in r["plan"]), f"完成时 plan 应为九步全量：{r['plan']}")
            st, r = _post_json(url, {"session_id": sid, "message": "确认", "confirmation_id": "C02"})
            expect(st == 404 and r == ERR_SESSION_NOT_FOUND, f"终态会话再请求应 404：{st} {r}")
            for bad in (b"not json", {}, {"session_id": None, "message": ""}, {"session_id": None, "message": "  "},
                        {"session_id": None, "message": 5}, {"session_id": 5, "message": "你好"},
                        {"session_id": None, "message": "你好", "confirmation_id": "C01"}):
                st, r = _post_json(url, bad)
                expect(st == 422 and r == ERR_BAD_REQUEST, f"非法请求应 422 BAD_REQUEST：{bad!r} → {st} {r}")
            st, r = _post_json(url, {"session_id": "S999", "message": "你好", "confirmation_id": None})
            expect(st == 404 and r == ERR_SESSION_NOT_FOUND, f"不存在的会话应 404：{st} {r}")
            st, r = _post_json(url.replace("/api/chat", "/api/other"), {"session_id": None, "message": "你好"})
            expect(st == 404, f"未知路径应 404：{st}")
        finally:
            srv.shutdown()
            srv.server_close()

    scenarios = [
        ("完整办理：无号→备选→冲突改期→三项确认→出卡（T01/T03/T04/T06/T07/T08/T12/T13/T14/T20）", sc_full),
        ("计划改“不用告诉”+ 提醒确认被拒只跳过（T05/T09）", sc_skip),
        ("拒绝提交预约不产生写记录（T10）", sc_reject_book),
        ("确认页上紧急中断，挂起确认作废（T02）", sc_emergency_in_confirm),
        ("CHECKING 阶段整体取消（T19）", sc_cancel),
        ("确认页说“不办了”按拒绝提交预约走（T10，不记 T19）", sc_cancel_at_confirm),
        ("确认页要求换时间，回 PLANNING 重走 CHECKING（T11）", sc_t11),
        ("confirmation_id 绑定校验：复用/乱填/改参数作废回 409（StaleConfirmation）", sc_cid),
        ("预约明确失败后重试一次成功并走完后续（T15/T17）", sc_t15_t17),
        ("失败后改方案，作废已选时段并重新查号（T18）", sc_t18),
        ("写操作结果不明：先查证、禁止自动重试（T16）", sc_t16),
        ("HTTP POST /api/chat：200（含 card 十一字段）/422/404/409", sc_http),
    ]
    for name, fn in scenarios:
        try:
            fn()
            checks.append((name, True, ""))
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            checks.append((name, False, f"{type(e).__name__}: {e}"))

    A.date = real_date
    for sid in list(STORE._sessions):
        s = STORE.remove(sid)
        if s is not None:
            s.close()

    print("\n==== api.py 状态迁移自测 ====")
    for name, ok, detail in checks:
        print(("  [通过] " if ok else "  [失败] ") + name + (f"\n         {detail}" if detail else ""))
    need = [f"T{i:02d}" for i in range(1, 21)]
    missing = [t for t in need if t not in seen]
    print("\n迁移覆盖：" + "  ".join(f"{t}{'✓' if t in seen else '✗'}" for t in need))
    for t in need:
        if t in seen:
            tr = seen[t]
            note = tr.get("note", "")
            print(f"  {t}  {tr['from']} → {tr['to']}" + (f"  （{note}）" if note else ""))
    ok_all = all(ok for _, ok, _ in checks) and not missing
    if missing:
        print("\n未覆盖：" + "、".join(missing))
    print("\n结果：" + ("全部通过，T01～T20 主路径均已覆盖；HTTP 200/422/404/409 冒烟通过"
                       if ok_all else "存在失败或未覆盖项"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(_selftest())
    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        serve(port=int(sys.argv[2]) if len(sys.argv) > 2 else 8000)
        sys.exit(0)
    print("用法：python backend/api.py selftest | serve [端口，默认 8000]")
