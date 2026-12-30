# HR工作台 · v1.2

面向销售团队的人事流程原型。HR 在同一网页办理招聘、入职和月考，主管可按月份和考核人查看员工表现。工作台用 Frappe HR 的申请人、录用单、员工、考核周期、目标和考评草稿保存业务数据。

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

## 范围

限虚构员工与 2026 年 11、12 月。销售 70%、回款 30% 及单项封顶仅为演示规则。原六人的 11 月走专用表格同步，其余支持按月设置目标。半年和年度需明示已审核的独立结果。AI 分析由人粘贴，核查与算分使用本地规则。

当前是本机共享人事测试账号。未连接真实钉钉、OA、内部知识库、T+ 或外部模型，未发布正式结果。勿录入真实人事资料或对公网开放。
