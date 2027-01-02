import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
import tools

def reset():
    tools.APPOINTMENTS.clear()
    tools.CREATED_SCHEDULES.clear()
    tools.NOTIFY_LOG.clear()
    tools.TRACE_LOG.clear()

def expect(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    return cond

ok = True
reset()

# 场景一：取消成功，提醒一并删除
b = tools.appointment_book("U01", "D2-2026-12-22-0930")
tools.schedule_create("U01", "复诊提醒", "2026-12-21 20:00", 0)
tools.schedule_create("U01", "出发提醒", "2026-12-22 08:10", 0)
c = tools.appointment_cancel("U01", b["appoint_id"])
ok &= expect(c["ok"] and c["removed_schedules"] == ["NS01", "NS02"], "取消成功且两条提醒被删：" + str(c))
ok &= expect(len(tools.APPOINTMENTS) == 0 and len(tools.CREATED_SCHEDULES) == 0, "取消后预约与提醒记录都为 0")
c2 = tools.appointment_cancel("U01", b["appoint_id"])
ok &= expect(not c2["ok"] and c2["error"] == "NO_APPOINTMENT", "重复取消返回 NO_APPOINTMENT")
ok &= expect("appointment_cancel" in [t["tool"] for t in tools.TRACE_LOG], "取消写入了 TRACE_LOG")

# 场景二：改约成功，预约号不变、槽位变了，提醒被清掉待重建
reset()
b = tools.appointment_book("U01", "D2-2026-12-22-0930")
tools.schedule_create("U01", "复诊提醒", "2026-12-21 20:00", 0)
ch = tools.appointment_change("U01", b["appoint_id"], "D2-2026-12-24-1400")
ok &= expect(ch["ok"] and ch["new_slot_id"] == "D2-2026-12-24-1400" and ch["old_slot_id"] == "D2-2026-12-22-0930",
             "改约成功：" + str(ch))
ok &= expect(tools.APPOINTMENTS[0]["appoint_id"] == b["appoint_id"] and tools.APPOINTMENTS[0]["slot_id"] == "D2-2026-12-24-1400",
             "预约号保持 AP001，槽位已更新")
ok &= expect(ch["removed_schedules"] == ["NS01"], "旧提醒被清掉，等重新确认后重建")

# 场景三：新时段被别人占了，原预约保持不动（原子性）
reset()
b1 = tools.appointment_book("U01", "D2-2026-12-22-0930")
b2 = tools.appointment_book("U09", "D2-2026-12-24-1400")
ch = tools.appointment_change("U01", b1["appoint_id"], "D2-2026-12-24-1400")
ok &= expect(not ch["ok"] and ch["error"] == "SLOT_TAKEN", "新时段被占返回 SLOT_TAKEN")
ok &= expect(tools.APPOINTMENTS[0]["slot_id"] == "D2-2026-12-22-0930", "原预约槽位没被改动")

# 场景四：改成同一时段，视为无变化，不误删提醒
reset()
b = tools.appointment_book("U01", "D2-2026-12-22-0930")
tools.schedule_create("U01", "复诊提醒", "2026-12-21 20:00", 0)
ch = tools.appointment_change("U01", b["appoint_id"], "D2-2026-12-22-0930")
ok &= expect(ch["ok"] and ch["unchanged"] and len(tools.CREATED_SCHEDULES) == 1, "同时段改约视为无变化，提醒保留")

# 场景五：取消后重新预约不复用旧号（避免撞号）
reset()
b1 = tools.appointment_book("U01", "D2-2026-12-22-0930")
b2 = tools.appointment_book("U09", "D2-2026-12-24-1400")
tools.appointment_cancel("U01", b1["appoint_id"])
b3 = tools.appointment_book("U09", "D2-2026-12-25-1000")
ids = [a["appoint_id"] for a in tools.APPOINTMENTS]
ok &= expect(len(ids) == len(set(ids)), "取消后新预约号不与现存记录重复：" + str(ids))

# 场景六：故障注入
reset()
b = tools.appointment_book("U01", "D2-2026-12-22-0930")
ok &= expect(not tools.appointment_cancel("U01", b["appoint_id"], fail="timeout")["ok"], "取消可注入超时")
ok &= expect(not tools.appointment_change("U01", b["appoint_id"], "X", fail="taken")["ok"], "改约可注入占用")

print("\n结果：" + ("全部通过" if ok else "有不通过项"))
