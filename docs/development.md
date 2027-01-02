# HR工作台开发与联测

## v1.6.0 独立演示

在项目根目录运行 `py -m pip install -r code/requirements.txt` 以及 `py -B code/standalone.py`，默认端口 18974。旧 layout=classic 链接自动进入融合版。浏览器测试使用独立临时数据库，需 Chrome、Node.js 和 playwright-core。

Frappe 隔离联测需要已经安装的专用本机演示站点。在 Windows 上可设置 HR_FRAPPE_BASE 指向该站点的 work/frappe15 目录，然后用其 Python 虚拟环境执行 `code/frappe15/fusion_site.py --check`。原站点须关闭以便复制数据，隔离副本使用不同目录及端口，测试后回滚。

## 原版 Frappe HR 复核入口

仓库包括网页服务、表格复核、Frappe HR 适配层与测试。数据库、站点配置、客户资料、凭据、品牌图片及本机交付文件保留在原电脑。缺图时显示文字标识。开发者使用隔离数据，不要复制客户的账号或站点。

在仓库根目录用 PowerShell 执行以下命令。独立复核只需要 Python 3.11 和项目列出的依赖。若 Windows 的 py 启动器找不到已装的 Python 3.11，可将首行的 `py -3.11` 换成 `& '本机 Python 3.11 的完整路径'`。已在运行完整工作台时跳过最后一行。

```powershell
py -3.11 -m venv work/review-env
$python = 'work/review-env/Scripts/python.exe'
& $python -m pip install -r code/requirements.txt
& $python -B code/test_core.py
& $python -B code/test_period_import.py
& $python -B code/server.py
```

在 [表格复核](http://127.0.0.1:18965/#home) 核对内置虚构样表、异常行、来源及导出结果。未配置站点时，人员、名单和考评保存等依赖后台的操作不可用。网页服务重启会清空临时导入及预览。

## 已初始化的专用演示站点

站点版本与运行条件见 [项目说明](../README.md)。先确认当前电脑上已经独立配置好 MariaDB、Redis、Frappe、ERPNext、HRMS、cy_hr、扩展表及虚构员工。以下命令只适用于已配好运行环境的本机，无法从空目录安装站点。

```powershell
$site = 'work/frappe15/env/Scripts/python.exe'
& $site -B code/frappe15/services.py --web --workbench
```

- 网页入口使用 127.0.0.1 的 18965 端口，后台使用 18966。仅在隔离环境运行。演示角色允许自行切换，不能用于生产授权。
- [网页服务](../code/server.py) 检查视角，按请求调用 [站点适配器](../code/frappe_client.py)。[业务入口](../code/frappe15/cy_hr/flow.py) 处理授权和写入，[投影](../code/frappe15/cy_hr/access.py) 决定当期可见字段。
- [月份范围](../code/frappe15/cy_hr/calendar_scope.py) 与 [看板](../code/analytics.js) 的演示月份要一致。新增月份时同步检查日期边界、历史归属、可见名单、统计口径和专用表格月份限制。

## 验收顺序

需已配置的本机站点、原始演示基线、Playwright 与 Chrome。单独执行事务脚本，执行期间暂停其他写入，检查退出码和回滚结果。不要在生产站点运行。

```powershell
$site = 'work/frappe15/env/Scripts/python.exe'
& $site -B code/frappe15/test_review_periods.py
& $site -B code/frappe15/test_rollover.py
& $site -B code/frappe15/test_rollover_browser.py
& $site -B code/frappe15/test_analytics.py --live
```

先看管理层的月度复核进度，再点击月份复查人数，最后切换到主管和员工核实权限。历史未结交办须回原月份处理。空白月份保持缺失，不填上月绩效。
