"""模拟工具集合：八个假接口，行为固定、可注入失败，供智能体调用。

设计约定：
1. 所有函数不访问网络，不依赖数据库，返回纯字典，便于演示时打印真实参数与返回值。
2. 每个函数都有 fail 参数，可人为制造失败，用于演示异常分支（对应需求 FR-13 与 NFR-06）。
3. 结果确定性：同一输入两次调用结果一致，保证演示与测试可复现。
"""

from datetime import date, datetime, timedelta

# ---------- 静态数据（全部为虚构数据） ----------

HOSPITALS = {
    "H01": {
        "name": "市第一人民医院",
        "alias": ["一院", "人民医院", "市一院", "第一医院"],
        "address": "解放大道100号",
    },
    "H02": {
        "name": "协和医院",
        "alias": ["协和", "协和医院"],
        "address": "航空路13号",
    },
}

DEPTS = {
    "D01": {"name": "心血管内科", "alias": ["心内科", "心脏科", "心血管科"], "appoint_type": "复诊"},
    "D02": {"name": "内分泌科", "alias": ["内分泌", "糖尿病科"], "appoint_type": "复诊"},
}

MATERIAL_RULES = {
    ("D01", "复诊"): ["医保卡", "身份证", "上次的化验单", "既往病历本"],
    ("D02", "复诊"): ["医保卡", "身份证", "近一周血糖记录", "既往病历本"],
}

FAMILY = {
    "U01": [{"family_id": "F01", "name": "赵晓", "relation": "女儿", "phone": "13900001234"}],
}

PROFILE = {
    "U01": {
        "elder_name": "王秀兰",
        "phone": "13800005678",
        "address": "解放大道某小区3栋",
        "history_dept": "D01",
        "family": FAMILY["U01"],
    }
}

# 已有日程（用于演示时间冲突）
SCHEDULES = {
    "U01": [
        {"schedule_id": "S01", "title": "社区体检", "start": "2026-12-22 08:00", "end": "2026-12-22 09:20"},
        {"schedule_id": "S02", "title": "老年大学书法课", "start": "2026-12-24 14:00", "end": "2026-12-24 16:00"},
    ]
}

# 运行期写入的预约与提醒
APPOINTMENTS = []
CREATED_SCHEDULES = []
NOTIFY_LOG = []
TRACE_LOG = []


# ---------- 内部工具 ----------

def _log(tool, params, result):
    """记录每次工具调用，供 NFR-07 追溯与重放。"""
    TRACE_LOG.append(
        {
            "tool": tool,
            "params": params,
            "result": result,
            "at": datetime.now().strftime("%H:%M:%S"),
        }
    )


def _slots_for(dept_id, day):
    """按星期给出确定性号源，便于稳定演示：周三无号、周二上午两个、周四下午一个。"""
    wd = day.weekday()  # 0=周一
    if wd == 2:
        return []
    if wd == 1:
        return [
            {"slot_id": f"{dept_id}-{day}-0900", "start": "09:00", "end": "09:20", "doctor": "张医生"},
            {"slot_id": f"{dept_id}-{day}-0930", "start": "09:30", "end": "09:50", "doctor": "张医生"},
        ]
    if wd == 3:
        return [
            {"slot_id": f"{dept_id}-{day}-1400", "start": "14:00", "end": "14:20", "doctor": "李医生"},
        ]
    return [
        {"slot_id": f"{dept_id}-{day}-1000", "start": "10:00", "end": "10:20", "doctor": "王医生"},
    ]


# ---------- 八个模拟工具 ----------

def appointment_search(hospital_id, dept_id, date_from, date_to, fail=None):
    """号源查询工具：查询指定医院、科室、日期区间内的可预约时段。"""
    params = {
        "hospital_id": hospital_id,
        "dept_id": dept_id,
        "date_from": str(date_from),
        "date_to": str(date_to),
    }
    if fail == "timeout":
        result = {"ok": False, "error": "TIMEOUT", "msg": "号源接口响应超时"}
        _log("appointment_search", params, result)
        return result
    if hospital_id not in HOSPITALS or dept_id not in DEPTS:
        result = {"ok": False, "error": "NOT_FOUND", "msg": "医院或科室不存在"}
        _log("appointment_search", params, result)
        return result

    slots = []
    cur = date_from
    while cur <= date_to:
        slots.extend(_slots_for(dept_id, cur))
        cur += timedelta(days=1)
    result = {"ok": True, "available": bool(slots), "slots": slots}
    _log("appointment_search", params, result)
    return result


def appointment_book(user_id, slot_id, fail=None):
    """预约提交工具：须在用户确认后调用。"""
    params = {"user_id": user_id, "slot_id": slot_id}
    if fail == "taken":
        result = {"ok": False, "error": "SLOT_TAKEN", "msg": "该时段刚被他人约满"}
        _log("appointment_book", params, result)
        return result
    # 幂等：同一 slot 不重复下单（NFR-08）
    for a in APPOINTMENTS:
        if a["slot_id"] == slot_id and a["user_id"] == user_id:
            result = {"ok": True, "appoint_id": a["appoint_id"], "dup": True}
            _log("appointment_book", params, result)
            return result
    appoint_id = _next_appoint_id()
    APPOINTMENTS.append({"appoint_id": appoint_id, "user_id": user_id, "slot_id": slot_id})
    result = {"ok": True, "appoint_id": appoint_id, "dup": False}
    _log("appointment_book", params, result)
    return result


def _next_appoint_id():
    """预约号取当前未占用的最小序号：取消预约会腾出旧号，避免与现存记录撞号。"""
    n = len(APPOINTMENTS) + 1
    used = {a["appoint_id"] for a in APPOINTMENTS}
    while f"AP{n:03d}" in used:
        n += 1
    return f"AP{n:03d}"


def _drop_reminders(user_id):
    """取消或改约时，连带清掉该用户已建的复诊提醒与出发提醒（避免“没预约却有提醒”的脏数据）。"""
    removed = []
    for s in list(CREATED_SCHEDULES):
        if s["user_id"] == user_id and s["title"] in ("复诊提醒", "出发提醒"):
            CREATED_SCHEDULES.remove(s)
            removed.append(s["schedule_id"])
    return removed


def appointment_cancel(user_id, appoint_id, fail=None):
    """预约取消工具：须在用户确认后调用；同一条预约的提醒一并删除。"""
    params = {"user_id": user_id, "appoint_id": appoint_id}
    if fail == "timeout":
        result = {"ok": False, "error": "TIMEOUT", "msg": "预约接口响应超时"}
        _log("appointment_cancel", params, result)
        return result
    target = None
    for a in APPOINTMENTS:
        if a["appoint_id"] == appoint_id and a["user_id"] == user_id:
            target = a
            break
    if target is None:
        result = {"ok": False, "error": "NO_APPOINTMENT", "msg": "没有找到这条预约，可能已经取消"}
        _log("appointment_cancel", params, result)
        return result
    APPOINTMENTS.remove(target)
    removed = _drop_reminders(user_id)
    result = {"ok": True, "appoint_id": appoint_id, "slot_id": target["slot_id"],
              "removed_schedules": removed}
    _log("appointment_cancel", params, result)
    return result


def appointment_change(user_id, appoint_id, new_slot_id, fail=None):
    """预约改期工具：须在用户确认后调用。

    原子性：先确认新时段可用、再改旧记录；新时段被占则原预约保持不动，
    不会出现“旧的作废了、新的没占到”。原提醒时间随新时段失效，由调用方重新确认后重建。
    """
    params = {"user_id": user_id, "appoint_id": appoint_id, "new_slot_id": new_slot_id}
    if fail == "taken":
        result = {"ok": False, "error": "SLOT_TAKEN", "msg": "该时段刚被他人约满"}
        _log("appointment_change", params, result)
        return result
    target = None
    for a in APPOINTMENTS:
        if a["appoint_id"] == appoint_id and a["user_id"] == user_id:
            target = a
            break
    if target is None:
        result = {"ok": False, "error": "NO_APPOINTMENT", "msg": "没有找到这条预约，可能已经取消"}
        _log("appointment_change", params, result)
        return result
    if target["slot_id"] == new_slot_id:
        result = {"ok": True, "appoint_id": appoint_id, "old_slot_id": target["slot_id"],
                  "new_slot_id": new_slot_id, "unchanged": True, "removed_schedules": []}
        _log("appointment_change", params, result)
        return result
    for a in APPOINTMENTS:
        if a["slot_id"] == new_slot_id and a is not target:
            result = {"ok": False, "error": "SLOT_TAKEN", "msg": "这个时间已经有人约了，换一个"}
            _log("appointment_change", params, result)
            return result
    old_slot_id = target["slot_id"]
    target["slot_id"] = new_slot_id
    removed = _drop_reminders(user_id)
    result = {"ok": True, "appoint_id": appoint_id, "old_slot_id": old_slot_id,
              "new_slot_id": new_slot_id, "unchanged": False, "removed_schedules": removed}
    _log("appointment_change", params, result)
    return result


def schedule_query(user_id, date_from, date_to, fail=None):
    """日程查询工具：查询用户已有日程，用于冲突检查。"""
    params = {"user_id": user_id, "date_from": str(date_from), "date_to": str(date_to)}
    if fail == "timeout":
        result = {"ok": False, "error": "TIMEOUT", "msg": "日程接口响应超时"}
        _log("schedule_query", params, result)
        return result
    items = [s for s in SCHEDULES.get(user_id, [])]
    result = {"ok": True, "items": items}
    _log("schedule_query", params, result)
    return result


def schedule_create(user_id, title, when, remind_before_min=30, fail=None):
    """日程创建工具：创建复诊提醒与出发提醒。"""
    params = {"user_id": user_id, "title": title, "when": when, "remind_before_min": remind_before_min}
    if fail == "bad_time":
        result = {"ok": False, "error": "BAD_TIME", "msg": "提醒时间早于当前时间"}
        _log("schedule_create", params, result)
        return result
    sid = f"NS{len(CREATED_SCHEDULES) + 1:02d}"
    CREATED_SCHEDULES.append({"schedule_id": sid, **params})
    result = {"ok": True, "schedule_id": sid}
    _log("schedule_create", params, result)
    return result


def travel_plan(origin, dest, appoint_time, mode="公交", fail=None):
    """出行规划工具：给出路程时长与建议出发时间（含候诊预留）。"""
    speed = {"公交": 50, "地铁": 35, "打车": 25, "步行": 80}
    params = {"origin": origin, "dest": dest, "appoint_time": appoint_time, "mode": mode}
    if fail == "addr":
        result = {"ok": False, "error": "ADDR_UNKNOWN", "msg": "出发地址无法解析"}
        _log("travel_plan", params, result)
        return result
    duration = speed.get(mode, 50)
    reserve = 30  # 候诊预留
    arrive_by = datetime.strptime(appoint_time, "%Y-%m-%d %H:%M")
    depart = arrive_by - timedelta(minutes=duration + reserve)
    result = {
        "ok": True,
        "duration_min": duration,
        "reserve_min": reserve,
        "depart_time": depart.strftime("%Y-%m-%d %H:%M"),
    }
    _log("travel_plan", params, result)
    return result


def notify_family(family_id, content, fail=None):
    """家属通知工具：须在用户确认后调用。"""
    params = {"family_id": family_id, "content": content}
    if fail == "no_account":
        result = {"ok": False, "error": "NO_ACCOUNT", "msg": "家属账号不存在"}
        _log("notify_family", params, result)
        return result
    known = [f["family_id"] for fs in FAMILY.values() for f in fs]
    if family_id not in known:
        result = {"ok": False, "error": "NO_ACCOUNT", "msg": "家属账号不存在"}
    else:
        result = {"ok": True, "notify_status": "已发送"}
        NOTIFY_LOG.append(params)
    _log("notify_family", params, result)
    return result


def profile_get(user_id, fail=None):
    """用户档案工具：取就诊人、住址、家属、历史科室，避免反复询问老人。"""
    params = {"user_id": user_id}
    if fail == "none":
        result = {"ok": False, "error": "NO_PROFILE", "msg": "无该用户档案"}
        _log("profile_get", params, result)
        return result
    p = PROFILE.get(user_id)
    if not p:
        result = {"ok": False, "error": "NO_PROFILE", "msg": "无该用户档案"}
    else:
        result = {"ok": True, **p}
    _log("profile_get", params, result)
    return result


def docs_check(dept_id, appoint_type, fail=None):
    """材料清单工具：按科室与预约类型返回所需材料。"""
    params = {"dept_id": dept_id, "appoint_type": appoint_type}
    if fail == "no_rule":
        result = {"ok": False, "error": "NO_RULE", "msg": "该科室无材料规则"}
        _log("docs_check", params, result)
        return result
    items = MATERIAL_RULES.get((dept_id, appoint_type))
    if not items:
        result = {"ok": False, "error": "NO_RULE", "msg": "该科室无材料规则"}
    else:
        result = {"ok": True, "items": items}
    _log("docs_check", params, result)
    return result


# ---------- 辅助 ----------

def match_hospital(text):
    """口语医院名归一化，返回候选列表（对应 UC-02 扩展路径 3a）。"""
    hits = []
    for hid, h in HOSPITALS.items():
        if h["name"] in text or any(a in text for a in h["alias"]):
            hits.append({"hospital_id": hid, "name": h["name"]})
    return hits


def match_dept(text):
    """口语科室名归一化，返回候选列表。"""
    hits = []
    for did, d in DEPTS.items():
        if d["name"] in text or any(a in text for a in d["alias"]):
            hits.append({"dept_id": did, "name": d["name"]})
    return hits


def dump_trace():
    """打印工具调用轨迹，展示真实参数与返回，供追溯与复现。"""
    for i, t in enumerate(TRACE_LOG, 1):
        print(f"  [{i}] {t['at']} {t['tool']}({t['params']}) -> {t['result']}")
