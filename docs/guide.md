# TradeMemory 使用与开发手册

[返回项目首页](../README.md)

以下命令均从仓库根目录执行。

## 使用本地构建的安装包

需要 Windows x64 和 Microsoft Edge WebView2 Runtime。双击 `dist/TradeMemory-0.1.4-x64.msi` 安装到当前用户，从开始菜单打开 TradeMemory；也可以直接运行同目录中的便携版 `TradeMemory.exe`。首次启动在侧栏“设置 → 模型与服务商”填写端点、模型名和 API Key。会话、截图和文档默认保存在 `%LOCALAPPDATA%\TradeMemory`，安装和卸载仅管理程序文件与快捷方式。

## 从源码运行

需要 Python 3.11 或更高版本、Node.js 22.12 或更高的受支持版本，以及 Microsoft Edge WebView2 Runtime。在项目根目录执行以下 PowerShell 命令。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
npm --prefix web ci
npm --prefix web run build
.\.venv\Scripts\python.exe -m tradememory
```

日常启动只需最后一行。桌面窗口加载 `web/dist` 的生产构建，修改前端后重新构建即可。单独开发界面时运行 `npm --prefix web run dev`，打开终端显示的本地地址。

在设置中填写兼容 Chat Completions 的 Base URL、模型名和 API Key，可选填显示名、上下文上限，分别测试文本、图片和工具调用。Key 按工作区、配置和端点存入 Windows 凭据管理器。

在输入框底部选择模型和思考模式。可跟随模型默认值、关闭思考或选择支持的强度。首次使用兼容端点时，请在思考菜单里按服务商要求选择接口格式。选择会保存在当前工作区，影响后续发送和重试，正在进行的请求继续使用原配置。

点击会话标题旁的刷新图标，当前模型会根据对话文字摘录生成短标题。询问“复盘库里有哪些交易”时，助手查询到的记录会显示在回答下方，点击即可打开复盘详情。

输入框显示当前会话所选模型上次请求的实际输入 token 和配置上限，草稿、附件和工具结果单独估算。未配置上限时不做本地压缩。配置上限后，发送前按文本 UTF-8 字节数约除以 3、每张图约 1024 token 估算，预留 15% 的回复空间，最多预留 4096 token。具体用量以端点返回值为准。

空间不足时，应用在本地摘录较早的完整轮次，优先保留最近对话。摘录可能省略细节，可在运行记录中查看实际发送的内容和原始消息 ID。生效规则、本轮输入和本轮工具配对保留完整。上限仍不足或账户额度不足时，原轮保留，空白输入框会恢复原草稿和附件。修改后发送会新开一轮，点击“重试本轮”沿用原消息和当前选择的模型。

将鼠标移到侧栏会话上，打开会话菜单并点击“删除对话”可预览受影响的文档。确认会终止当前生成和待审操作，删除会话与运行记录。已发布文档及其历史版本引用的原始消息保存在 `.trade-state/evidence`，可从版本历史查看。工作区附件原件独立保存，删除对话不会清理这些文件。

在侧栏打开“可观测平台”，或点击回答下方的“查看调用链”。默认按整轮对话展示用户消息、工具调用和模型回复，点击时间线节点可检查单次请求。生成耗时为各次模型请求用时之和，含网络等待。未返回的用量显示未知。运行记录保存在工作区 `.trade-state/runs`，包含交易规则、消息和工具结果等本地明文。图片使用资料引用，凭据和敏感读取正文做脱敏处理。复制 JSON 分享前请复查内容。

## 在对话里建立交易系统

新会话中可以说“帮我整理现有交易方法”，再提供截图、笔记和明确的交易条件。确认建档后，助手会提出创建 `rules/系统名/交易系统.md` 的文件操作。每轮模型请求自动带上当前生效的规则全文，截图核对自动固定本轮规则版本。

在“设置”中选择“始终询问”或“帮我审批”。默认逐次询问，切换为 AI 审批后，低风险操作可直接执行。读取工作区 `.env`、清空或删除生效主文档、恢复历史内容都需要本人批准。审批卡显示本次目标和预览，“工具与来源”保留决定和结果。“版本历史”可打开历史正文、定位原始证据，或将恢复请求放入对话草稿。

## 用截图核对交易规则

发送行情截图并问“这笔符合入场规则吗？”。每项结果都能打开当时的规则版本和原图。关键数据缺失时，在原会话补图即可继续核对。追问“以前有过类似的吗？”可按本次判断的关键词检索 `reviews/` 下已发布的复盘，按工作区审批设置读取候选版本并对照相似点和差异。

## 收盘后维护交易系统

在已有截图判断的同一会话发送“收盘复盘”，附上收盘图、执行结果和需要变更的条件。复盘会关联最近一次判断和本次证据。只有有依据的规则变更才进入发布提案，同一批变更共用一次版本提交，按工作区设置审批。若规则已被另一轮更新，复盘笔记仍可打开，可按最新版重新发起复盘。

## 验证桌面功能

- **复盘库**　运行 `./.venv/Scripts/python.exe scripts/check_journal.py`，使用临时工作区和本机模拟端点验证截图、统计、引用与审批。
- **界面布局**　安装 Edge 和 Python 测试依赖 `playwright` 后，运行 `./.venv/Scripts/python.exe scripts/check_layout.py` 检查四种窗口宽度。

- **存储**　运行 `.\.venv\Scripts\python.exe -m tradememory --check`，查看就绪信息及数据位置。默认目录为 `%LOCALAPPDATA%\TradeMemory`，可用 `--data-dir 路径` 指定其他位置。其中 `materials`、`sessions`、`rules` 分别存放原始资料、会话和规则。
- **联调验收**　构建前端后运行 `.\.venv\Scripts\python.exe scripts/check_desktop.py`。脚本打开实际桌面窗口，验证两次通信、长内容滚动和侧栏收折，然后关闭窗口。
- **会话验收**　运行 `.\.venv\Scripts\python.exe scripts/check_conversations.py`，脚本用同一个临时工作区启动三次桌面应用，按编号输出第二章的验证结果。
- **附件验收**　运行 `.\.venv\Scripts\python.exe scripts/check_materials.py`，检查选择文件、拖入、粘贴、附件草稿和原件回读。打开回复的“工具与来源”，可定位原始消息；文本附件的示例引用指向最后一个非空行，也可在查看器输入其他行号。
- **会话和上下文验收**　运行 `scripts/check_remaining.py` 验证删除预览、引用保留、撤销审批、用量指示、压缩、失败与重试。

- **运行记录与多模型验收**　运行 `scripts/check_observability.py` 检查旧配置迁移、同一端点的凭据隔离、发送中切换、档位请求、计时及用量统计。

- **模型验收**　运行 `.\.venv\Scripts\python.exe scripts/check_model_protocol.py` 在本机验证协议、异常和取消。运行 `.\.venv\Scripts\python.exe scripts/check_live_model.py` 会向默认工作区配置的真实端点发送合成消息和测试图，使用临时工作区验证重启续聊、工具调用及失败重试。

- **交易系统验收**　运行 `scripts/check_rules.py` 验证权限、冲突和中断恢复。运行 `scripts/check_live_rules.py` 用已保存的模型配置，在临时工作区通过真实桌面窗口读图建档、审批并重启问答。运行 `scripts/check_approval_desktop.py` 在桌面上对照两种模式的审批卡、纠错、拒绝及重新提交。三个脚本均使用项目虚拟环境的 Python。
- **截图判断验收**　运行 `scripts/check_judgments.py` 验证并发切版、补图、历史匹配及桌面重启后的引用。加 `--live` 使用桌面已配置的端点识别合成图。

## 构建和验收 Windows 安装包

在 Windows x64 上使用 Python 3.11 的项目虚拟环境和已安装的前端依赖构建。构建脚本使用该版本标准库的 Windows Installer 接口生成 MSI。

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[release]"
.\.venv\Scripts\python.exe packaging/build_windows.py
.\.venv\Scripts\python.exe scripts/check_release.py dist/TradeMemory-0.1.4-x64.msi
```

验收脚本从 MSI 提取程序，在临时工作区通过真实窗口验证首次和再次使用。加 `--install` 会在本机尚未安装同一产品时，临时执行当前用户安装，验证开始菜单入口并卸载。桌面进程仅保留 Windows 系统目录的 PATH。模型协议由本机受控端点提供。真实模型的收盘复盘可单独用 `scripts/check_close_reviews.py --live` 验证。
