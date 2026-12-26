# -*- coding: utf-8 -*-
"""把 README 的事实口径对齐到现行文档（计划书3.1、附录A v0.6、用例真实编号、分工表）。"""
import io, os

p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")
s = io.open(p, encoding="utf-8").read()

pairs = [
    # 分工表：分支与成果位置对齐实际
    ("`docs/02`第2.1与2.6节、附录A | `feature/requirements` |",
     "`docs/02`第2.1、2.4契约、2.6节、附录A | `feature/docs-ch2` |"),
    ("`backend/agent.py`、`backend/api.py`、`docs/02`第2.2与2.4节、图2-1至图2-3 | `feature/agent-core` |",
     "`backend/agent.py`、`backend/api.py`、`docs/02`第2.2节与2.4节实现对照、图2-1至图2-3 | `feature/agent-core` |"),
    ("`frontend/`、`docs/02`第2.5节、图2-5、`docs/04` | `feature/frontend-ui` |",
     "`frontend/`、`docs/02`第2.5节、图2-6、`docs/04` | `feature/frontend-ui` |"),
    ("`backend/tools.py`、`docs/02`第2.3节、`tests/`、`docs/03`、`README.md`运行说明、附录B、附录D | `feature/testing` |",
     "`backend/tools.py`、`docs/02`第2.3节、图2-5、`tests/`、`docs/03`、附录B、附录D | `feature/testing` |"),
    # 技术栈：与计划书 3.1、设计说明 2.1.1 同口径
    ("| 大模型 | 通用大模型 API，仅负责槽位抽取与话术生成，不参与流程决策 |",
     "| 大模型 | 预留接入点，**当前未接入**；现阶段槽位抽取由规则解析完成，结果可复现 |"),
    ("| 前端 | Vue3 + Vite（待建） |",
     "| 前端 | 命令行（已实现）／Vue3 + Vite（规划，未落地） |"),
    ("| 部署 | Docker Compose（待建） |",
     "| 部署 | 本地 python 命令（已实现）／Docker Compose（规划，未落地） |"),
    # docs 目录补 02
    ("  01-需求规格说明.md     13条功能需求、10条非功能需求、6个用例规约\n",
     "  01-需求规格说明.md     13条功能需求、10条非功能需求、6个用例规约、图1-1用例图\n"
     "  02-软件设计说明.md     第2章：总体设计、功能模块、数据、接口、界面、安全与配置\n"),
    # 附录A 现状
    ("  附录A-需求追溯矩阵.md   FR与NFR逐条追溯（草稿，D补测试记录）\n",
     "  附录A-需求追溯矩阵.md   FR与NFR逐条追溯（v0.6，A维护，D提供用例记录）\n"),
    # 缺陷编号范围
    ("  缺陷登记.md            缺陷闭环记录（BUG-001~BUG-005，三位编号，与规则说明共用序号）\n",
     "  缺陷登记.md            缺陷闭环记录（BUG-001~BUG-006，三位编号，与规则说明共用序号）\n"),
    # 开发计划：真实用例编号
    ("| 第2段 | 12/28–1/3 | 确认页与事项卡片、TC-01至TC-16、NFT-01至NFT-10、用户手册初稿 |",
     "| 第2段 | 12/28–1/3 | 确认页与事项卡片、补齐 FR-04/07/09/11/12 用例、剩余六项非功能实测、用户手册初稿 |"),
]

miss = []
for old, new in pairs:
    if old not in s:
        miss.append(old[:45])
        continue
    s = s.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("未命中:", miss if miss else "无")
