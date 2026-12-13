# Orca 插件与原生适配

通过 Windows 上的 [Claudette](https://github.com/CarlCloud-dev/Claudette-Windows) 启动远端 Claude Code，在本机工作区执行工具操作。额度查询接入 Orca 原生 Claude 用量组件。

| Orca 版本 | 目录 | 用途 |
| --- | --- | --- |
| **1.4.309** | [Claudette](Claudette/) | Windows 原生 Claude 入口、用量查询、安装和恢复脚本 |
| 1.4.305 | [历史适配](https://github.com/CarlCloud-dev/Orca-Plugins/tree/7e7121dc01eada6f3b40df87d548b0c14b37a27c/Claudette) | 原生适配和恢复脚本 |
| 1.4.304 | [历史适配](https://github.com/CarlCloud-dev/Orca-Plugins/tree/7241f0f65c48b7a89cb048d0906b21d96fe3e63c/Claudette) | 原生适配和恢复脚本 |
| 1.4.301 | [历史适配](archive/1.4.301/) | 旧版原生用量补丁，供维护旧环境时查阅 |

## 使用前

1. 在本机安装并配置 Claudette，确认可以连接已登录的远端 Claude Code。
2. 查看 [安装与恢复说明](Claudette/README.md)。可在仓库根目录用 `.\Claudette\native\run.cmd status` 只读核对版本与适配状态。
3. 确认发行包匹配后，保存工作并退出 Orca 桌面端，再使用对应版本的脚本。安装会替换本机的 `app.asar` 并调整当前配置。保留安装脚本生成的本机备份，升级前先恢复原状。

这里只保存适配源码。Orca 程序、账号凭据、SSH 配置、用户数据库和安装备份由本机管理。历史目录保留了来自 Claudette 项目的[许可证](archive/1.4.301/LICENSE)。
