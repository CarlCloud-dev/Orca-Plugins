# Claudette for Orca · Windows

在 Windows 工作区使用 Orca 原生 Claude 入口。Claudette 在本机执行工作区操作，通过已有 SSH 配置调用远端已登录的 Claude Code。用量由同一套 Claudette 查询。

## 安装原生适配

1. 先在 Windows 安装并配置 Claudette。确认本机能正常连接远端 Claude Code。安装脚本使用 `%LOCALAPPDATA%\Programs\Claudette-Windows\claudette.exe` 和 `%LOCALAPPDATA%\Claudette-Windows\config.toml`。
2. 在 Orca 选择 Windows 主机运行环境和系统默认 Claude 账号，打开底栏。保存工作，从托盘退出 Orca 桌面端。安装与恢复脚本通过 PowerShell 7 核对进程路径和启动参数，允许独立的终端守护进程和崩溃报告进程继续运行。若仍有拦截，提示会列出需要核对的 PID。
3. 双击 [一键安装.cmd](一键安装.cmd)。脚本优先从 Windows 常见安装目录定位 Python 和 Node.js，也支持 Python 启动器和 PATH。建议 Python 3.11 以上、Node.js 22 以上。用当前 Windows 用户执行即可。
4. 重新打开 Orca。通过原来的 **Claude** 入口新建 Windows 本地聊天或终端。点击原生用量组件的刷新按钮，在详情中查看 Claudette 的 5 小时、每周和 Fable 额度。只显示账号实际返回的额度窗口，倒计时和已用/剩余切换由 Orca 原生界面处理。

安装范围为 Windows 用户安装版 Orca **1.4.304** 的指定发行包，默认程序目录为 `%LOCALAPPDATA%\Programs\orca`。原生适配脚本会替换本机的 `resources\app.asar`。Orca 更新可能覆盖这部分改动。

## 安装动作和恢复

- 安装脚本核对原版 SHA-256、Electron 归档策略、界面资源、源码定位点和 JavaScript 语法。它把适配后的后端和桌面界面资源写入同一份新归档，保留原版外部资源。
- 当前活动配置中的 `agentCmdOverrides.claude` 指向已安装的 Claudette。脚本按需启用 Claude 和它的状态栏项，关闭本地 Claude OAuth 额度轮询。这些设置使用 Orca 退出后的本地 `profile-state.db` 事务写入，并更新相应校验值和修订号。
- 适配代码位于当前 Orca 安装中。它只在 Windows 主机使用指定的 Claudette 启动路径且未选择托管账号时接管原生 Claude 额度查询。内部 ID 仍为 `claude`，其他配置若也满足这些条件，同样会启用该查询方式。
- 原版程序归档和设置变更记录存放在 `%LOCALAPPDATA%\Claudette-Windows\orca-claudette\1.4.304`。保留此目录。在同一活动配置下完全退出 Orca，双击 [恢复原状.cmd](恢复原状.cmd) 即可还原。安装前已指向 Claudette 的入口，回退后仍指向 Claudette。
- 如果安装被中断，在同一版本、同一配置下重新运行安装或恢复脚本。遇到未知归档，脚本会停止。升级 Orca 前建议先恢复原状，升级后按新版代码重新核对适配。请勿用旧归档覆盖新版应用。

只读查看版本、适配状态和待调整设置，打开此目录的 PowerShell 后执行

```powershell
.\native\run.cmd status
```

## 原生用量显示

Claudette 向原生 Claude 组件提供 5 小时、每周和 Fable 额度。Orca 1.4.304 在精简模式且未自定义格式时，选取已用比例最高的一项。选择「剩余」时，底栏显示该项的剩余百分比。点击原生用量组件可查看各项明细。

## 源码入口

| 文件 | 用途 |
| --- | --- |
| [native/install.py](native/install.py) | 版本状态、退出检查、配置事务、安装和恢复 |
| [native/archive.py](native/archive.py) | 1.4.304 专用后端查询路径、桌面标签与归档校验 |
| [native/claudette-rate-limits.cjs](native/claudette-rate-limits.cjs) | 将 Claudette 的读取结果交给原生 Claude 用量组件 |
| [native/usage-transport.cjs](native/usage-transport.cjs) | 通过 Claudette 调用 `initialize`、`get_usage` 并转换额度字段 |

适配新版本时，先从原版归档重新定位入口、逐项核对账号选择和刷新逻辑，再更新版本、文件路径与哈希。保留系统默认、托管账号、WSL 和其他 provider 的边界。
