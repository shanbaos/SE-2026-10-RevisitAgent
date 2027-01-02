# B 后端接口联调验收记录

## 范围与环境

- 验证对象：`backend/api.py`（分支 `feature/agent-api`：`f8ff58f` 的 HTTP 路由与 `confirmation_id` 绑定校验＋`23a2a13` 的 NFT-08 日志字段与确认页否定口径），对应《接口约定》v0.3 第六节「联调验收」四项。
- 方式：脚本 `tests/acceptance_http.py` 在进程内起 `ThreadingHTTPServer`（`127.0.0.1` 随机端口），用 `urllib` 发真实 `POST /api/chat`；服务与脚本同进程只为直接核对 `tools.APPOINTMENTS` / `CREATED_SCHEDULES` / `NOTIFY_LOG` 的写入条数（每个场景开始前清零这三个模拟列表）。
- 运行日期：**2027-01-01（周五）**。医院、号源、预约、提醒、通知均为 `tools.py` 模拟数据，**不是真实医院预约**。
- 日期按当天推算：`下周三` = 2027-01-06（周三，模拟号源无号）→ 备选 `1月5号`（周二 09:00）、`1月7号`（周四 14:00）、`1月8号`（周五 10:00）；设备选日期时连带该日首个时段一起选定（`_handle_no_slot` 的 `flat` 只带 `slots[0]`），所以选完备选日直接进提交预约确认页。

## 复现方法

在仓库根目录：

```sh
python tests/acceptance_http.py
```

执行后逐场景打印 `[PASS]`，末行给出请求总数；退出码 0 即全部通过。换日期运行脚本会按当天重新推算「下周三」，无需改脚本。

## 验收结果（2027-01-01 实跑）

```
POST http://127.0.0.1:53933/api/chat（进程内 ThreadingHTTPServer，真实 HTTP）；运行日期 2027-01-01（周五）
[PASS] 场景 1 三轮保留信息：session=S001；第1轮问医院，第2轮只问科室，第3轮只问日期，前两轮信息未丢
[PASS] 场景 2 否定回答不执行任何写操作：session=S002；1月5号（2027-01-05 09:00）确认页回「先不办」→ COMPLETED 出卡，预约/提醒/通知写入 0/0/0
[PASS] 场景 3 过期确认返回 409：session=S003；c1=C01 改时间作废、c2=C02 已用、c3=C03 已用后均回 409；最终 1月5号（2027-01-05 09:00）预约 AP001 完成
[PASS] 场景 4 两个会话互不串话：A=S004（市一院/心内科），B=S005（协和/内分泌）；交错 4 轮不串槽位，A 的 C01 在 B 上回 409
全部 4 个场景通过；共发出 53 次 POST /api/chat，均返回按《接口约定》预期的状态码。
```

## 逐项证据

**1. 三轮保留信息。** 轮 1「我想复诊」→ `state=COLLECTING`，末行问「您要去哪家医院…」，`options=["市第一人民医院","协和医院"]`，`plan=[]`、`card=null`、`need_confirmation=false`；轮 2「市第一人民医院」→ 同一 `session_id`，末行只问「看哪个科室？」，`options=["心血管内科","内分泌科"]`；轮 3「心血管内科」→ 末行只问「您想哪天去？」。后续轮次走 `Agent.fill()` 逐项落槽、不再回显“我先记下了”，所以“信息保留”的判据是**下一轮只问尚未填的槽位**（医院没记住会重问医院，科室没记住会重问科室）。

**2. 否定回答不执行任何写操作。** 走到提交预约确认页时：`state=CONFIRMING`、`need_confirmation=true`、`confirmation_id=C01`、`options=["确认","先不办"]`、`card=null`，写入计数 `0/0/0`。带 `C01` 回「先不办」→ HTTP 200、`state=COMPLETED`、`options=[]`、`confirmation_id=null`，计划末四项为 `提交预约（需确认）=已跳过`、`创建提醒（需确认）=已跳过`、`通知家属（需确认）=已跳过`、`生成事项卡片=已完成`；卡片为：

```json
{"hospital":"市第一人民医院","dept":"心血管内科","appoint_date":"2027-01-05","appoint_time":"09:00",
 "appoint_id":null,"materials":["医保卡","身份证","上次的化验单","既往病历本"],
 "depart_time":"2027-01-05 07:40","transport":"公交","duration_min":50,
 "remind":"用户已取消","notify_status":"未发送"}
```

写入计数仍为 `0/0/0`（预约 0、提醒 0、通知 0）；随后对同一 `session_id` 再请求 → `404 {"code":"SESSION_NOT_FOUND","reply":"会话已结束，请重新开始。"}`。

**3. 过期确认返回 409。** 确认页 `C01` 上带标识说「换一个时间」→ 200 `PLANNING`（T11，旧标识作废，`confirmation_id=null`）；重新「行」并选 `1月5号` → 新确认页 `C02≠C01`。此时回传 `C01` 说「确认」→ **409 `{"code":"STALE_CONFIRMATION","reply":"计划已变化，请重新核对。"}`**，写入计数仍 `0/0/0`。换有效 `C02` 确认 → 200，预约 `AP001` 写入（`1/0/0`），进入提醒确认页 `C03`；再回传 `C02`、`C01` → 均 409；`C03` 确认 → 写 2 条提醒（`1/2/0`），进入通知确认页 `C04`；回传 `C03` → 409；`C04` 确认 → 200 `COMPLETED`，卡片 `appoint_id=AP001`、`remind=已创建`、`notify_status=已发送`、`transport=公交`、`duration_min=50`、`depart_time=2027-01-05 07:40`、`materials` 四项，写入计数 `1/2/1`。

**4. 两个会话互不串话。** 并发两会话：A=`S004`（市第一人民医院／心血管内科），B=`S005`（协和医院／内分泌科），交错补全 4 轮后两者都只问「您想哪天去？」。A 走到提交预约确认页拿 `C01`；B 接受计划后查号的回复是「我先查一下**协和医院内分泌科**的号…」，不含「市第一人民医院」「心血管内科」。把 A 的 `C01` 用到 B 上 → 409；B 随后乱答「1月1号」不影响 A，A 用自己的 `C01` 确认 → 200、`session_id=A`、`state=CONFIRMING`，写入计数 `1/0/0`（只有 A 的一条预约）。

## 2027-01-02 复跑与 NFR-08 日志验证（`23a2a13`）

同一脚本在 `23a2a13` 上重跑：仍 **4/4 PASS、53 次 POST**；场景 4 增加了日志侧断言并写进 `[PASS]` 行——两条会话交错的 12 条 `TRACE_LOG` 按 `session_id` 分属 A（8 条）／B（4 条），`seq` 1～12 连续，每条 `user_text` 非空、`cost_ms` 为数值。

- `python tests/run_nft.py` → **NFT-01／02／08／09 四项全部达标**（NFT-08 六字段齐全：`tool`、`params`、`result`、`cost_ms`、`user_text`、`session_id`，另有 `seq` 序号；11 条记录）。
- `python backend/api.py selftest` → 12 场景全过；`sc_cancel_at_confirm` 按 01-02 口径改为「确认页说“不办了”→ T10 出卡（预约号未预约）、记 T10 不记 T19」（确认页上的否定词一律按拒绝本项处理，整体取消只在非确认页生效）。
- `python tests/run_tc.py` → 20/20 通过；`python backend/main.py demo` 跑通。
- `tests/artifacts/` 是测试侧（D）跟踪的产物，本次重跑改动已还原、未随分支提交；`NFT-08.txt` 的“达标”结论以运行 `run_nft.py` 的实际输出为准（由测试分支统一更新）。本脚本未覆盖确认页“不办了”一句，该句在 `api.py selftest` 的 `sc_cancel_at_confirm` 里验证。

## 同日回归

- `python backend/api.py selftest` → 12 场景全部通过（含 `sc_http` 真起服务冒烟 200/409/422/404）。
- `python tests/run_tc.py` → 20/20 通过；`python tests/run_nft.py` → NFT-01/02/09 达标，NFT-08 仍不达标（缺 `cost_ms`、`user_text`、`session_id`，排期 01-02；01-02 已补齐，见上一节）。

## 未覆盖与边界

- 只对应当前分支与运行日期；号源按星期确定性生成，换日期脚本自动重算，可重复运行。
- 未覆盖 T21～T23（取消／改约）：`appointment_cancel`/`appointment_change` 工具在远端所有分支都还查不到，`api.py` 未接。
- T15～T18 失败重试、T02/T19 中断、422 协议错误由 `api.py selftest` 打桩覆盖，不在本脚本内。
- 会话存内存，服务重启即清空；本记录只验证后端接口契约，前端联调见 C 的 `docs/C-前端联调记录.md`（其联调基于 `f8ff58f`）。
