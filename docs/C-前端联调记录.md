# C 前端本地接口联调记录

## 范围与环境

使用 C 的 `feature/frontend-ui` 与 B 的接口分支在本机进行真实 HTTP 联调。C 在 `f8ff58f` 上完成下述流程；A 评审时在前端 `328cc12` 与 `feature/agent-api` 的 `4914b52` 上复跑通过。后端的医院、号源和预约均为模拟数据，截图中的预约不是实际医院预约；测试结果仅适用于各次运行的版本和场景，不能代替正式验收。

## 已验证的流程

浏览器进入首页，点击“我想复诊”，依次填写医院、科室、日期及其他选项；查看计划后选择备选日期，再分别确认预约与提醒，最后打开单独查看事项卡。浏览器自动化检查了各轮会话标识和确认标识、第三个备选项可见、事项卡字段和最终完成状态。一次完整运行通过；两个确认均由测试脚本明确输入“确认”，没有自动重发。

![本地模拟后端联调的事项卡](截图/事项卡本地接口联调.png)

上图由本地接口联调测试生成，数据完全模拟，不作为真实预约成功或正式验收的证明。

## 复现方法

在仓库根目录，将 B 的接口代码复制到临时目录，避免覆盖 C 的工作区：

```sh
mkdir -p /tmp/revisit-api-integration
git fetch origin
git archive origin/feature/agent-api backend | tar -x -C /tmp/revisit-api-integration
python3 /tmp/revisit-api-integration/backend/api.py serve 8000
```

另开终端，启动前端：

```sh
cd frontend
npm ci
npm run dev
```

浏览器测试需本机 Playwright 和浏览器；先启动上述两个服务，再运行 `node tests/ui-integration.cjs`。若 Playwright 不在项目内，设置 `PLAYWRIGHT_MODULE` 为其安装路径；若需指定浏览器，设置 `BROWSER_EXECUTABLE`。非默认前端地址可通过 `FRONTEND_TEST_URL` 指定。测试会覆盖本记录引用的联调截图。

## 后续工作

此记录不代表全部需求已验收。B 在 PR #11 的 `1e740ba` 上报告已完成拒绝预约、过期标识与多会话隔离等后端 HTTP 验收；前端仍需在接口合并后针对最终版本复测。A 发现无确认标识的确认可能触发写操作，后端须强制校验绑定；前端对过期计划的提示和常见短语拦截不构成安全边界。还需完成长内容、不同浏览器和一屏展示验收，并将 2.5 节并入主设计说明。
