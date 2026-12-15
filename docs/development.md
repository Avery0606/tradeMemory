# TradeMemory 开发手册

[项目首页](../README.md) · [使用手册](guide.md) · [设计规范](design/README.md) · [开发规约](../AGENTS.md)

## 代码放在哪里

Python 启动桌面程序，WebView2 加载本地 Vue 构建产物。界面通过 pywebview 调用同一进程内的 Python 服务。开发服务器只提供界面预览。

| 路径 | 职责 |
| --- | --- |
| `web/src/main.ts`、`App.vue` | 应用挂载、视图切换和跨功能协调 |
| `web/src/bridge.ts` | 桌面接口、跨端类型和就绪事件 |
| `web/src/strategy/` | 单一策略版本页和差异展示，见[记忆方案](design/MEMORY.md) |
| `web/src/chat/`、`journal/`、`materials/`、`settings/`、`observability/` | 对话、复盘库、附件、设置、运行记录各自的组件与逻辑 |
| `web/src/companion/`、`settings/AgentHub.vue` | 3D 脑区导航、兼容视角与中枢配置 |
| `web/src/ui/`、`styles/` | 通用组件和全局样式。功能专用样式随组件存放 |
| `tradememory/__main__.py`、`desktop/` | 命令行入口、窗口、桥接方法、会话和后台任务生命周期 |
| `tradememory/agent/` | 工具调度、截图判断和收盘复盘 |
| `tradememory/models/` | 模型协议、上下文预算和服务商设置 |
| `tradememory/workspace/` | 工作区路径、会话、附件、文件版本、删除和原子写入 |
| `tradememory/journal.py`、`runs.py` | 交易记录与运行追踪 |
| `tests/`、`tests/support/` | 验收脚本和共享的模拟端点、桌面驱动 |
| `packaging/` | Windows 启动器、图标和打包脚本 |
| `docs/`、`docs/design/`、`docs/media/`、`ux/` | 手册、设计决策、演示媒体、离线原型与参考图 |
| `.codex/agents/` | 项目子代理配置，宣传素材更新见[宣传组制作手册](media-production.md) |

发送消息时，`chat/useConversations.ts` 通过 `bridge.ts` 调用 `send`。`desktop/conversations.py` 保存用户消息，`desktop/bridge.py` 启动后台任务并选择工作流。界面通过 `reply_state` 读取当前回复。

## 本地开发与验收

按[快速开始](../README.md#快速开始)准备环境。以下命令均在仓库根目录执行。单独预览前端使用 `npm --prefix web run dev`。桌面联调前重新运行 `npm --prefix web run build`。

安装 Edge 后，用以下 PowerShell 命令顺序运行本地检查。桌面检查会打开窗口，部分测试用 Windows 凭据管理器暂存测试凭据。测试使用临时工作区和本机模拟端点。

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
npm --prefix web run build
if ($LASTEXITCODE) { throw "前端构建失败" }
foreach ($name in 'layout','shell','location','desktop','conversations','materials','model_protocol','rules','approval_desktop','judgments','close_reviews','journal','agent_context','memory','memory_documents','memory_policy','memory_desktop','observability','remaining','hub','capabilities') {
    .\.venv\Scripts\python.exe "tests/check_$name.py"
    if ($LASTEXITCODE) { throw "验收失败 $name" }
}
```

| 检查 | 覆盖内容 |
| --- | --- |
| `hub`、`capabilities` | 桌面中枢、草稿、听写模拟、能力配置重启、技能与工具停用、MCP 本机审批 |
| `memory_policy` | 空扫描跳过、档案核验、归档上限、历史检索、抽样和独立证据 |
| `memory_documents` | 整篇 Markdown 保存、来源保留、并发冲突、AI 草稿隔离和重启 |
| `shell` | 原生窗口、托盘、关闭偏好、记忆编辑、系统提示词和并发冲突 |
| `location` | 临时工作区迁移、取消、多窗口、校验回退、记忆库、凭据关联和离线保护 |
| `layout`、`desktop` | 四种窗口宽度、键盘交互、桌面通信、滚动和侧栏。设置 `TRADEMEMORY_SCREENSHOTS` 可保留截图 |
| `conversations`、`materials` | 重启、草稿、并发回复、停止和重试、拖放、粘贴及附件原件 |
| `model_protocol`、`observability` | 模型协议、凭据隔离、档位切换、计时、用量和索引 |
| `rules`、`approval_desktop` | 审批模式、权限、版本冲突和中断恢复 |
| `judgments`、`close_reviews`、`journal` | 截图核对、补图、历史引用、规则变更、交易查询与统计 |
| `memory`、`memory_desktop` | 临时记忆库、跨会话、归档重试、视觉复核、100 笔交易召回、策略发布与恢复、桌面展示 |
| `agent_context` | 固定指令、旧库迁移、归档分批、按需工具和运行记录 |
| `remaining` | 删除预览、引用保留、撤销审批、上下文压缩与恢复 |

设置 `TRADEMEMORY_NO_WEBGL=1` 再运行 `tests/check_layout.py` 可检查禁用 WebGL 的兼容导航。

仅检查目录初始化时运行 `.\.venv\Scripts\python.exe -m tradememory --check --data-dir build/check-workspace`。

### 真实端点联调

[真实模型评测集](agent-evaluation.md)包含 27 项，按调用计费，须先获得明确授权。

`tests/check_live_model.py` 和 `tests/check_live_rules.py` 读取当前工作区的模型配置，运行时使用临时工作区。`tests/check_judgments.py` 和 `tests/check_close_reviews.py` 加 `--live` 也会发送合成消息或图片到真实端点，可能产生费用。

## 构建和验收 Windows 安装包

本地交付统一使用仓库根目录的 `dist/`，日常启动入口固定为 `dist/TradeMemory.exe`。如在 `build/` 下隔离构建，验收通过后将 EXE 和配套 MSI 同步到根目录的 `dist/`，核对 SHA-256 后只提供该目录的交付链接。

发布到 GitHub 请按[发布流程](release.md)操作。下面的命令用于本地构建与验收。

在 Windows x64 上使用 Python 3.11 的项目虚拟环境和已安装的前端依赖构建。构建脚本使用该版本标准库的 Windows Installer 接口生成 MSI。

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[release]"
.\.venv\Scripts\python.exe packaging/build_windows.py
.\.venv\Scripts\python.exe tests/check_release.py dist/TradeMemory-1.1.0-x64.msi
```

验收脚本从 MSI 提取程序，在临时工作区通过真实窗口验证首次和再次使用。加 `--install` 会在本机尚未安装同一产品时，临时执行当前用户安装，验证开始菜单入口并卸载。桌面进程仅保留 Windows 系统目录的 PATH。模型协议由本机受控端点提供。

本机已经安装同名产品时，可对测试副本执行 `--install-isolated`。该模式为副本分配独立的产品、升级与组件标识、注册表位置和快捷方式，校验 EXE 哈希、首次启动、重启及卸载。它不覆盖旧版升级路径。
