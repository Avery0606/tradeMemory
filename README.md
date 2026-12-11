# TradeMemory

个人交易复盘桌面工作区。Windows 桌面版支持真实模型多轮对话、行情截图与文本附件、流式回复、停止和重试。原件和会话保存在本地，发起请求时由 Python 将当前会话所需的内容提交给配置的端点。开发进度见 [任务清单](tasks.md)。

## 在 Windows 上运行

需要 Python 3.11 或更高版本、Node.js 22.12 或更高的受支持版本，以及 Microsoft Edge WebView2 Runtime。在项目根目录执行以下 PowerShell 命令。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
npm --prefix web ci
npm --prefix web run build
.\.venv\Scripts\python.exe -m tradememory
```

日常启动只需最后一行。桌面窗口加载 `web/dist` 的生产构建，修改前端后重新构建即可。单独开发界面时运行 `npm --prefix web run dev`，打开终端显示的本地地址。

在侧栏“模型设置”填写 OpenAI 兼容的 Base URL、模型名和 API Key，可分别测试文本、图片和工具调用。设置中的 Key 按工作区和端点存入 Windows 凭据管理器。开发时也可在根目录 `.env` 填写 `OPENAI_BASE_URL`、`OPENAI_MODEL` 和 `OPENAI_API_KEY`；工作区设置优先，只有端点一致才会使用文件中的 Key。

## 验证桌面骨架

- **存储**　运行 `.\.venv\Scripts\python.exe -m tradememory --check`，查看就绪信息及数据位置。默认目录为 `%LOCALAPPDATA%\TradeMemory`，可用 `--data-dir 路径` 指定其他位置。其中 `materials`、`sessions`、`rules` 分别存放原始资料、会话和规则。
- **通信**　在桌面窗口的会话栏展开“连接诊断”，输入任意文本并点击“测试连接”，查看 Python 的原样回传。
- **联调验收**　构建前端后运行 `.\.venv\Scripts\python.exe scripts/check_desktop.py`。脚本打开实际桌面窗口，验证两次通信、长内容滚动和侧栏收折，然后关闭窗口。
- **会话验收**　运行 `.\.venv\Scripts\python.exe scripts/check_conversations.py`，脚本用同一个临时工作区启动三次桌面应用，按编号输出第二章的验证结果。手动体验重试时，在侧栏“连接诊断”中勾选“模拟下一次请求失败”，再发送文本。
- **附件验收**　运行 `.\.venv\Scripts\python.exe scripts/check_materials.py`，检查选择文件、拖入、粘贴、附件草稿和原件回读。打开回复的“本轮动作”，可定位原始消息；文本附件的示例引用指向最后一个非空行，也可在查看器输入其他行号。
- **模型验收**　运行 `.\.venv\Scripts\python.exe scripts/check_model_protocol.py` 在本机验证协议、异常和取消。运行 `.\.venv\Scripts\python.exe scripts/check_live_model.py` 会向开发配置中的真实端点发送合成消息和测试图，使用临时工作区验证重启续聊、工具调用及失败重试。
