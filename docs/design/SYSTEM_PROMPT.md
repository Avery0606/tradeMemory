# TradeMemory 的系统指令与用户记忆

[使用手册](../guide.md) · [评测结果](../agent-evaluation.md) · [记忆与策略](MEMORY.md)

## 一次对话请求

\`\`\`text
Agent
├── system · 与当前输入无关的七段
│   ├── IDENTITY           角色、使命、交流方式
│   ├── BEHAVIOR           证据标准、写入与审批边界
│   ├── MEMORY_POLICY      检索、策略核对和纠正原则
│   ├── SKILLS_INDEX       九项能力的名称与一行说明
│   ├── USER               稳定称呼、语言和表达偏好
│   ├── MEMORY             确认偏好与可查主题
│   └── STRATEGY_INDEX     当前路径、版本、显式摘要字段
├── messages · 当前工作内容
│   ├── 已完成的本会话问答，预算不足时压缩旧轮次
│   ├── 当前输入、指定交易、附件及已核实的视觉资料
│   └── 本轮工具调用和配对的结果
├── tools · 首次请求仅发四个定义
│   ├── read               指定文件、消息、版本、原图
│   ├── search_memory      查询记忆及相关交易、复盘
│   ├── load_skill         读取专业指令，追加对应工具
│   └── discover_tools     按组追加工具或读取来源
└── 宿主
    ├── 校验参数、核对来源、评估风险和审批
    ├── 工具执行、原子保存、版本恢复
    └── 记录请求、估算用量与服务商实际用量
\`\`\`

[指令资源](../../tradememory/agent/prompts)和[组装器](../../tradememory/agent/context.py)随程序打包。USER、MEMORY、STRATEGY_INDEX 是对 SQLite 和生效策略的只读投影。在「Agent 中枢 → 长期记忆 → 记忆摘要」编辑 [Markdown 文档](../../tradememory/workspace/memory_documents.py)。正文引用 SQLite 中的活跃记忆并记录排版，未改动的段落保留原始来源。保存时核对文档版本。USER.md 对应个人档案，MEMORY.md 对应偏好，EXPERIENCE.md 对应可检索的经历和观察。这里链接的 MEMORY.md 是设计手册，不会发给模型。

在相同工作区状态下，普通对话的 system 与本轮文字、附件、会话 UUID 无关。每次模型请求重新投影最新数据，记忆编辑或策略切换在下次请求生效。已固定版本的判断沿用原版本。没有问候正则或前置分类模型。既有截图核对、相似复盘比较、收盘工作流仍有各自的触发条件和结构化请求。

### 常驻资料的边界

- 旧数据库原地新增 scope 列。普通归档条目默认 normal。仅用户原话中的简短稳定偏好可以由提取流程标为 profile，截图和交易记录不能自动进入档案。
- 仅未静默的短偏好进入候选。手动记录和纠正优先，可显式置顶 pinned。按置顶、手动、更新时间选取至多 32 个候选并去重。单项超过 160 字符保留在检索库。USER 和核心偏好分别按约 180 和 400 tokens 选择完整条目。主题只列类别。
- 策略索引从正文中读取明确标注的「核心理念」「策略摘要」「关键限制」短字段。旧版无摘要时保留路径和版本。程序本地仍会读文件以检查状态，完整正文不拼入普通 system。正式判断要读取原文。
- 初始工具定义与系统指令分别计费估算。能力本轮有效，新一轮重置。交易记账、复盘和策略维护需要日期、附件或上次查询引用，会附带来源。其他能力可通过 sources 请求。测试口令只用于连接诊断。
- 提供给模型的工具清单控制能力发现。兼容旧调用的业务执行仍以宿主参数校验、独立风险审核和审批为准。模型不能自行授予写权限。

### 记忆生命周期

[归档](../../tradememory/agent/archive.py)固定来源版本，跳过未完成轮次和手动编辑来源。来源或记忆版本变化时拒绝过期写入。每个来源的提取和进度一起提交，失败的整合保留 dirty 状态。整合按[记忆预算](MEMORY.md)选择完整条目，附全库分单位统计。每条新经验至少要有当前批中的两个独立事件。抽样时禁止生成策略变更。样本以外的零散证据可能无法被联合识别。

[记忆库](../../tradememory/workspace/memory.py)在编辑后使旧推断和建议失效。纠正或遗忘会抑制相同正文再次归档。静默条目退出常驻和普通检索，管理工具仍可查找并恢复。遗忘不删除原始对话，换一种说法的同义内容仍可能再次出现。已发送的历史请求不会改写。

运行记录 JSON 的 budget.system_sections 和 budget.tool_definitions 是本地估算，tool_names 是本次提供的工具。usage 来自服务商。回复数据中的 `memory_refs` 保留最多 12 项去重后的检索来源，聊天界面不展示这份清单。

## 重构前的样本

### 单次 hi 样本

按下一段标题的起始位置切分，包含分隔换行。字符数不等于 token 数。

| system 段落 | 字符 | 来源 |
|---|---:|---|
| 身份、文件与审批 | 412 | [file_agent.py](../../tradememory/agent/file_agent.py) 的 BASE |
| 日期、交易工具与展示要求 | 199 | FileAgent.prompt |
| 记忆与分析指令 | 132 | [recall.py](../../tradememory/agent/recall.py) 的 GUIDE |
| 相关资料 | 1,550 | 7 条偏好，正文合计 251 字符，其余为标题、字段、来源、ID 等 |
| 生效策略 | 2,387 | 标题、路径、版本、完整正文 |
| 来源索引 | 95 | 本轮消息引用 |
| 合计 | 4,775 | 没有历史消息、图片或上次查询引用 |

模型报告输入 4,975 tokens，缓存命中 2,688，未命中 2,287，输出 168。本地估算 5,533。日志的 input_count 为 2，末尾 assistant 是输出。工具定义未在这份日志里逐项列出，不能据此精确拆分服务商 token。

### 旧版实现

- [MEMORY.md](MEMORY.md) 是项目设计说明。[记忆库](../../tradememory/workspace/memory.py) 存在工作区的 .trade-state/memory.sqlite3。策略正文由工作区文件和版本管理。三者没有按顺序整份加载的机制。
- 旧版偏好免关键词匹配，普通聊天最多取 10 条记忆、5 笔交易、3 篇复盘摘录。资料 JSON 最多 6,000 字符，配置限额后还受限额六分之一约束。来源在截断前收集，无法证明模型实际看到或引用了每个来源。
- [模型客户端](../../tradememory/models/client.py) 单独发送历史与工具定义。旧版普通对话默认带 read、write、edit、delete、trade_journal、memory、show、restore_strategy 和测试用 get_test_token。工具可用与调用工具是两件事。
- [预算模块](../../tradememory/models/context.py) 未配置上限时直接放行。配置后优先压缩旧会话，保留完整 system。tool_estimate 统计工具返回消息，工具定义估算计入 estimated。
- [截图流程](../../tradememory/agent/judgments.py) 按条件提取特征、核实原图、逐条核对或比较。逐条核对会把策略放进系统指令，个人记忆放进用户侧数据。[收盘复盘](../../tradememory/agent/close_review.py)、工具风险审核和[归档提取及整合](../../tradememory/agent/archive.py)各有独立提示词。它们没有在样本中运行。
