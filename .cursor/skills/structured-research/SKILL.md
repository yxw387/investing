---
name: structured-research
description: 01–03 接到公司研究、是否值得跟进、盈利更新或估值任务时，自动从原件建立结构化记录，委派独立复核，复验并按结果归档或转决策。00 查队列，04 维护验收。
---

# 结构化研究生产与交付

1. 对“是否值得进一步研究”默认 quick-screen。按 [契约](../../../research/validation/STRUCTURED.md) 选择类型和截止日。先查历史档案及最新可得监管披露、修订件、IR 原件，核对主体与证券、时间及估值方法。需要新事实时由 Agent 联网采集，不能把缓存说成最新披露。不要自动开通 API、发稿或交易。
2. 每份新研究使用独立目录 work/inbox/研究编号/，保存 record.json、evidence.json 和所需附件。不得复制样例审查。结构化数据是唯一研究输入，数字写入事实和台账原件，叙述用 {{id}}。派生项写公式，value 可为 null。个人估值沿用 personal-valuation。保留原文和反证，不改所有者偏好。
3. 从仓库根执行 `python3 -m research.validation.inbox`。读取本次编号在 work/validation/inbox.json 的条目，处理具体任务，即使同批有其他记录失败也要继续。查看 report.json、修复差异和未解决项。能重新取证或修正明确技术错误时自主处理并重跑。不得通过移除论点、降低标准或替换摘要清除失败。
4. 当 task 非空，主动启动真实独立 Subagent，使用空白上下文，交给它 research-review Skill 和该任务文件的绝对路径。要求它先查原件并独立复算，按契约写入任务所在目录的 independent.json。不得提供真值、作者的自评或预写结论。等待完成，再次执行相同 inbox 命令。禁止作者代签。环境不支持委派时保留 REVIEW_PENDING 和任务路径，不将其交给投资者代审。
5. 每次根据 issues.json 处理 Critical 和 Major。明确的计算或原件问题由程序或研究 Agent 修复，语义问题回查原件并据证据修订。变动后必须重新委派。累计最多三轮修复，包括程序已执行的轮次。无新证据时停止并保留 BLOCKED。Minor 留档。Judgment 必须提供完整决策条目。
6. 仅从当前索引里 PASS 条目的 archive 交付。向 00 提供 decisions 和原件路径，明确证据日期、未决问题与复核范围。历史快照不能作为今天的投资建议。未知、外部服务失败、审查资源不足均不能跳过。

正式估值入档后自动运行 [valuation-watchlist](../valuation-watchlist/SKILL.md)。价格任务的研究编号与归档约束见 [price-triggered-review](../price-triggered-review/SKILL.md)。
