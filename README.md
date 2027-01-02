# HR工作台 · v1.6.1

面向六大人力资源模块的融合工作台，支持 HR、管理层、主管与员工四种视角。统一首页、浅橙色视觉、经营与绩效分析、待办与日程、六个业务模块和本地智能助手。旧经典版链接自动进入融合版。

## 快速开始

Windows 安装 Python 3.11 或更高版本，在仓库根目录运行：

```powershell
py -m pip install -r code/requirements.txt
py -B code/standalone.py
```

浏览器打开 [HR工作台](http://127.0.0.1:18974/#desk)。首次启动生成虚构样例，已提交的业务保存在本机 `work/fusion/workbench.sqlite3`。

Mac 可以下载 [HR-Workbench-macOS-v1.6.1.zip](https://github.com/Qiu-lin-8/cy-hr-workbench/releases/download/v1.6.1/HR-Workbench-macOS-v1.6.1.zip)，完整解压后双击「启动 HR工作台.command」。包内包含 Apple 芯片和 Intel 两种 Python 运行环境。源码方式运行 `bash code/start-mac.command`。首次使用需要联网安装依赖。新版本使用 `~/Library/Application Support/CY-HR-Fusion068/` 独立演示数据目录，旧版目录可以继续保留。离线包未经 Apple 签名和公证。详见 [使用说明](code/mac-readme.txt)。

## v1.6.1 原始简历

招聘候选人详情新增原件查看和下载。批量导入时自动保留 TXT、DOCX 或文字版 PDF 原文件，历史候选人可补传。PDF 支持浏览器原件预览，其他格式显示原件文字并可下载。原件仅 HR 可访问并保存在本机数据库。独立演示库内置待面试候选人方晴的虚构 PDF 示例，升级时遇到已保存的原件予以保留。

## v1.6.0 功能

- 六个模块串联招聘、入职、档案、培训、考评、激励、工资复核和员工关系，支持历史版本和异常拦截。
- 经营概览支持销售实绩表导入、管理层交 HR、退回重交、核对后生成待复核考评，依据变更触发激励复核。
- 绩效、人效和成本分析支持筛选、图表下钻、来源回溯、岗位方案和激励试算。
- 待办与日程合并入口，业务待办与个人安排各自保存。工作台保留摘要卡及交互。
- 本地 AI 助手按角色读取可见记录，支持绩效问答、追问、简历证据与面试辅助。Windows 中文语音识别需要另行配置匹配的本机模型和运行时。公开源码及 Mac 包可导入转写文本。
- 独立演示使用 SQLite，支持本机账号模式、操作记录、月报存档与跨页刷新。Frappe HR 适配层在专用隔离站点通过联测。

## 开发与验证

运行 `py -B code/test_core.py`、`py -B code/test_period_import.py` 检查基础规则。浏览器测试需安装 Node.js、playwright-core 和 Chrome，执行 `py -B code/test_preview.py`。另有 AI 助手、日程、交表和账号测试。参见 [开发与联测](docs/development.md)。

公开仓库使用虚构业务数据，系统尚未获得客户钉钉、OA、T+、知识库及外部生成式模型授权。此版本用于本地验证，客户正式环境需要独立权限、真实业务映射与验算。

---

以下为历史版本说明。

## v1.5 跨年办理与绩效看板

[本机工作台](http://127.0.0.1:18965/#desk) · [绩效看板](http://127.0.0.1:18965/#dashboard) · [开发与联测](docs/development.md)

- 本机月度范围为 2026 年 11 月至 2027 年 2 月。HR 和管理层在「各月复核进度」点击月份，可核对已复核人数、已发布人数和当月明细。已确认名单优先，缺名单按在职样本统计。未考评月份不补零分。
- [编制](code/frappe15/cy_hr/staffing.py) 支持 HR 勾选上月岗位并附本月凭据，原单持续跟进。管理层可从往月未验收交办回到原始月份，月度简报保留相应提醒。
- [考评](code/frappe15/cy_hr/performance.py) 与人员范围按生效月份取主管。更换主管后保留旧月份的历史。跨年、二月月末和手机端验收见本机 `output/HR工作台_v1.5_跨年验收.md`。

## v1.4 六模块联测

[打开本机工作台](http://127.0.0.1:18965/#desk)。按 2026 年 11 月、12 月两个演示月份操作。详细步骤见本机 `output/HR工作台_v1.4_六模块验收.md`。

- [交办与验收](code/frappe15/cy_hr/followup.py) 从已登记的待办发起。先处理原事项，再提交回执。月度简报支持下载 Markdown。
- [人事异动](code/frappe15/cy_hr/moves.py) 支持核实部门、调岗和离岗交接。离岗月为在本机不再计入在岗的首月，保留历史月份及原生档案。
- [员工反馈](code/frappe15/cy_hr/feedback.py) 绑定已发布版本。待核实的疑问会暂停对应激励与工资核对。考评支持百分制分项和方案筛选。
- [营销核查任务](code/frappe15/cy_hr/audit.py) 由 HR 预览并确认月份后保存，追踪批号、行号、异常类别和处理凭据。换版重核。工资仅核对原单与实发数，福利和调薪登记原单状态。没有发薪或外部写入。
- 同岗多申请、跨月补员、多期课程、关联复训、合同续签与回访复查复用下面的模块和本机实例。业务方案尚需客户以脱敏结算月核准。

## v1.3 基础路径

从工作台选 2026 年 12 月，切换管理层，查看部门缺口、交办原申请，再切到 HR 接收和办理。本人视角只能看自己的档案与已发布记录。演示数据会在本机保留，角色由使用者切换，仅适合隔离演示环境。页头标识从本机可选图片读取，缺图时显示文字。点标识可返回当前视角首页。

- [业务总览](code/hub.js) 展示按当月在岗统计的岗位、交办进度以及同方案且两月已复核的人员变化。没有编制或上月结果时单独说明。
- [编制与申请](code/frappe15/cy_hr/staffing.py) 按月、部门、岗位核对名额。允许同单多名候选人，录用后仍待到岗。报到时保存档案及岗位并更新回执。
- [带教与回访](code/frappe15/cy_hr/development.py) 分开保存计划、完成、胜任反馈、首次回访和下一步。转正登记需要已有原单。
- [岗位考评](code/frappe15/cy_hr/performance.py) 支持独立登记新岗位原表的百分制总分，复核后由 HR 发布。[激励核对](code/frappe15/cy_hr/incentives.py) 要求差额有凭证，考评更正后须重审。管理层仅看进度。
- [核对激励原表](code/bonus_sheet.py) 仅供 HR 在本机读取特定结构的 Excel。保留超百分原值、源行、缺项及批注，核对可见分项。未自动绑定员工，不发薪。

测试依赖既有本机演示站点、Playwright 和 Chrome。在项目根目录用该站点 Python 环境依次运行。事务脚本使用专用站点，执行时避免同时办理业务。

```powershell
$python = 'work/frappe15/env/Scripts/python.exe'
& $python -B code/frappe15/test_modules_journey.py
& $python -B code/frappe15/test_modules_browser.py
& $python -B code/frappe15/test_staffing_journey.py
& $python -B code/frappe15/test_learning_journey.py
& $python -B code/frappe15/test_followup.py
& $python -B code/frappe15/test_operations_browser.py
& $python -B code/frappe15/test_marketing_audit.py
& $python -B code/frappe15/test_analytics.py --live
& $python -B code/frappe15/test_hub.py
& $python -B code/test_bonus_sheet.py
```

[演示案例脚本](code/frappe15/seed_modules.py) 仅供已初始化的本机专用测试站点。默认校验后回滚，显式传入 `--install` 才写入独立的虚构样例，已安装时跳过。请勿对客户环境运行。操作步骤和截图见本机 `output/HR工作台_v1.3_六模块验收.md`。

## 早期独立样稿

本机 `output/HR工作台_六大模块与深化顺序_方向稿.md` 与 `output/HR工作台_六大模块联动样稿.html` 供内部评审。用浏览器打开样稿，管理层可点「请 HR 跟进已有申请」，切换到 HR 经办，沿用原单依次办理到岗、带教和回访。另一条演示从主管考评回执走到激励对账。数据均为虚构，进度只保留在当前标签页。这两个评审文件未随仓库分发。下方的运行版已实现六模块的首轮业务办理，实际试用请打开统一工作台。

## 本机试用

完整环境已配置的 Windows 电脑可运行项目内的 `output/启动词元人力工作台.cmd`，进入 [统一工作台](http://127.0.0.1:18965/#desk)。仓库只提供自研代码和测试，不包含本机站点、账号、数据库、客户资料、运行包和本地演示文件。

| 入口 | 可以验证的操作 |
| --- | --- |
| [工作台](http://127.0.0.1:18965/#desk) | 切换 HR、管理层、主管和员工演示视角，点进度和待办回到同一份业务记录 |
| [绩效看板](http://127.0.0.1:18965/#dashboard) | 切换月份、部门、考核人和排序指标，点分段筛人，查看目标、实绩、封顶计分和凭据。未出分项不参与平均和排名 |
| [招聘入职](http://127.0.0.1:18965/#hiring) | 保留原申请号、简历与原工具分析，高亮引文，保存面试清单与逐条答复，记录录用，办理入职 |
| [员工档案](http://127.0.0.1:18965/#employees) | 从时间线追溯来源、培训、按期生效的岗位和考核关系、月度目标和独立导入的半年与年度结果 |
| [绩效考核](http://127.0.0.1:18965/#reviews) | 设定目标、录入实绩、回读草稿、复核、更正并留存版本。支持核对本地规则摘要、HR 发布给本人，更正后重新复核，保留已发版本 |
| [表格复核](http://127.0.0.1:18965/#home) | 导入单月工作簿，检查异常与源行，可在月度经营 G 列附原表得分比对差异，导出复核表或脱敏清单。有效记录可手动带入同月考评 |

## v1.2 补充验收

1. 在 HR 工作台选择 11 月，打开「应考名单」下载当月虚构模板。上传后先核对名单内外和源行。确认才写入 Frappe，重复名单不新增版本。旧名单保留确认时的姓名和考核人。没有名单时按在职样本展示。
2. 管理层在绩效看板点考核人对应的阶段人数，再点姓名查看凭据。可选应考、全部在职或名单外。主管只能看到本人负责期间的员工。员工视角不接收应考名单或内部意见。
3. HR 在同月工作台核对名单与月报的工号、姓名、业务员编号和考核人。点表格复核的「导入数据」，选一份本地 Excel，确认前可按工号看前后差异。取消后保留当前表和复核标记。
4. 在表格页搜索工号或姓名，点「批量复核」，勾选已核实的行。已配置人事后台时，打开及提交均读取当月名单。存在名单时排除名单外和映射冲突。人事后台断连时可逐行核对。批量操作只标记当前工作簿。换表、改权重后需要重新复核。
5. 进入招聘入职，点原申请号下方的按钮查看同单候选人，登记下一位时只沿用申请号。原工具分析含多处引用时，可逐条核对匹配情况。部分吻合或缺失不自动引用。

同一标签页刷新可续办仍有效的临时月报。浏览器只为续办保存临时标识，不保存工作簿内容。网页服务最多保留最近 12 个批次，重启后清空。已入档记录另存于本机 Frappe。确认导入虚构模板会改变当月统计范围，试用时可先预览再取消。

补充说明和实测图见项目本机 `output/HR工作台_v1.2_名单与复核验收.md`。

## 复演与集成边界

- 本机交付文件为 `output/HR工作台_v1.2_四项P0验收.md` 和 `output/销售月考_原表分差样例_v1.2.xlsx`。项目内另有完整启动器、产品文档和截图，未上传仓库。
- 视角由本地演示者自由指定。网页向 `/view` 请求临时视角，后续业务操作使用 `X-View`。切换后旧令牌失效。[角色范围](code/frappe15/cy_hr/access.py) 决定能读的月份、人员和字段，表格导入导出只向 HR 开放。这不是生产登录或企业身份验证。
- [发布记录](code/frappe15/cy_hr/release.py) 依赖本机考评版本、来源和人工复核。原生考评始终保留为草稿，员工页只下发已发布的个人版本。演示发布不发送消息。部门和岗位使用 [生效记录](code/frappe15/cy_hr/career.py)，未知部门不分配。
- 复用入口保留原申请号、培训记录和按月导出的 Excel。正式接入需另行验证钉钉免登、组织权限、OA 流程、内部知识库与 T+ 个人明细。只有主管汇总时不生成个人分数。

## 从代码运行表格复核

在 Python 3.11 虚拟环境中，从仓库根目录执行以下命令。

```powershell
python -m pip install -r code/requirements.txt
python -B code/test_core.py
python -B code/test_period_import.py
python -B code/server.py
```

打开 [表格复核](http://127.0.0.1:18965/#home)。可直接用内置虚构表格试算。部分页面依赖已初始化的 HR 后台，单独启动网页服务时会提示后台未连接。

## 完整环境与测试

- 本机使用 Frappe 15.131.0、ERPNext 15.129.0、HRMS 15.64.13、MariaDB 和 Redis。网页服务监听 127.0.0.1 的 18965 端口，后台使用 18966。Windows 兼容层仅供隔离演示。
- [网页接口](code/server.py) 经 [本机适配器](code/frappe_client.py) 调用 [cy_hr 扩展](code/frappe15/cy_hr/flow.py)。在已部署本地站点中使用 [初始化脚本](code/frappe15/prepare_flow.py) 准备补充记录表。凭据仅保存在本机 work 目录。
- [身份映射](code/frappe15/test_ding_bridge.py) 和 [表格校验](code/test_core.py) 可离线回归。完整测试另需 requests、Playwright 及 Chrome。[看板](code/frappe15/test_dashboard.py)、[工具入口](code/frappe15/test_tools.py) 和 [月报带入](code/frappe15/test_prefill.py) 读取已有演示记录。
- [招聘到月考](code/frappe15/test_lifecycle.py)、[浏览器办理](code/frappe15/test_ui_flow.py)、[定期调整考核人](code/frappe15/test_transfer.py)、[招聘证据](code/frappe15/test_recruit_evidence.py) 和 [历史入档](code/frappe15/test_archive.py) 会在专用演示站点保留虚构数据。[草稿同步](code/frappe15/test_workbench.py) 临时调整并还原原有 0012 的 11 月草稿，请单独执行。

## v1.2 验收

在项目根目录使用配置好本地站点的 Python 环境。浏览器测试使用 Playwright 与本机 Chrome。先确认两个端口属于本项目。

- [权限边界](code/frappe15/test_scope.py)、[四角色页面](code/frappe15/test_desk.py)、[降级和写入失败](code/frappe15/test_boundaries.py)、[员工时间线](code/frappe15/test_growth.py) 和 [辅助核查](code/frappe15/test_assist.py) 分别检查对应功能。
- [绩效交互](code/frappe15/test_analytics.py) 带 `--live` 增加本机站点的实际月份、主管与图表核对。
- [招聘到两次发布](code/frappe15/test_journey.py) 会在专用演示站点创建或续办虚构员工 0126。[缺回款到复核](code/frappe15/test_sheet_release.py) 会核对 0034 的来源并保留其已复核状态。测试依赖既有演示站点和预设样例，运行前请阅读脚本头部说明。

- [应考名单](code/frappe15/test_roster.py)、[考核人下钻](code/frappe15/test_owner_progress.py)、[多引文核查](code/frappe15/test_claims.py) 和 [换表预览](code/frappe15/test_compare.py) 可离线验证。
- [千行月报测试](code/frappe15/test_batch_limit.py) 用独立批次核对 1,000 行边界、超限拒绝、并发重复提交和导出结果，不写入员工档案。
- [名单事务测试](code/frappe15/test_roster_transaction.py) 在本机专用演示站点用一个独立事务核实两版名单、主管可见范围、批量拦截和回读，结束后回滚。使用独立回环端口，执行期间避免同时办理业务。[月报续办测试](code/frappe15/test_worksheet.py) 运行于 11 月尚未确认名单的演示基线，只改测试会话中的临时表格。

## 范围

限虚构员工，月度覆盖 2026 年 11 月至 2027 年 2 月。销售 70%、回款 30% 及单项封顶仅为演示规则。原六人的 11 月走专用表格同步，其他原生销售演示岗支持按月设置目标。通过编制建立的其他岗位按原表登记月评。半年和年度需明示已审核的独立结果。AI 分析由人粘贴，核查与算分使用本地规则。

Windows 站点使用本机共享人事测试账号，Mac 独立演示使用本机 SQLite。未连接真实钉钉、OA、内部知识库、T+ 或外部模型，未发布正式结果。勿录入真实人事资料或对公网开放。
