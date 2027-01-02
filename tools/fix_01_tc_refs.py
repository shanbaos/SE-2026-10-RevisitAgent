# -*- coding: utf-8 -*-
"""修正 01 第1.8节速查表引用的不存在的测试用例编号，并更新版本号。"""
import io, os, sys

p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "docs", "01-需求规格说明.md")
s = io.open(p, encoding="utf-8").read()

pairs = [
    ("| FR-02 | UC-02 | 2.2 信息补全模块 | TC-03、TC-04 |",
     "| FR-02 | UC-02 | 2.2 信息补全模块 | TC-02、TC-03 |"),
    ("| FR-03、FR-04 | UC-03 | 2.2 任务计划模块 | TC-05、TC-06 |",
     "| FR-03、FR-04 | UC-03 | 2.2 任务计划模块 | TC-04（计划生成）、TC-06（改期） |"),
    ("| FR-05、FR-08 | UC-04 | 2.2 号源与日程模块 | TC-07、TC-08 |",
     "| FR-05、FR-08 | UC-04 | 2.2 号源与日程模块 | TC-05（无号源）、TC-06（冲突） |"),
    ("| FR-06、FR-10、FR-11 | UC-05 | 2.2 确认与执行模块 | TC-09至TC-12 |",
     "| FR-06、FR-10、FR-11 | UC-05 | 2.2 确认与执行模块 | TC-07、TC-08、TC-08a、TC-09 |"),
    ("| FR-07、FR-09 | UC-03 | 2.2 办事辅助模块 | TC-13 |",
     "| FR-07、FR-09 | UC-03 | 2.2 办事辅助模块 | 无独立用例【待补】 |"),
    ("| FR-12 | UC-03 | 2.2 结果汇总模块 | TC-14 |",
     "| FR-12 | UC-03 | 2.2 结果汇总模块 | 无独立用例【待补】 |"),
    ("| FR-13 | UC-06 | 2.6 安全与边界模块 | TC-15、TC-16 |",
     "| FR-13 | UC-06 | 2.6 安全与边界模块 | TC-10 |"),
    ("| NFR-01至NFR-10 | 全部 | 2.6 安全与配置设计 | NFT-01至NFT-10 |",
     "| NFR-01至NFR-10 | 全部 | 2.6 安全与配置设计 | NFT-01、NFT-02、NFT-08、NFT-09（其余待前端） |"),
    ("| 编制：赵逸静（A 需求与架构，2405110069）｜版本 v2.0｜2026-12-18 |",
     "| 编制：赵逸静（A 需求与架构，2405110069）｜版本 v2.1｜2026-12-25 |"),
]

miss = []
for old, new in pairs:
    if old not in s:
        miss.append(old[:40])
        continue
    s = s.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("未命中:", miss if miss else "无")
