# Windows 版本发布

[发布工作流](../.github/workflows/release.yml) · [查看运行记录](https://github.com/Avery0606/tradeMemory/actions/workflows/release.yml) · [历史版本](https://github.com/Avery0606/tradeMemory/releases)

## 什么时候发版

建议每两周评估一次。有用户能用到的功能或修复，且本地回归通过，就发一个正式版。只有文档调整或内部重构时可以跳过。无法启动、数据丢失、凭据泄露等严重问题，修复并验证后立即发补丁。

| 变化 | 版本示例 |
| --- | --- |
| 修复问题、兼容性或性能改进 | `0.1.4 → 0.1.5` |
| 新增完整、可独立使用的功能 | `0.1.4 → 0.2.0` |
| 核心流程稳定，明确承诺工作区兼容性 | 评估发布 `1.0.0` |

## 发布步骤

在 Actions 的 **Windows release** 页面选择 **Run workflow** 可提前验收指定分支。手动运行只构建和测试，不创建 Release。正式发布由推送标签触发。

1. 在 [pyproject.toml](../pyproject.toml) 设置 `[project].version`，使用三段数字。每次发布递增版本号，避免复用已分发的 MSI 版本号。
2. 按[开发手册](development.md)完成本地回归，将工作流、源码、测试和版本号一起合入远程 `main`。检查提交内容，排除个人工作区、凭据与构建产物。
3. 在仓库根目录执行以下 PowerShell 命令。最后一条会触发正式发布。普通分支推送不会发布。

```powershell
& {
    if ((git branch --show-current) -ne 'main') { throw "请先切换到 main" }
    if (git status --porcelain --untracked-files=no) { throw "请先处理已跟踪文件的改动" }
    git fetch origin main
    if ($LASTEXITCODE -or (git rev-parse HEAD) -ne (git rev-parse FETCH_HEAD)) {
        throw "请同步远程 main 并确认通过验收的提交"
    }
    $version = .\.venv\Scripts\python.exe -c "import tomllib; print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"
    if ($LASTEXITCODE -or !$version) { throw "读取版本失败" }
    $tag = "v$version"
    git tag -a $tag -m "TradeMemory $tag"
    if ($LASTEXITCODE) { throw "标签创建失败，请检查版本号" }
    git push origin "refs/tags/$tag"
    if ($LASTEXITCODE) { throw "推送失败，请检查本地和远程标签" }
}
```

4. 在 Actions 查看 **Windows release**。Windows 任务校验标签与项目版本，运行规则、记忆、收盘复盘和布局检查，构建 MSI 与便携版 EXE，并从 MSI 解包验证首次启动和重启。构建或检查失败会阻止发布。
5. 发布任务生成 SHA256 校验文件和 GitHub 更新说明。打开[最新版](https://github.com/Avery0606/tradeMemory/releases/latest)，检查标签、说明和 Assets 下的三个文件。以 `v1.0.0` 为例，用户应能下载 `TradeMemory-1.0.0-x64.msi`、`TradeMemory.exe` 和 `SHA256SUMS.txt`。下载后可用 `Get-FileHash .\TradeMemory-1.0.0-x64.msi -Algorithm SHA256` 核对摘要。

## 发布失败

- 标签与版本不一致时，检查标签指向的提交及其中的版本号。需要修改代码时，提交修复并用新版本发布。
- 网络或运行器临时故障时，先检查 Releases 是否已有正式版或残留草稿，确认没有重复发布风险后再重跑失败任务。
- 发布权限不足时，检查仓库或组织的 Actions 策略是否允许发布任务使用 `contents: write`。工作流使用内置令牌，无需把个人令牌写入仓库。
- 线上版本有问题时，保留历史标签和安装包，说明受影响范围并发布修复版。涉及工作区格式变更时，先备份并验证旧版兼容性。
