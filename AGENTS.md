# TradeMemory 开发规约

## 文件归属

- 先查[开发手册](docs/development.md)的目录表。根目录只放项目入口文档、开发规约和工具要求的配置。
- Vue 按功能放在 `web/src/` 对应目录。共用组件放 `ui/`，全局样式放 `styles/`。跨端类型和 pywebview 访问集中在 `bridge.ts`。
- Python 的窗口和线程归 `tradememory/desktop/`，工作流归 `agent/`，模型协议归 `models/`，文件与会话存储归 `workspace/`。
- 验收脚本放 `tests/`，共享测试工具放 `tests/support/`，Windows 发布资源放 `packaging/`。
- 手册放 `docs/`，设计说明放 `docs/design/`，演示媒体放 `docs/media/`，离线原型和参考图放 `ux/`。移动文件时同步更新引用。

## 变更边界

- 优先复用已有实现。提取重复逻辑时保留校验、错误处理和可读性，禁止用压行、删测试或迁移文件凑减量。
- 重构保持交互、文案、样式、快捷键、焦点和滚动行为。视觉调整遵循[设计规范](docs/design/README.md)。
- 变更桥接方法时同步检查参数顺序、返回值、样例桥接和前端类型。保持历史工作区、版本引用与打包资源路径兼容。
- 会话写入沿用事务和原子替换。异步回调核对会话、轮次和尝试标识。保留审批、来源校验和敏感信息脱敏。
- 验收使用临时工作区。勿提交凭据、个人数据、依赖、缓存、临时截图或构建产物。真实模型和实际安装验收需有明确授权。

## 验收

- 前端执行 `npm --prefix web run build` 和 `.\.venv\Scripts\python.exe tests/check_layout.py`。后端执行对应的 `tests/check_*.py`。
- 修改桥接、入口或目录结构时，按[开发手册](docs/development.md)运行本地回归。影响打包时验证 MSI 解包、首次启动与重启。
- 交付前检查 Git 差异、文档链接和未跟踪文件，列出实际验证结果及未覆盖项。
- 版本发布遵循[发布流程](docs/release.md)。

## 宣传组

用户点名“宣传组”或“广告团队”时，主会话按[制作手册](docs/media-production.md)调度项目子代理，按需更新截图、短片、GIF 和 README。日常 UI 开发不自动重拍。
