<div align="center">
  <img src="docs/media/icon.png" width="72" alt="">
  <h1>TradeMemory</h1>
  <p><strong>了解你过去交易习惯的 AI 交易伙伴 · Windows x64</strong></p>
  <p>从一张行情截图开始，找回自己的交易经历，核对当时的判断，逐步修订交易策略。</p>
  <p><a href="https://github.com/Avery0606/tradeMemory/releases/latest"><strong>下载最新版 Windows x64</strong></a> · <a href="https://github.com/Avery0606/tradeMemory/releases">历史版本</a></p>
  <p>
    <a href="https://github.com/Avery0606/tradeMemory/stargazers"><img alt="GitHub Stars" src="https://img.shields.io/github/stars/Avery0606/tradeMemory?style=flat-square&amp;color=bd501d&amp;label=Stars"></a>
    <img alt="Windows x64" src="https://img.shields.io/badge/Windows-x64-285778?style=flat-square">
    <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-326782?style=flat-square">
    <img alt="Vue 3" src="https://img.shields.io/badge/Vue-3-23745d?style=flat-square">
  </p>
  <p><a href="#产品短片">产品短片</a> · <a href="#快速开始">快速开始</a> · <a href="#第一笔复盘">第一笔复盘</a> · <a href="docs/guide.md">完整手册</a></p>
</div>

[![交易收藏，按品种查看行情截图、入场价、出场价和净盈亏](docs/media/journal.png)](docs/media/journal.png)

**这笔交易赚了钱，当时真的按计划执行了吗？** 在 TradeMemory 里，你可以用自己的交易规则逐条核对截图，收盘后补上执行结果。过一段时间再看，仍能找到当时的规则版本、原图和对话。

| 想弄清楚的问题 | 在哪里看 |
| --- | --- |
| 入场时有哪些条件还没确认？ | 在对话中上传截图，请模型逐条列出依据和缺失信息，补图后继续核对。 |
| 以前遇到过类似情况吗？ | 开新对话也能召回已整理的经历，查看相关交易、原图和复盘。 |
| 上周的亏损集中在哪几笔？ | 在盈亏日历点选日期，打开交易卡片查看原图、笔记和原对话。 |
| 哪个品种对结果影响最大？ | 在数据分析中查看累计净盈亏曲线，点击品种回到对应交易。 |

## 个人交易记忆

**「上次 BTC 突破时，我是看到突破就进了，还是等了回踩？」** 你可以让助手查出当时的记录，再打开原图和笔记，核对那笔交易究竟满足了哪些条件。

**1.1.0 源码与本地构建支持按需加载。** 普通对话默认带入精简的用户档案、部分已确认偏好、记忆主题和策略索引。打个招呼时，无需附上整份交易系统和历史案例。问到过去的做法时，助手可以检索相关经历。核对截图时，会按当时采用的策略版本逐条检查。

[从源码运行](#从源码运行) · [查看上下文设计](docs/design/SYSTEM_PROMPT.md) · [查看真实模型评测与局限](docs/agent-evaluation.md)

- **即时记忆**　试着说「记住，我只看价格结构」。也可以让助手纠正、忘记或暂停提醒某条记忆。
- **增量归档**　点击会话标题旁的归档按钮，或在「Agent 中枢 → 长期记忆」批量整理。可选开启每日空闲整理。
- **[记忆摘要](docs/media/memory.png)**　在「Agent 中枢 → 长期记忆」阅读完整的 Markdown 文档。可直接编辑全文，也可以告诉 AI 要改什么，核对草稿后再保存。
- **[交易策略](docs/media/strategy.png)**　从侧栏打开独立页面，对照策略正文、变更原因和历史差异。恢复旧版会生成新版本，原有记录仍可追溯。
- **案例对照**　模型可按需展示交易卡片、截图对比、统计和策略差异。截图检索依赖视觉模型提取的特征，可能漏检或误判。

归档和跨会话分析会把相关资料发送给当前模型，可能产生费用。相关案例只用于复盘，无法保证提高胜率。参见[记忆与策略使用说明](docs/guide.md#记忆与策略)。

## 产品短片

[![BTC 刚突破，现在追进去？点击发送，Agent 查阅记忆和复盘，逐字说明为什么先别下单，再点开原始记录核对入场条件。](docs/media/demo.gif)](https://raw.githubusercontent.com/Avery0606/tradeMemory/main/docs/media/walkthrough.mp4)

**[观看完整短片 · 36 秒 · 1080p 有声版](https://raw.githubusercontent.com/Avery0606/tradeMemory/main/docs/media/walkthrough.mp4)**　·　[仓库内查看 MP4](docs/media/walkthrough.mp4)

短片在本地应用中演示发送消息、查阅记忆和打开原始复盘。行情、盈亏与模型回复均为模拟数据。不同模型的工具调用顺序可能不同。点击下方图片可查看原图。

| [对话复盘](docs/media/chat.png) | [盈亏日历](docs/media/calendar.png) | [数据分析](docs/media/analysis.png) |
| --- | --- | --- |
| [![逐项核对入场依据](docs/media/chat.png)](docs/media/chat.png) | [![按日查看交易笔数和净盈亏](docs/media/calendar.png)](docs/media/calendar.png) | [![查看累计净盈亏与品种分布](docs/media/analysis.png)](docs/media/analysis.png) |

## 快速开始

在[最新版本](https://github.com/Avery0606/tradeMemory/releases/latest)的 **Assets** 中选择 `TradeMemory-版本号-x64.msi` 安装，或下载 `TradeMemory.exe` 直接运行。两者均需要 Windows x64 和 Microsoft Edge WebView2 Runtime。

当前源码和本地构建支持[后台运行](docs/guide.md#窗口与后台运行)。点击右上角 ×，可选择最小化到系统托盘或直接退出。双击托盘中的红色图标即可回到工作区。

### 从源码运行

在 Windows x64 上准备 Git、Python 3.11、Node.js 22.12+ 和 Microsoft Edge WebView2 Runtime。打开 PowerShell 运行以下命令。

```powershell
git clone https://github.com/Avery0606/tradeMemory.git
cd tradeMemory
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
npm --prefix web ci
npm --prefix web run build
.\.venv\Scripts\python.exe -m tradememory
```

再次启动只需在项目根目录执行最后一行。修改前端后重新构建。需要 MSI 或便携版时，请按[本地打包说明](docs/development.md#构建和验收-windows-安装包)构建。

打开 **Agent 中枢 → 模型与思考 → 模型与服务商**，填写兼容 Chat Completions 的 Base URL、模型名和 API Key，点击 **保存并启用**。进入 **连接诊断**，分别测试文本、图片和工具调用。测试会调用当前模型，可能产生费用。读图需要视觉支持，对话记单需要工具调用支持。

在输入框左下角用回形针添加附件，旁边可以切换模型和思考强度。对话里按执行顺序显示检索、交易卡片和回答。展开工具步骤可核对结果，点击卡片能回到对应交易。

## 第一笔复盘

1. **记一笔交易。** 打开 **复盘库 → 对话记单**，粘贴一张已脱敏的截图。可以先用下面的虚构记录练习，发送前将输入框里的内容替换为整段示例。

   > 帮我在复盘库记一单。2026-11-24，BTC/USDT，做多，入场价 68000，出场价 68840，净盈亏 +84 USDT。标签为「回踩确认」。笔记写「回踩后入场，成交量待核对」。把这张截图设为封面。

2. **核对写入内容。** 出现审批卡时，确认日期、品种、盈亏正负号和单位。回到 **复盘库 → 交易收藏**，搜索「回踩确认」。如需修改，打开详情并点击 **让 AI 编辑**。
3. **从统计回到原图。** 在 **盈亏日历** 切换到记录所在月份，点击有交易的日期。打开卡片检查截图和原对话。不同盈亏单位分开统计，未知盈亏不计入收益和胜率。

### 用自己的规则复盘

| 时机 | 可以直接发给助手的话 |
| --- | --- |
| 整理交易系统 | 帮我把下面的笔记整理成入场、退出和例外条件。列出含糊的地方，等我确认后再建档。 |
| 核对截图 | 这笔符合入场规则吗？按规则逐项引用图上证据，看不清的地方请标为无法确认。 |
| 收盘后 | 收盘复盘。下面是收盘图和实际执行结果，请分开记录当时已知的信息和收盘后才知道的结果。 |

同一会话中先完成截图判断，再发起收盘复盘。规则变更可以在审批时查看，发布后可在版本历史中追溯证据。复盘库中的交易卡片和已发布的复盘文档分别管理。

## 数据与隐私

- **本机保存**　默认工作区为 `%LOCALAPPDATA%\TradeMemory`。API Key 存在 Windows 凭据管理器中。删除对话后，附件原件及已发布文档引用的证据仍可能保留。
- **模型请求**　即使只发一句问候，1.1.0 也会将精简档案和策略索引等上下文发送给所选服务商。检索、截图判断和归档还可能发送交易记录、图片、策略全文或历史消息。1.0.0 的普通对话也可能发送策略全文。使用前请核对服务商并遮挡敏感信息。
- **运行记录**　可观测平台可查看请求、耗时和用量。本地运行记录包含明文内容，分享截图或 JSON 前请脱敏。

## 开发与反馈

桌面端使用 Python 和 pywebview，界面使用 Vue 3、TypeScript 和 Vite。可从 [桌面桥接](tradememory/desktop/bridge.py)、[复盘库存储](tradememory/journal.py) 和 [复盘库界面](web/src/journal/Journal.vue) 开始阅读代码。

[开发、测试与打包手册](docs/development.md) · [界面设计规范](docs/design/README.md) · [提交问题或建议](https://github.com/Avery0606/tradeMemory/issues)
