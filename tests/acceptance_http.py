"""接口联调验收（真 HTTP）：tests/acceptance_http.py

按《接口约定》第六节「联调验收」四项，对 backend/api.py 起真实 HTTP 服务逐项验收：
1. 三轮保留信息（意图 → 意图＋医院 → 意图＋医院＋科室）；
2. 否定回答不执行任何写操作（提交预约确认页回「先不办」，预约/提醒/通知一条不写）；
3. 过期确认返回 409（确认页改参数作废旧标识、用过的标识再回传）；
4. 两个会话互不串话（交错补全不串槽位、A 的 confirmation_id 不能用在 B 上）。

服务在进程内用 api._make_server 起 ThreadingHTTPServer（127.0.0.1 随机端口），
请求用 urllib 走真实 HTTP；因服务同进程，可直接核对 tools.APPOINTMENTS /
CREATED_SCHEDULES / NOTIFY_LOG 的写入条数。日期取运行当天（「下周三」按当天推算）。

运行：python tests/acceptance_http.py
"""

import json
import os
import re
import sys
import threading
import urllib.error
import urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))

import api  # noqa: E402
import tools  # noqa: E402

RESP_FIELDS = set(api.RESP_FIELDS)


def _reset_tools():
    tools.APPOINTMENTS.clear()
    tools.CREATED_SCHEDULES.clear()
    tools.NOTIFY_LOG.clear()
    tools.TRACE_LOG.clear()


def _snapshot():
    return (len(tools.APPOINTMENTS), len(tools.CREATED_SCHEDULES), len(tools.NOTIFY_LOG))


class Client:
    """最小 HTTP 客户端：只发 POST /api/chat，记请求次数。"""

    def __init__(self, url):
        self.url = url
        self.calls = 0

    def chat(self, session_id, message, confirmation_id=None):
        payload = {"session_id": session_id, "message": message, "confirmation_id": confirmation_id}
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.url, data=data,
                                     headers={"Content-Type": "application/json"}, method="POST")
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                status, body = r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            status, body = e.code, json.loads(e.read().decode("utf-8"))
        if status == 200:
            assert set(body) == RESP_FIELDS, f"200 响应字段不符：{sorted(body)}"
        return status, body


def _last_line(reply):
    return reply.strip().splitlines()[-1].strip()


def _open(cli, message="我想复诊"):
    st, r = cli.chat(None, message)
    assert st == 200 and r["state"] == "COLLECTING", r
    return r["session_id"], r


def _collect_to_plan(cli, sid, notify="要告诉"):
    """从「已填医院、科室」走到计划展示页：日期 -> 可否换日子 -> 是否陪同 -> 是否通知 -> 展示计划。"""
    st, r = cli.chat(sid, "下周三")
    assert st == 200 and r["options"] == ["可以换日子", "不能换"], r
    st, r = cli.chat(sid, r["options"][0])          # 可以换日子
    assert st == 200 and r["options"] == ["需要", "不用"], r
    st, r = cli.chat(sid, r["options"][1])          # 不用陪
    assert st == 200 and r["options"] == ["要告诉", "不用告诉"], r
    st, r = cli.chat(sid, notify)
    assert st == 200 and r["state"] == "PLANNING", r
    assert "这个安排行吗" in r["reply"] and r["options"] == ["行", "不用提醒", "不用告诉"], r
    return r


def _plan_to_book_confirm(cli, sid):
    """从计划展示页走到提交预约确认页：接受计划 -> 查号（下周三无号）-> 选备选日期（连带该日首个时段）。"""
    st, r = cli.chat(sid, "行")
    assert st == 200 and r["state"] == "CHECKING", r
    assert r["options"] and all(o.endswith("号") for o in r["options"]), r["options"]
    date_opt = r["options"][0]
    st, r = cli.chat(sid, date_opt)
    assert st == 200 and r["state"] == "CONFIRMING" and r["need_confirmation"] is True, r
    assert r["options"] == ["确认", "先不办"], r["options"]
    assert r["confirmation_id"] and r["card"] is None, r
    m = re.search(r"时间是(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})", r["reply"])
    assert m, r["reply"]
    return r, date_opt, m.group(1), m.group(2)


def _booked_confirm_session(cli):
    """新开一个会话并走到提交预约确认页，返回 (sid, 确认页响应, 备选日期选项, 预约日, 时段)。"""
    sid, _ = _open(cli)
    st, r = cli.chat(sid, "市第一人民医院")
    assert st == 200 and r["options"] == ["心血管内科", "内分泌科"], r
    st, r = cli.chat(sid, "心血管内科")
    assert st == 200, r
    _collect_to_plan(cli, sid)
    r, date_opt, date_iso, time_opt = _plan_to_book_confirm(cli, sid)
    return sid, r, date_opt, date_iso, time_opt


# ---------- 场景 1：三轮保留信息 ----------

def scenario_three_rounds(cli):
    sid, r1 = _open(cli)
    assert _last_line(r1["reply"]).startswith("您要去哪家医院"), r1["reply"]
    assert r1["options"] == ["市第一人民医院", "协和医院"], r1["options"]
    assert r1["plan"] == [] and r1["card"] is None and r1["need_confirmation"] is False
    assert r1["confirmation_id"] is None

    # 后续轮次走 fill() 逐项落槽：问出下一个问题即说明前面答过的槽位已保留
    st, r2 = cli.chat(sid, r1["options"][0])        # 市第一人民医院
    assert st == 200 and r2["session_id"] == sid and r2["state"] == "COLLECTING"
    assert _last_line(r2["reply"]) == "看哪个科室？", r2["reply"]
    assert r2["options"] == ["心血管内科", "内分泌科"], r2["options"]

    st, r3 = cli.chat(sid, r2["options"][0])        # 心血管内科
    assert st == 200 and r3["session_id"] == sid and r3["state"] == "COLLECTING"
    assert _last_line(r3["reply"]) == "您想哪天去？", r3["reply"]
    assert r3["plan"] == [] and r3["card"] is None
    return f"session={sid}；第1轮问医院，第2轮只问科室，第3轮只问日期，前两轮信息未丢"


# ---------- 场景 2：否定回答不执行任何写操作 ----------

def scenario_deny_no_write(cli):
    sid, r, date_opt, date_iso, time_opt = _booked_confirm_session(cli)
    cid = r["confirmation_id"]
    assert _snapshot() == (0, 0, 0), "确认页阶段不应有任何写入"
    plan_before = {p["name"]: p["status"] for p in r["plan"]}
    assert plan_before["号源查询"] == "已完成" and plan_before["提交预约（需确认）"] == "待执行", plan_before

    st, r = cli.chat(sid, "先不办", cid)
    assert st == 200 and r["state"] == "COMPLETED" and r["need_confirmation"] is False, r
    assert r["confirmation_id"] is None and r["options"] == [], r
    plan = {p["name"]: p["status"] for p in r["plan"]}
    assert plan["提交预约（需确认）"] == "已跳过" and plan["创建提醒（需确认）"] == "已跳过", plan
    assert plan["通知家属（需确认）"] == "已跳过" and plan["生成事项卡片"] == "已完成", plan
    card = r["card"]
    assert card is not None and set(card) == set(api.CARD_FIELDS), card
    assert card["appoint_id"] is None, card
    assert card["remind"] == "用户已取消" and card["notify_status"] == "未发送", card
    assert card["appoint_date"] == date_iso and card["appoint_time"] == time_opt, card
    assert card["transport"] == "公交", card
    assert _snapshot() == (0, 0, 0), f"拒绝后仍有写入：{_snapshot()}"

    st, body = cli.chat(sid, "确认", cid)           # 终态会话已移出：再请求 404
    assert st == 404 and body == api.ERR_SESSION_NOT_FOUND, (st, body)
    return f"session={sid}；{date_opt}（{date_iso} {time_opt}）确认页回「先不办」→ COMPLETED 出卡，预约/提醒/通知写入 0/0/0"


# ---------- 场景 3：过期确认返回 409 ----------

def scenario_stale_409(cli):
    sid, r, date_opt, date_iso, time_opt = _booked_confirm_session(cli)
    c1 = r["confirmation_id"]

    # 1) 确认页要求换时间（T11）：回 PLANNING，旧标识作废
    st, r = cli.chat(sid, "换一个时间", c1)
    assert st == 200 and r["state"] == "PLANNING" and r["need_confirmation"] is False, r
    assert r["confirmation_id"] is None, r
    assert _snapshot() == (0, 0, 0), _snapshot()

    # 2) 重新确认计划 → 重新查号选时段 → 新的确认页，标识与旧的不同
    r, date2, date_iso2, time2 = _plan_to_book_confirm(cli, sid)
    c2 = r["confirmation_id"]
    assert c2 != c1, (c1, c2)

    # 3) 回传已作废的旧标识 → 409，不写数据
    st, body = cli.chat(sid, "确认", c1)
    assert st == 409 and body == api.ERR_STALE_CONFIRMATION, (st, body)
    assert _snapshot() == (0, 0, 0), _snapshot()

    # 4) 用当前有效标识确认预约 → 200，预约写入，进入提醒确认页
    st, r = cli.chat(sid, "确认", c2)
    assert st == 200 and r["state"] == "CONFIRMING" and r["need_confirmation"] is True, r
    c3 = r["confirmation_id"]
    assert c3 and c3 not in (c1, c2), (c1, c2, c3)
    assert _snapshot() == (1, 0, 0), _snapshot()
    assert r["card"] is None, r

    # 5) 重复使用已用过的标识（c2 刚用过，c1 更早作废）→ 409
    for old in (c2, c1):
        st, body = cli.chat(sid, "确认", old)
        assert st == 409 and body == api.ERR_STALE_CONFIRMATION, (old, st, body)
    assert _snapshot() == (1, 0, 0), _snapshot()

    # 6) 提醒确认（c3）→ 写 2 条提醒，进入通知确认页（c4）；再重复回传 c3 → 409
    st, r = cli.chat(sid, "确认", c3)
    assert st == 200 and r["state"] == "CONFIRMING" and r["need_confirmation"] is True, r
    c4 = r["confirmation_id"]
    assert c4 and c4 not in (c1, c2, c3), (c1, c2, c3, c4)
    assert _snapshot() == (1, 2, 0), _snapshot()
    st, body = cli.chat(sid, "确认", c3)
    assert st == 409 and body == api.ERR_STALE_CONFIRMATION, (st, body)

    # 7) 通知确认（c4）→ COMPLETED，卡片十一字段齐全
    st, r = cli.chat(sid, "确认", c4)
    assert st == 200 and r["state"] == "COMPLETED" and r["need_confirmation"] is False, r
    card = r["card"]
    assert card is not None and set(card) == set(api.CARD_FIELDS), card
    assert card["appoint_id"] == "AP001" and card["remind"] == "已创建", card
    assert card["notify_status"] == "已发送" and card["transport"] == "公交", card
    assert card["duration_min"] == 50 and card["depart_time"].endswith("07:40"), card
    assert card["materials"] == ["医保卡", "身份证", "上次的化验单", "既往病历本"], card
    assert _snapshot() == (1, 2, 1), _snapshot()
    return (f"session={sid}；c1={c1} 改时间作废、c2={c2} 已用、c3={c3} 已用后均回 409；"
            f"最终 {date2}（{date_iso2} {time2}）预约 {card['appoint_id']} 完成")


# ---------- 场景 4：两个会话互不串话 ----------

def scenario_two_sessions(cli):
    sa, _ = _open(cli)
    sb, _ = _open(cli)
    assert sa != sb, (sa, sb)

    # 交错补全：B 说协和/内分泌，A 说市一院/心内科
    st, rb = cli.chat(sb, "协和医院")
    assert st == 200 and rb["session_id"] == sb and rb["options"] == ["心血管内科", "内分泌科"], rb
    st, ra = cli.chat(sa, "市第一人民医院")
    assert st == 200 and ra["session_id"] == sa and _last_line(ra["reply"]) == "看哪个科室？", ra
    st, rb = cli.chat(sb, "内分泌科")
    assert rb["session_id"] == sb and _last_line(rb["reply"]) == "您想哪天去？", rb
    st, ra = cli.chat(sa, "心血管内科")
    assert ra["session_id"] == sa and _last_line(ra["reply"]) == "您想哪天去？", ra

    # A 走到提交预约确认页
    _collect_to_plan(cli, sa)
    ra, _, _, _ = _plan_to_book_confirm(cli, sa)
    ca = ra["confirmation_id"]

    # B 接受计划 → 查号：B 的回复只出现协和/内分泌
    _collect_to_plan(cli, sb)
    st, rb = cli.chat(sb, "行")
    assert st == 200 and rb["state"] == "CHECKING" and rb["session_id"] == sb, rb
    assert "我先查一下协和医院内分泌科的号" in rb["reply"], rb["reply"]
    assert "市第一人民医院" not in rb["reply"] and "心血管内科" not in rb["reply"], rb["reply"]

    # 把 A 的 confirmation_id 用到 B 上 → 409，B 状态不变，A 仍可用自己的标识确认
    st, body = cli.chat(sb, "确认", ca)
    assert st == 409 and body == api.ERR_STALE_CONFIRMATION, (st, body)
    st, rb2 = cli.chat(sb, "1月1号")                # B 乱说日期不应影响 A
    assert st == 200 and rb2["session_id"] == sb, rb2
    st, ra2 = cli.chat(sa, "确认", ca)
    assert st == 200 and ra2["session_id"] == sa and ra2["state"] == "CONFIRMING", ra2
    assert _snapshot() == (1, 0, 0), _snapshot()

    # 日志侧（NFR-08）：两条会话的调用各记各的 session_id，seq 连续，user_text 非空，cost_ms 为数值
    logs = tools.TRACE_LOG
    assert logs and [r["seq"] for r in logs] == list(range(1, len(logs) + 1)), [(r["seq"], r["tool"]) for r in logs]
    assert {r["session_id"] for r in logs} == {sa, sb}, sorted({str(r["session_id"]) for r in logs})
    assert any(r["session_id"] == sa and r["tool"] == "appointment_search" for r in logs), logs
    assert any(r["session_id"] == sb and r["tool"] == "appointment_search" for r in logs), logs
    for r in logs:
        assert r["user_text"] and r["cost_ms"] is not None and r["cost_ms"] >= 0, r
        assert r["tool"] in ("appointment_search", "schedule_query", "profile_get", "docs_check",
                             "travel_plan", "appointment_book", "schedule_create", "notify_family"), r["tool"]
    a_logs = [r for r in logs if r["session_id"] == sa]
    b_logs = [r for r in logs if r["session_id"] == sb]
    return (f"A={sa}（市一院/心内科），B={sb}（协和/内分泌）；交错 4 轮不串槽位，A 的 {ca} 在 B 上回 409；"
            f"日志 {len(logs)} 条按 session_id 分开（A {len(a_logs)} 条 / B {len(b_logs)} 条），seq 1~{len(logs)} 连续")


def main():
    srv = api._make_server("127.0.0.1", 0)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/api/chat"
    cli = Client(url)
    today = date.today()
    print(f"POST {url}（进程内 ThreadingHTTPServer，真实 HTTP）；运行日期 {today.isoformat()}（周{'一二三四五六日'[today.weekday()]}）")
    scenarios = (
        ("1 三轮保留信息", scenario_three_rounds),
        ("2 否定回答不执行任何写操作", scenario_deny_no_write),
        ("3 过期确认返回 409", scenario_stale_409),
        ("4 两个会话互不串话", scenario_two_sessions),
    )
    try:
        for name, fn in scenarios:
            _reset_tools()
            info = fn(cli)
            print(f"[PASS] 场景 {name}：{info}")
        print(f"全部 4 个场景通过；共发出 {cli.calls} 次 POST /api/chat，均返回按《接口约定》预期的状态码。")
        return 0
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    sys.exit(main())
