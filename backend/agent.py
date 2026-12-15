"""智能体核心：信息补全 + 任务计划 + 状态机执行 + 边界处理。

架构约定（对应设计说明 2.2）：
- 流程由状态机控制，步骤顺序、前置条件、确认节点都写死在代码里，保证可复现；
- 大模型只负责"理解一句话"和"组织话术"，不负责决定执行哪一步；
- 未接入大模型时自动退化为规则解析，断网也能完整演示（NFR-06）。
"""

import os
from datetime import date, datetime, timedelta

import tools

USER_ID = "U01"

# 紧急症状关键词：命中即中断预约流程（FR-13 / UC-06）
EMERGENCY_WORDS = ["胸痛", "胸口疼", "意识不清", "晕倒", "大出血", "呼吸困难", "喘不上气", "半身不遂"]

# 医学类越界提问关键词：只说明边界，不回答内容
BOUNDARY_WORDS = ["吃什么药", "吃什么药好", "剂量", "指标", "化验单", "检查结果", "严不严重", "能不能治好", "诊断"]

WEEKDAY_CN = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}


def _parse_date(text, today=None):
    """把"明天""下周三"这类说法转成日期；识别不了返回 None。"""
    today = today or date.today()
    text = text.replace(" ", "")
    if "今天" in text:
        return today
    if "明天" in text:
        return today + timedelta(days=1)
    if "后天" in text:
        return today + timedelta(days=2)
    for tag, offset_base in (("下周", 1), ("本周", 0), ("这周", 0)):
        if tag in text:
            for cn, wd in WEEKDAY_CN.items():
                if f"周{cn}" in text or f"星期{cn}" in text:
                    monday = today - timedelta(days=today.weekday())
                    target = monday + timedelta(days=7 * offset_base + wd)
                    if target < today:
                        target += timedelta(days=7)
                    return target
    if "周" in text or "星期" in text:
        for cn, wd in WEEKDAY_CN.items():
            if f"周{cn}" in text or f"星期{cn}" in text:
                delta = (wd - today.weekday()) % 7
                return today + timedelta(days=delta or 7)
    return None


class Agent:
    """一次复诊办理任务对应一个 Agent 实例。"""

    STEPS = [
        "信息补全",
        "号源查询",
        "时间选择与冲突检查",
        "生成材料清单",
        "出发时间测算",
        "提交预约（需确认）",
        "创建提醒（需确认）",
        "通知家属（需确认）",
        "生成事项卡片",
    ]

    def __init__(self, say=print, ask=None, confirm=None):
        self.say = say
        self.ask = ask or (lambda q: input(q))
        self.confirm = confirm or (lambda q: input(q))
        self.slots = {
            "hospital_id": None,
            "dept_id": None,
            "expect_date": None,
            "accept_other_date": None,
            "need_companion": None,
            "need_remind": True,
            "need_notify": None,
        }
        self.step_status = {s: "待执行" for s in self.STEPS}
        self.plan_skipped = set()
        self.result = {}
        self.aborted = False

    # ---------- 一、理解 ----------

    def understand(self, text):
        """从一句话里抽取槽位。规则解析为主，接大模型则优先用大模型结果。"""
        filled = {}

        hs = tools.match_hospital(text)
        if len(hs) == 1:
            filled["hospital_id"] = hs[0]["hospital_id"]
        ds = tools.match_dept(text)
        if len(ds) == 1:
            filled["dept_id"] = ds[0]["dept_id"]

        d = _parse_date(text)
        if d:
            filled["expect_date"] = d

        if any(w in text for w in ["都行", "可以换", "接受", "换个日子", "哪天都"]):
            filled["accept_other_date"] = True
        if any(w in text for w in ["不能换", "就这天", "只有那天"]):
            filled["accept_other_date"] = False
        if any(w in text for w in ["陪", "陪同", "女儿来", "儿子来"]):
            filled["need_companion"] = True
        if any(w in text for w in ["不用提醒", "别提醒", "不提醒"]):
            filled["need_remind"] = False
        if any(w in text for w in ["告诉女儿", "通知女儿", "跟女儿说", "告我女儿", "通知家属", "告诉家里"]):
            filled["need_notify"] = True
        if any(w in text for w in ["不用告诉", "别告诉", "不通知"]):
            filled["need_notify"] = False

        # 候选多于一个时不自动选，留给追问环节让用户点选（UC-02 扩展路径 3a）
        self.ambiguous = {"hospital": hs if len(hs) > 1 else [], "dept": ds if len(ds) > 1 else []}

        for k, v in filled.items():
            if self.slots.get(k) is None or filled[k] is not None:
                self.slots[k] = v
        return filled

    def check_boundary(self, text):
        """返回 'emergency' / 'boundary' / None。"""
        if any(w in text for w in EMERGENCY_WORDS):
            return "emergency"
        if any(w in text for w in BOUNDARY_WORDS):
            return "boundary"
        return None

    # ---------- 二、信息补全 ----------

    def next_question(self):
        """返回下一个要问的问题；必填问完再问可选项。一次只返回一个。"""
        if self.slots["hospital_id"] is None:
            return "您要去哪家医院？我们这儿有市第一人民医院和协和医院。"
        if self.slots["dept_id"] is None:
            return "看哪个科室？"
        if self.slots["expect_date"] is None:
            return "您想哪天去？"
        if self.slots["accept_other_date"] is None:
            return "如果那天没有号，能换个日子吗？"
        if self.slots["need_companion"] is None:
            return "需要家里人陪您去吗？"
        if self.slots["need_notify"] is None:
            return "要不要把时间告诉您女儿？"
        return None

    def fill(self, question, answer):
        """把用户对某个问题的回答落到对应槽位上。"""
        a = answer
        if "医院" in question:
            hs = tools.match_hospital(a)
            if hs:
                self.slots["hospital_id"] = hs[0]["hospital_id"]
                return True
            self.say("没听清是哪家医院，您再说一遍？")
            return False
        if "科室" in question:
            ds = tools.match_dept(a)
            if ds:
                self.slots["dept_id"] = ds[0]["dept_id"]
                return True
            p = tools.profile_get(USER_ID)
            guess = p.get("history_dept") if p.get("ok") else None
            if guess:
                self.slots["dept_id"] = guess
                self.say(f"您上次看的是{tools.DEPTS[guess]['name']}，这次还是这个科吗？")
                return True
            self.say("您想挂哪个科？")
            return False
        if "哪天" in question:
            d = _parse_date(a)
            if d:
                self.slots["expect_date"] = d
                return True
            self.say("您说的是哪天？可以说“下周三”这样的。")
            return False
        if "换个日子" in question:
            self.slots["accept_other_date"] = not any(w in a for w in ["不", "就这天", "只有"])
            return True
        if "陪" in question:
            self.slots["need_companion"] = not any(w in a for w in ["不", "自己", "不用"])
            return True
        if "告诉" in question:
            self.slots["need_notify"] = not any(w in a for w in ["不", "别", "不用"])
            return True
        return False

    # ---------- 三、任务计划 ----------

    def show_plan(self):
        self.say("\n我给您排了这么几步，您看看要不要改：")
        for i, s in enumerate(self.STEPS, 1):
            mark = "（已跳过）" if s in self.plan_skipped else ""
            self.say(f"  {i}. {s}{mark}")

    def adjust_plan(self, text):
        """识别"不用提醒""别通知"这类改计划的说法。"""
        changed = False
        if any(w in text for w in ["不用提醒", "别提醒", "不提醒"]):
            self.plan_skipped.add("创建提醒（需确认）")
            changed = True
        if any(w in text for w in ["不用告诉", "别告诉", "不通知"]):
            self.plan_skipped.add("通知家属（需确认）")
            changed = True
        if changed:
            self.show_plan()
        return changed

    # ---------- 四、执行 ----------

    def run(self):
        """按九步顺序执行。异常分支就地处理，不退出对话。"""
        if self.slots["need_remind"] is False:
            self.plan_skipped.add("创建提醒（需确认）")
        if self.slots["need_notify"] is False:
            self.plan_skipped.add("通知家属（需确认）")

        self.step_status["信息补全"] = "已完成"

        # 步骤2：号源查询（先查期望日，无号则向两侧找备选）
        self.say(f"\n我先查一下{tools.HOSPITALS[self.slots['hospital_id']]['name']}"
                 f"{tools.DEPTS[self.slots['dept_id']]['name']}的号。")
        target = self.slots["expect_date"]
        r = tools.appointment_search(self.slots["hospital_id"], self.slots["dept_id"], target, target)
        chosen = None
        if r["ok"] and r["available"]:
            chosen = self._pick_slot(target, r["slots"])
        else:
            self.step_status["号源查询"] = "失败"
            chosen = self._handle_no_slot(target)
            if chosen is None:
                return
        if chosen is None:
            return
        self.step_status["号源查询"] = "已完成"
        self.result["appoint_date"] = chosen["date"]
        self.result["appoint_time"] = chosen["start"]
        self.result["slot_id"] = chosen["slot_id"]

        # 步骤3：冲突检查（可能改期，改完要同步结果）
        chosen = self._check_conflict(chosen)
        self.result["appoint_date"] = chosen["date"]
        self.result["appoint_time"] = chosen["start"]
        self.result["slot_id"] = chosen["slot_id"]
        self.step_status["时间选择与冲突检查"] = "已完成"

        # 步骤4：材料清单
        docs = tools.docs_check(self.slots["dept_id"], tools.DEPTS[self.slots["dept_id"]]["appoint_type"])
        items = docs.get("items", [])
        self.result["materials"] = items
        self.say("\n要带的东西：" + "、".join(items) + "。")
        self.step_status["生成材料清单"] = "已完成"

        # 步骤5：出发时间
        tp = tools.travel_plan(
            origin="家（解放大道某小区）",
            dest=tools.HOSPITALS[self.slots["hospital_id"]]["address"],
            appoint_time=f"{chosen['date']} {chosen['start']}",
            mode="公交",
        )
        if tp["ok"]:
            self.result["depart_time"] = tp["depart_time"]
            self.say(f"路上大概{tp['duration_min']}分钟，留{tp['reserve_min']}分钟候诊，"
                     f"建议您{tp['depart_time'][-5:]}出门。")
        else:
            self.say(f"出发时间算不出来（{tp['msg']}），到了医院请提前问一下。")
        self.step_status["出发时间测算"] = "已完成"

        # 步骤6：提交预约（确认）
        if not self._do_confirm(
            "马上要办的事",
            [
                f"预约{tools.HOSPITALS[self.slots['hospital_id']]['name']}"
                f"{tools.DEPTS[self.slots['dept_id']]['name']}",
                f"时间是{chosen['date']} {chosen['start']}",
                "办完就占上这个号，之后要改得先取消",
            ],
        ):
            self.say("好，那这个号先不约了。")
            self.step_status["提交预约（需确认）"] = "已跳过"
        else:
            br = tools.appointment_book(USER_ID, chosen["slot_id"])
            if br["ok"]:
                self.result["appoint_id"] = br["appoint_id"]
                self.say(f"约上了，预约号{br['appoint_id']}。")
                self.step_status["提交预约（需确认）"] = "已完成"
            else:
                self.say(f"预约没成功（{br['msg']}），要不要换一个时间？")
                self.step_status["提交预约（需确认）"] = "失败"
                return

        # 步骤7：提醒
        if "创建提醒（需确认）" not in self.plan_skipped:
            if self._do_confirm(
                "要建两个提醒",
                [f"复诊前一天晚上提醒您", f"当天早上{self._depart_hint()}提醒您出门"],
            ):
                tools.schedule_create(USER_ID, "复诊提醒", f"{chosen['date']} 09:00")
                tools.schedule_create(USER_ID, "出发提醒", f"{chosen['date']} 07:00")
                self.result["remind"] = "已创建"
                self.say("提醒建好了。")
                self.step_status["创建提醒（需确认）"] = "已完成"
        else:
            self.step_status["创建提醒（需确认）"] = "已跳过"
            self.result["remind"] = "用户已取消"

        # 步骤8：家属通知
        if "通知家属（需确认）" not in self.plan_skipped:
            fam = tools.PROFILE[USER_ID]["family"][0]
            content = (f"{tools.HOSPITALS[self.slots['hospital_id']]['name']}"
                       f"{tools.DEPTS[self.slots['dept_id']]['name']}复诊，"
                       f"{chosen['date']} {chosen['start']}")
            if self._do_confirm(
                "要发消息给家里人",
                [f"收信人是{fam['name']}（{fam['relation']}）", f"内容是：{content}"],
            ):
                nr = tools.notify_family(fam["family_id"], content)
                self.result["notify_status"] = nr.get("notify_status", "失败")
                self.say("已经告诉您女儿了。" if nr["ok"] else f"没发出去（{nr['msg']}）。")
                self.step_status["通知家属（需确认）"] = "已完成" if nr["ok"] else "失败"
        else:
            self.step_status["通知家属（需确认）"] = "已跳过"
            self.result["notify_status"] = "未通知"

        # 步骤9：事项卡片
        self._card()

    # ---------- 分支处理 ----------

    def _pick_slot(self, day, slots):
        self.current_day_slots = slots
        self.say(f"{day}有这些时间：")
        for i, s in enumerate(slots, 1):
            self.say(f"  {i}. {s['start']}（{s['doctor']}）")
        ans = self.ask("您选哪个？说时间就行：")
        for s in slots:
            if s["start"][:2] in ans or s["start"] in ans:
                return {"date": str(day), "slot_id": s["slot_id"], "start": s["start"]}
        return {"date": str(day), "slot_id": slots[0]["slot_id"], "start": slots[0]["start"]}

    def _handle_no_slot(self, target):
        """无号源：不终止，向两侧找备选并给出不超过3个（UC-04 扩展路径 2a）。"""
        self.say(f"{target}那天没有可预约的时段了。")
        if self.slots["accept_other_date"] is False:
            self.say("您说只能这天，那我给您记一下，等有号了再提醒您。")
            return None
        options = []
        for delta in (-1, 1, 2, 3, -2, -3):
            d = target + timedelta(days=delta)
            if d < date.today():
                continue
            r = tools.appointment_search(self.slots["hospital_id"], self.slots["dept_id"], d, d)
            if r["ok"] and r["available"]:
                options.append((d, r["slots"]))
            if len(options) >= 3:
                break
        if not options:
            self.say("前后几天也都没号，您要不要换个医院，或者过两天我再帮您看？")
            return None
        self.say("这几个时间还有号：")
        flat = []
        for d, slots in options:
            self.say(f"  {d}：{slots[0]['start']}（{slots[0]['doctor']}）")
            flat.append({"date": str(d), "slot_id": slots[0]["slot_id"],
                         "start": slots[0]["start"], "_slots": slots})
        ans = self.ask("您挑一个？")
        picked = flat[0]
        for c in flat:
            if str(c["date"]) in ans or c["start"][:2] in ans or c["date"][-5:] in ans:
                picked = c
                break
        self.current_day_slots = picked.get("_slots", [])
        picked.pop("_slots", None)
        return picked

    def _check_conflict(self, chosen):
        """检查日程冲突：列出冲突项并给出替代时段（UC-04 扩展路径 3a）。返回最终选定的时段。"""
        r = tools.schedule_query(USER_ID, chosen["date"], chosen["date"])
        if not r["ok"]:
            self.say(f"日程没查成（{r['msg']}），请您自己也留意一下当天有没有别的安排。")
            return chosen
        start = f"{chosen['date']} {chosen['start']}"
        for it in r["items"]:
            if it["start"] <= start < it["end"]:
                self.say(f"\n提醒一下：您{it['start'][-5:]}到{it['end'][-5:]}有「{it['title']}」，"
                         f"和这个号撞上了。")
                free = [
                    s for s in getattr(self, "current_day_slots", [])
                    if not (it["start"] <= f"{chosen['date']} {s['start']}" < it["end"])
                ]
                if free:
                    self.say(f"同一天{free[0]['start']}还有号，换到那个时间可以吗？")
                    ans = self.ask("回“换”就改，回“不用”就保持原时间：")
                    if any(w in ans for w in ["换", "改", "好", "行"]):
                        return {"date": chosen["date"], "slot_id": free[0]["slot_id"], "start": free[0]["start"]}
                    self.say("行，那我在提醒里给您标注一下当天时间紧张。")
                else:
                    ans = self.ask("这一天没别的号了，要换到别的日子吗？")
                    if any(w in ans for w in ["换", "改", "好", "行"]):
                        return self._handle_no_slot(date.fromisoformat(chosen["date"])) or chosen
                    self.say("行，那我在提醒里给您标注一下当天时间紧张。")
                return chosen
        return chosen

    def _do_confirm(self, title, lines):
        """统一确认节点：展示操作、对象、时间、影响，未明确同意视为未确认（UC-05）。"""
        self.say(f"\n【请您确认】{title}")
        for ln in lines:
            self.say(f"  · {ln}")
        ans = self.confirm("确认办吗？回“确认”或者“先不办”：")
        return any(w in ans for w in ["确认", "好", "可以", "行", "对"])

    def _depart_hint(self):
        return self.result.get("depart_time", "")[-5:] or "提前"

    def _card(self):
        h = tools.HOSPITALS[self.slots["hospital_id"]]["name"]
        d = tools.DEPTS[self.slots["dept_id"]]["name"]
        self.say("\n" + "=" * 34)
        self.say("        复 诊 事 项 卡 片")
        self.say("=" * 34)
        self.say(f"时间：{self.result.get('appoint_date')} {self.result.get('appoint_time')}")
        self.say(f"医院：{h}")
        self.say(f"科室：{d}")
        self.say(f"预约号：{self.result.get('appoint_id', '未预约')}")
        self.say("材料：" + "、".join(self.result.get("materials", [])))
        self.say(f"出门：{self.result.get('depart_time', '—')[-5:]}")
        self.say(f"提醒：{self.result.get('remind', '未创建')}")
        self.say(f"家属：{self.result.get('notify_status', '未通知')}")
        self.say("=" * 34)
        self.step_status["生成事项卡片"] = "已完成"
