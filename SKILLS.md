# Codex 原生技能

[官方发现规则](https://developers.openai.com/codex/skills/)支持符号链接。Cursor 仍从 .cursor/skills 读取原文，独立计算器保留在 value-cashflow-assets。只维护一份源文件。

## 安装与验收

在可信的 investing 仓库根运行。需要 Python 3.10+、支持符号链接的文件系统，以及 PyYAML 或带 YAML 的 Ruby。原生检查还需 PATH 中的 Codex CLI 和可启动的 app-server。

```bash
python3 scripts/investing_skills.py install
python3 scripts/investing_skills.py update
python3 scripts/investing_skills.py check
python3 scripts/investing_skills.py check --offline
```

install 与 update 均幂等。更新源仓库后已有链接自动生效，update 补齐新增入口。遇到冲突、断链或同名实体目录会保留并报错。移动仓库后请核实原链接指向，手工移走失效入口再 install。不要在临时 worktree 重装全局入口。全局技能执行工具前从实际 SKILL.md 解析仓库，仓库不可用时停止。

- 用户目录 ~/.agents/skills/ 下为 personal-valuation、value-cashflow-assets。不要向 ~/.codex/skills/ 重复复制。
- 仓库 .agents/skills/ 下为 chief-of-staff、portfolio-review、price-triggered-review、research-review、structured-research、thesis-extraction、thesis-review、valuation-watchlist、verify-investing。
- 默认直接打开 Git 仓库。仅在它的上一级是专用、非 Git 的投资工作区时，可同时给 install、update 和 check 添加 `--workspace ..`。这会在父目录提供相同的项目入口，可能影响该目录下未隔离的其他工作，勿用于共享父目录。
- 新项目技能放在 .cursor/skills/名称/SKILL.md，或仓库一级目录的 SKILL.md。运行 update 并提交项目相对链接。用户级安装须显式加入 GLOBAL。勿提交用户链接、私人路径、原始会话日志或凭据。

check 在新进程请求 skills/list 并强制刷新，核对真实路径、启用状态、重名和项目外隔离。错误返回非零。probe 用于安装前采样。CI 的 --offline 只检查本地源、入口和静态引用，无法证明客户端已加载。检查涵盖入口文件中的 Markdown 链接、明确的 Python 和 shell 脚本、验证器及示例路径，动态拼接的路径仍需执行验证。

在新的只读会话输入 `$verify-investing 仅执行控制器帮助`。再开新会话询问如何提取历史投资假设并区分用户观点，确认只加载 thesis-extraction。在仓库外用 `$personal-valuation` 和 `$value-cashflow-assets` 运行随附 demo。文件、链接、发现、调用和业务执行分别记录。桌面选择器如未刷新，重新打开项目或重启客户端。
